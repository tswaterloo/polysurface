#include "polysurface/frank_wolfe.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <limits>
#include <vector>

namespace polysurface {

namespace {

inline double kl_bernoulli_obj(
    int32_t M,
    const double* mu,
    const double* q,
    const double* w
) noexcept {
    double sum = 0.0;
    for (int32_t i = 0; i < M; ++i) {
        const double mi = std::clamp(mu[i], 1e-12, 1.0 - 1e-12);
        const double qi = std::clamp(q[i], 1e-6, 1.0 - 1e-6);
        const double wi = w ? w[i] : 1.0;
        sum += wi * (mi * std::log(mi / qi) + (1.0 - mi) * std::log((1.0 - mi) / (1.0 - qi)));
    }
    return sum;
}

template <size_t Cap, typename T = double>
struct FwScratch {
    T stk[Cap];
    std::vector<T> heap;
    T* ptr;
    explicit FwScratch(size_t n, T fill_val) {
        if (n <= Cap) {
            ptr = stk;
        } else {
            heap.resize(n);
            ptr = heap.data();
        }
        std::fill(ptr, ptr + n, fill_val);
    }
    explicit FwScratch(size_t n) {
        if (n <= Cap) {
            ptr = stk;
        } else {
            heap.resize(n);
            ptr = heap.data();
        }
    }
    T* data() noexcept { return ptr; }
    const T* data() const noexcept { return ptr; }
    T& operator[](size_t i) noexcept { return ptr[i]; }
    const T& operator[](size_t i) const noexcept { return ptr[i]; }
};

inline void transpose_row_to_col(
    int32_t M,
    int32_t S,
    const double* A_row_major,
    double* A_col
) noexcept {
    for (int32_t i = 0; i < M; ++i) {
        const double* row = A_row_major + static_cast<size_t>(i) * static_cast<size_t>(S);
        for (int32_t j = 0; j < S; ++j) {
            A_col[static_cast<size_t>(j) * static_cast<size_t>(M) + static_cast<size_t>(i)] = row[j];
        }
    }
}

inline double kl_step_newton(
    int32_t M,
    const double* mu,
    const double* d,
    const double* grad_at_0,
    const double* w_arr,
    const double* w_logit_q,
    double gamma_max
) noexcept {
    if (gamma_max <= 1e-15) return 0.0;
    int32_t stack_nz[128];
    std::vector<int32_t> heap_nz;
    int32_t* nz = stack_nz;
    if (M > 128) {
        heap_nz.resize(static_cast<size_t>(M));
        nz = heap_nz.data();
    }
    int32_t nnz = 0;
    double g_hi = gamma_max;
    double d1_0 = 0.0;
    double d2_0 = 0.0;
    for (int32_t i = 0; i < M; ++i) {
        const double di = d[i];
        if (di > 1e-15) {
            nz[nnz++] = i;
            g_hi = std::min(g_hi, (1.0 - 1e-11 - mu[i]) / di);
        } else if (di < -1e-15) {
            nz[nnz++] = i;
            g_hi = std::min(g_hi, (1e-11 - mu[i]) / di);
        } else {
            continue;
        }
        const double mi = std::clamp(mu[i], 1e-12, 1.0 - 1e-12);
        d1_0 += grad_at_0[i] * di;
        d2_0 += (w_arr[i] / (mi * (1.0 - mi))) * di * di;
    }
    if (nnz == 0 || g_hi <= 1e-15 || d1_0 >= 0.0) return 0.0;

    auto eval_d1_d2 = [&](double g, double& d1, double& d2) noexcept {
        d1 = 0.0;
        d2 = 0.0;
        for (int32_t k = 0; k < nnz; ++k) {
            const int32_t i = nz[k];
            const double di = d[i];
            const double wi = w_arr[i];
            const double mi = std::clamp(mu[i] + g * di, 1e-12, 1.0 - 1e-12);
            const double grad_i = wi * std::log(mi / (1.0 - mi)) - w_logit_q[i];
            const double hess_i = wi / (mi * (1.0 - mi));
            d1 += grad_i * di;
            d2 += hess_i * di * di;
        }
    };

    const double g_quad = -d1_0 / std::max(1e-12, d2_0);
    if (g_quad >= 0.85 * g_hi) {
        double d1_hi = 0.0, d2_hi = 0.0;
        eval_d1_d2(g_hi, d1_hi, d2_hi);
        if (d1_hi <= 0.0) return g_hi;
    }

    double lo = 0.0;
    double hi = g_hi;
    double g = std::clamp(g_quad, 0.0, g_hi);

    for (int it = 0; it < 10; ++it) {
        double d1 = 0.0, d2 = 0.0;
        eval_d1_d2(g, d1, d2);
        if (std::abs(d1) < 1e-12) break;
        if (d1 < 0.0) {
            lo = g;
        } else {
            hi = g;
        }
        const double g_new = g - d1 / std::max(1e-12, d2);
        if (hi == g_hi && g_new >= g_hi) {
            double d1_hi = 0.0, d2_hi = 0.0;
            eval_d1_d2(g_hi, d1_hi, d2_hi);
            if (d1_hi <= 0.0) return g_hi;
        }
        g = (g_new > lo && g_new < hi) ? g_new : (0.5 * (lo + hi));
        if (hi - lo < 1e-12) break;
    }
    return std::clamp(g, 0.0, g_hi);
}

inline double bidask_obj_and_grad(
    int32_t M,
    const double* mu,
    const double* q_bid,
    const double* q_ask,
    double* grad
) noexcept {
    double obj = 0.0;
    for (int32_t i = 0; i < M; ++i) {
        const double clip_i = std::clamp(mu[i], q_bid[i], q_ask[i]);
        const double diff = mu[i] - clip_i;
        obj += 0.5 * diff * diff;
        if (grad) grad[i] = diff;
    }
    return obj;
}

inline double bidask_exact_line_search(
    int32_t M,
    const double* mu,
    const double* d,
    const double* q_bid,
    const double* q_ask,
    double gamma_max
) noexcept {
    if (gamma_max <= 1e-15) return 0.0;
    int32_t stack_nz[128];
    std::vector<int32_t> heap_nz;
    int32_t* nz = stack_nz;
    if (M > 128) {
        heap_nz.resize(static_cast<size_t>(M));
        nz = heap_nz.data();
    }
    int32_t nnz = 0;
    for (int32_t i = 0; i < M; ++i) {
        if (std::abs(d[i]) > 1e-15) {
            nz[nnz++] = i;
        }
    }
    if (nnz == 0) return 0.0;

    auto deriv = [&](double g) noexcept {
        double drv = 0.0;
        for (int32_t k = 0; k < nnz; ++k) {
            const int32_t i = nz[k];
            const double m = mu[i] + g * d[i];
            const double c = std::clamp(m, q_bid[i], q_ask[i]);
            drv += d[i] * (m - c);
        }
        return drv;
    };

    const double d0 = deriv(0.0);
    if (d0 >= 0.0) return 0.0;
    const double dhi = deriv(gamma_max);
    if (dhi <= 0.0) return gamma_max;

    double lo = 0.0;
    double hi = gamma_max;
    for (int it = 0; it < 26; ++it) {
        const double mid = 0.5 * (lo + hi);
        const double dm = deriv(mid);
        if (std::abs(dm) < 1e-14) {
            lo = hi = mid;
            break;
        }
        if (dm < 0.0) {
            lo = mid;
        } else {
            hi = mid;
        }
        if (hi - lo < 1e-13) break;
    }
    return 0.5 * (lo + hi);
}

} // namespace

FwKlResult solve_fw_kl_bregman(
    int32_t n_contracts,
    int32_t n_states,
    const double* A_row_major,
    const double* q_market,
    const double* weights,
    int32_t max_iters,
    double tol_gap,
    bool use_away_step,
    double* out_p,
    double* out_mu,
    double* out_gap_history
) noexcept {
    const auto t0 = std::chrono::steady_clock::now();
    FwKlResult res{0, 0.0, 0.0, 0.0, 0};

    if (n_contracts <= 0 || n_states <= 0 || !A_row_major || !q_market || !out_p || !out_mu) {
        return res;
    }

    const int32_t M = n_contracts;
    const int32_t S = n_states;

    FwScratch<64 * 128> A_col(static_cast<size_t>(M) * static_cast<size_t>(S));
    transpose_row_to_col(M, S, A_row_major, A_col.data());

    FwScratch<128> p(static_cast<size_t>(S), 1.0 / static_cast<double>(S));
    FwScratch<64> mu(static_cast<size_t>(M), 0.0);
    FwScratch<64> grad(static_cast<size_t>(M), 0.0);
    FwScratch<64> dir(static_cast<size_t>(M), 0.0);
    FwScratch<64> dir_fw(static_cast<size_t>(M), 0.0);
    FwScratch<64> w_arr(static_cast<size_t>(M), 1.0);
    FwScratch<64> w_logit_q(static_cast<size_t>(M), 0.0);

    for (int32_t i = 0; i < M; ++i) {
        const double wi = weights ? weights[i] : 1.0;
        const double qi = std::clamp(q_market[i], 1e-6, 1.0 - 1e-6);
        w_arr[static_cast<size_t>(i)] = wi;
        w_logit_q[static_cast<size_t>(i)] = wi * std::log(qi / (1.0 - qi));
    }

    for (int32_t j = 0; j < S; ++j) {
        const double pj = p[static_cast<size_t>(j)];
        const double* col = A_col.data() + static_cast<size_t>(j) * static_cast<size_t>(M);
        for (int32_t i = 0; i < M; ++i) {
            mu[static_cast<size_t>(i)] += pj * col[i];
        }
    }

    int32_t it = 0;
    double dual_gap = 1.0;

    for (; it < max_iters; ++it) {
        for (int32_t i = 0; i < M; ++i) {
            const double mi = std::clamp(mu[static_cast<size_t>(i)], 1e-12, 1.0 - 1e-12);
            grad[static_cast<size_t>(i)] = w_arr[static_cast<size_t>(i)] * std::log(mi / (1.0 - mi)) -
                                           w_logit_q[static_cast<size_t>(i)];
        }

        double dot_mu_grad = 0.0;
        for (int32_t i = 0; i < M; ++i) {
            dot_mu_grad += mu[static_cast<size_t>(i)] * grad[static_cast<size_t>(i)];
        }

        int32_t s_fw = 0;
        double min_score = std::numeric_limits<double>::infinity();
        int32_t s_away = -1;
        double max_active_score = -std::numeric_limits<double>::infinity();

        for (int32_t j = 0; j < S; ++j) {
            const double* col = A_col.data() + static_cast<size_t>(j) * static_cast<size_t>(M);
            double sc = 0.0;
            for (int32_t i = 0; i < M; ++i) {
                sc += col[i] * grad[static_cast<size_t>(i)];
            }
            if (sc < min_score) {
                min_score = sc;
                s_fw = j;
            }
            if (p[static_cast<size_t>(j)] > 1e-12 && sc > max_active_score) {
                max_active_score = sc;
                s_away = j;
            }
        }

        const double fw_gap = dot_mu_grad - min_score;
        dual_gap = std::max(0.0, fw_gap);
        if (out_gap_history) {
            out_gap_history[it] = dual_gap;
        }
        if (dual_gap <= tol_gap) {
            res.converged = 1;
            break;
        }

        const double* col_fw = A_col.data() + static_cast<size_t>(s_fw) * static_cast<size_t>(M);
        if (!use_away_step || s_away < 0 || s_away == s_fw) {
            // Standard Frank-Wolfe step
            for (int32_t i = 0; i < M; ++i) {
                dir[static_cast<size_t>(i)] = col_fw[i] - mu[static_cast<size_t>(i)];
            }
            const double gamma = kl_step_newton(M, mu.data(), dir.data(), grad.data(), w_arr.data(), w_logit_q.data(), 1.0);
            if (gamma <= 1e-15) break;
            const double om = 1.0 - gamma;
            for (int32_t j = 0; j < S; ++j) p[static_cast<size_t>(j)] *= om;
            p[static_cast<size_t>(s_fw)] += gamma;
            for (int32_t i = 0; i < M; ++i) mu[static_cast<size_t>(i)] += gamma * dir[static_cast<size_t>(i)];
        } else {
            // Pairwise / Blended Away-Step Frank-Wolfe (Lacoste-Julien & Jaggi)
            const double p_away = p[static_cast<size_t>(s_away)];
            const double* col_away = A_col.data() + static_cast<size_t>(s_away) * static_cast<size_t>(M);
            for (int32_t i = 0; i < M; ++i) {
                dir[static_cast<size_t>(i)] = col_fw[i] - col_away[i];
            }
            const double gamma_pw = kl_step_newton(M, mu.data(), dir.data(), grad.data(), w_arr.data(), w_logit_q.data(), p_away);

            if (gamma_pw > 1e-9 || (gamma_pw >= p_away * 0.999 && p_away > 0.0)) {
                p[static_cast<size_t>(s_away)] = std::max(0.0, p_away - gamma_pw);
                if (p[static_cast<size_t>(s_away)] < 1e-13) {
                    p[static_cast<size_t>(s_away)] = 0.0;
                }
                p[static_cast<size_t>(s_fw)] += gamma_pw;
                for (int32_t i = 0; i < M; ++i) {
                    mu[static_cast<size_t>(i)] += gamma_pw * dir[static_cast<size_t>(i)];
                }
            } else if ((max_active_score - dot_mu_grad) > fw_gap && p_away < 1.0 - 1e-12) {
                const double g_max = p_away / (1.0 - p_away);
                for (int32_t i = 0; i < M; ++i) {
                    dir_fw[static_cast<size_t>(i)] = mu[static_cast<size_t>(i)] - col_away[i];
                }
                const double g_aw = kl_step_newton(M, mu.data(), dir_fw.data(), grad.data(), w_arr.data(), w_logit_q.data(), g_max);
                if (g_aw <= 1e-15) break;
                const double op = 1.0 + g_aw;
                for (int32_t j = 0; j < S; ++j) p[static_cast<size_t>(j)] *= op;
                p[static_cast<size_t>(s_away)] = std::max(0.0, p[static_cast<size_t>(s_away)] - g_aw);
                for (int32_t i = 0; i < M; ++i) mu[static_cast<size_t>(i)] += g_aw * dir_fw[static_cast<size_t>(i)];
            } else {
                for (int32_t i = 0; i < M; ++i) {
                    dir_fw[static_cast<size_t>(i)] = col_fw[i] - mu[static_cast<size_t>(i)];
                }
                const double g_fw = kl_step_newton(M, mu.data(), dir_fw.data(), grad.data(), w_arr.data(), w_logit_q.data(), 1.0);
                if (g_fw <= 1e-15) break;
                const double om = 1.0 - g_fw;
                for (int32_t j = 0; j < S; ++j) p[static_cast<size_t>(j)] *= om;
                p[static_cast<size_t>(s_fw)] += g_fw;
                for (int32_t i = 0; i < M; ++i) mu[static_cast<size_t>(i)] += g_fw * dir_fw[static_cast<size_t>(i)];
            }
        }

        if ((it & 31) == 31) {
            double psum = 0.0;
            for (int32_t j = 0; j < S; ++j) psum += p[static_cast<size_t>(j)];
            const double inv = (psum > 0.0) ? (1.0 / psum) : 1.0;
            for (int32_t j = 0; j < S; ++j) p[static_cast<size_t>(j)] *= inv;
            std::fill(mu.data(), mu.data() + M, 0.0);
            for (int32_t j = 0; j < S; ++j) {
                const double pj = p[static_cast<size_t>(j)];
                if (pj == 0.0) continue;
                const double* col = A_col.data() + static_cast<size_t>(j) * static_cast<size_t>(M);
                for (int32_t i = 0; i < M; ++i) mu[static_cast<size_t>(i)] += pj * col[i];
            }
        }
    }

    double psum = 0.0;
    for (int32_t j = 0; j < S; ++j) {
        p[static_cast<size_t>(j)] = std::max(0.0, p[static_cast<size_t>(j)]);
        psum += p[static_cast<size_t>(j)];
    }
    const double inv_sum = (psum > 0.0) ? (1.0 / psum) : (1.0 / static_cast<double>(S));
    for (int32_t j = 0; j < S; ++j) {
        out_p[j] = p[static_cast<size_t>(j)] * inv_sum;
    }
    std::fill(out_mu, out_mu + M, 0.0);
    for (int32_t j = 0; j < S; ++j) {
        const double pj = out_p[j];
        if (pj == 0.0) continue;
        const double* col = A_col.data() + static_cast<size_t>(j) * static_cast<size_t>(M);
        for (int32_t i = 0; i < M; ++i) out_mu[i] += pj * col[i];
    }

    const auto t1 = std::chrono::steady_clock::now();
    res.iterations = it;
    res.kl_divergence = kl_bernoulli_obj(M, out_mu, q_market, weights);
    res.dual_gap = dual_gap;
    res.elapsed_us = std::chrono::duration<double, std::micro>(t1 - t0).count();
    return res;
}

FwBidAskResult solve_fw_bidask_arb(
    int32_t n_contracts,
    int32_t n_states,
    const double* A_row_major,
    const double* q_bid,
    const double* q_ask,
    int32_t max_iters,
    double tol_gap,
    double* out_p,
    double* out_mu,
    double* out_delta,
    double* out_state_payout
) noexcept {
    const auto t0 = std::chrono::steady_clock::now();
    FwBidAskResult res{};

    if (n_contracts <= 0 || n_states <= 0 || !A_row_major || !q_bid || !q_ask ||
        !out_p || !out_mu || !out_delta || !out_state_payout) {
        return res;
    }

    const int32_t M = n_contracts;
    const int32_t S = n_states;

    FwScratch<64 * 128> A_col(static_cast<size_t>(M) * static_cast<size_t>(S));
    transpose_row_to_col(M, S, A_row_major, A_col.data());

    FwScratch<128> p(static_cast<size_t>(S), 1.0 / static_cast<double>(S));
    FwScratch<64> mu(static_cast<size_t>(M), 0.0);
    FwScratch<64> grad(static_cast<size_t>(M), 0.0);
    FwScratch<64> dir(static_cast<size_t>(M), 0.0);

    for (int32_t j = 0; j < S; ++j) {
        const double pj = p[static_cast<size_t>(j)];
        const double* col = A_col.data() + static_cast<size_t>(j) * static_cast<size_t>(M);
        for (int32_t i = 0; i < M; ++i) {
            mu[static_cast<size_t>(i)] += pj * col[i];
        }
    }

    int32_t it = 0;
    double dual_gap = 1.0;

    for (; it < max_iters; ++it) {
        bidask_obj_and_grad(M, mu.data(), q_bid, q_ask, grad.data());

        double dot_mu_grad = 0.0;
        for (int32_t i = 0; i < M; ++i) {
            dot_mu_grad += mu[static_cast<size_t>(i)] * grad[static_cast<size_t>(i)];
        }

        int32_t s_fw = 0;
        double min_sc = std::numeric_limits<double>::infinity();
        int32_t s_away = -1;
        double max_active_sc = -std::numeric_limits<double>::infinity();

        for (int32_t j = 0; j < S; ++j) {
            const double* col = A_col.data() + static_cast<size_t>(j) * static_cast<size_t>(M);
            double sc = 0.0;
            for (int32_t i = 0; i < M; ++i) {
                sc += col[i] * grad[static_cast<size_t>(i)];
            }
            if (sc < min_sc) {
                min_sc = sc;
                s_fw = j;
            }
            if (p[static_cast<size_t>(j)] > 1e-12 && sc > max_active_sc) {
                max_active_sc = sc;
                s_away = j;
            }
        }

        const double fw_gap = dot_mu_grad - min_sc;
        dual_gap = std::max(0.0, fw_gap);
        if (dual_gap <= tol_gap) {
            break;
        }

        const double* col_fw = A_col.data() + static_cast<size_t>(s_fw) * static_cast<size_t>(M);
        if (s_away >= 0 && s_away != s_fw) {
            const double p_away = p[static_cast<size_t>(s_away)];
            const double* col_away = A_col.data() + static_cast<size_t>(s_away) * static_cast<size_t>(M);
            for (int32_t i = 0; i < M; ++i) {
                dir[static_cast<size_t>(i)] = col_fw[i] - col_away[i];
            }
            const double g_pw = bidask_exact_line_search(M, mu.data(), dir.data(), q_bid, q_ask, p_away);
            if (g_pw > 1e-12 || g_pw >= p_away * 0.999) {
                p[static_cast<size_t>(s_away)] = std::max(0.0, p_away - g_pw);
                if (p[static_cast<size_t>(s_away)] < 1e-13) p[static_cast<size_t>(s_away)] = 0.0;
                p[static_cast<size_t>(s_fw)] += g_pw;
                for (int32_t i = 0; i < M; ++i) mu[static_cast<size_t>(i)] += g_pw * dir[static_cast<size_t>(i)];
                continue;
            }
        }

        for (int32_t i = 0; i < M; ++i) {
            dir[static_cast<size_t>(i)] = col_fw[i] - mu[static_cast<size_t>(i)];
        }
        const double g_fw = bidask_exact_line_search(M, mu.data(), dir.data(), q_bid, q_ask, 1.0);
        if (g_fw <= 1e-15) break;
        const double om = 1.0 - g_fw;
        for (int32_t j = 0; j < S; ++j) p[static_cast<size_t>(j)] *= om;
        p[static_cast<size_t>(s_fw)] += g_fw;
        for (int32_t i = 0; i < M; ++i) mu[static_cast<size_t>(i)] += g_fw * dir[static_cast<size_t>(i)];
    }

    double psum = 0.0;
    for (int32_t j = 0; j < S; ++j) {
        p[static_cast<size_t>(j)] = std::max(0.0, p[static_cast<size_t>(j)]);
        psum += p[static_cast<size_t>(j)];
    }
    const double inv = (psum > 0.0) ? (1.0 / psum) : (1.0 / static_cast<double>(S));
    for (int32_t j = 0; j < S; ++j) out_p[j] = p[static_cast<size_t>(j)] * inv;

    std::fill(out_mu, out_mu + M, 0.0);
    for (int32_t j = 0; j < S; ++j) {
        const double pj = out_p[j];
        if (pj == 0.0) continue;
        const double* col = A_col.data() + static_cast<size_t>(j) * static_cast<size_t>(M);
        for (int32_t i = 0; i < M; ++i) out_mu[i] += pj * col[i];
    }

    double l2_viol = 0.0;
    double gross_cost = 0.0;
    double norm_scale = 0.0;

    for (int32_t i = 0; i < M; ++i) {
        const double s = out_mu[i];
        const double c = std::clamp(s, q_bid[i], q_ask[i]);
        const double d_i = s - c;
        out_delta[i] = d_i;
        l2_viol += d_i * d_i;
        norm_scale += std::abs(d_i);
    }

    if (norm_scale > 1e-9) {
        const double inv_l1 = 1.0 / norm_scale;
        for (int32_t i = 0; i < M; ++i) {
            out_delta[i] *= inv_l1;
            if (out_delta[i] > 0.0) {
                gross_cost += out_delta[i] * q_ask[i];
            } else if (out_delta[i] < 0.0) {
                gross_cost += out_delta[i] * q_bid[i];
            }
        }
    } else {
        for (int32_t i = 0; i < M; ++i) out_delta[i] = 0.0;
    }

    double min_pay = std::numeric_limits<double>::infinity();
    double avg_pay = 0.0;
    for (int32_t j = 0; j < S; ++j) {
        const double* col = A_col.data() + static_cast<size_t>(j) * static_cast<size_t>(M);
        double payoff = 0.0;
        for (int32_t i = 0; i < M; ++i) {
            payoff += out_delta[i] * col[i];
        }
        const double net_state_pi = payoff - gross_cost;
        out_state_payout[j] = net_state_pi;
        min_pay = std::min(min_pay, net_state_pi);
        avg_pay += out_p[j] * net_state_pi;
    }

    const auto t1 = std::chrono::steady_clock::now();
    res.iterations = it;
    res.l2_violation = std::sqrt(l2_viol);
    res.dual_gap = dual_gap;
    res.min_state_payout = (norm_scale > 1e-9) ? min_pay : 0.0;
    res.expected_mid_payout = (norm_scale > 1e-9) ? avg_pay : 0.0;
    res.gross_cost = gross_cost;
    res.elapsed_us = std::chrono::duration<double, std::micro>(t1 - t0).count();
    res.arb_found = (norm_scale > 1e-7 && min_pay > 1e-6) ? 1 : 0;
    return res;
}

int32_t size_arb_bundle_l2(
    int32_t n_contracts,
    int32_t n_depth,
    const double* delta,
    double unit_payoff_floor,
    const double* bid_prices,
    const double* bid_sizes,
    const double* ask_prices,
    const double* ask_sizes,
    double taker_fee_bps,
    double legging_lambda,
    double min_lot,
    double max_lot,
    int32_t n_grid,
    double* out_lots,
    double* out_net_ev,
    double* out_gross_edge,
    double* out_slippage_cost,
    double* out_legging_penalty
) noexcept {
    if (n_contracts <= 0 || n_depth <= 0 || n_grid <= 0) return 0;

    // A complete set can only be sized to its shallowest required leg.
    for (int32_t i = 0; i < n_contracts; ++i) {
        if (std::abs(delta[i]) < 1e-8) continue;
        const double* sizes = delta[i] > 0 ? ask_sizes : bid_sizes;
        double depth = 0;
        for (int32_t j = 0; j < n_depth; ++j) depth += sizes[i * n_depth + j];
        max_lot = std::min(max_lot, depth / std::abs(delta[i]));
    }
    if (max_lot < min_lot) min_lot = max_lot = 0;
    double best_net_ev = -1e18;
    int32_t best_idx = 0;

    for (int32_t g = 0; g < n_grid; ++g) {
        const double frac = (n_grid > 1) ? static_cast<double>(g) / static_cast<double>(n_grid - 1) : 0.0;
        const double N = min_lot + frac * (max_lot - min_lot);
        out_lots[g] = N;

        double touch_cost = 0.0;
        double actual_cost = 0.0;
        double leg_pen = 0.0;
        double fees = 0.0;

        for (int32_t i = 0; i < n_contracts; ++i) {
            const double di = delta[i];
            if (std::abs(di) < 1e-8) continue;

            const double req = N * std::abs(di);
            double rem = req;
            double exec_notional = 0.0;
            double total_avail = 0.0;

            if (di > 0.0) {
                const double p0 = ask_prices[i * n_depth];
                touch_cost += req * p0;
                for (int32_t lvl = 0; lvl < n_depth; ++lvl) {
                    const double px = ask_prices[i * n_depth + lvl];
                    const double sz = ask_sizes[i * n_depth + lvl];
                    total_avail += sz;
                    if (rem > 0.0) {
                        const double take = std::min(rem, sz);
                        exec_notional += take * px;
                        rem -= take;
                    }
                }
                actual_cost += exec_notional;
            } else {
                const double p0 = bid_prices[i * n_depth];
                touch_cost -= req * p0;
                for (int32_t lvl = 0; lvl < n_depth; ++lvl) {
                    const double px = bid_prices[i * n_depth + lvl];
                    const double sz = bid_sizes[i * n_depth + lvl];
                    total_avail += sz;
                    if (rem > 0.0) {
                        const double take = std::min(rem, sz);
                        exec_notional += take * px;
                        rem -= take;
                    }
                }
                actual_cost -= exec_notional;
            }

            fees += req * (taker_fee_bps * 1e-4);
            const double depth_ratio = req / std::max(1.0, total_avail * 0.45);
            const double p_miss = 1.0 - std::exp(-0.35 * depth_ratio * depth_ratio);
            leg_pen += legging_lambda * p_miss * req * 0.25;
        }

        const double gross = N * unit_payoff_floor - touch_cost;
        const double slip_fees = (actual_cost - touch_cost) + fees;
        out_gross_edge[g] = gross;
        out_slippage_cost[g] = slip_fees;
        out_legging_penalty[g] = leg_pen;
        out_net_ev[g] = gross - slip_fees - leg_pen;

        if (out_net_ev[g] > best_net_ev) {
            best_net_ev = out_net_ev[g];
            best_idx = g;
        }
    }
    return best_idx;
}

} // namespace polysurface
