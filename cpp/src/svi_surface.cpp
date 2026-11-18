#include "polysurface/svi.hpp"

#include <algorithm>
#include <cmath>

namespace polysurface {

namespace {

inline constexpr double kInvSqrt2 = 0.70710678118654752440;
inline constexpr double kInvSqrt2Pi = 0.39894228040143267794;

inline double norm_pdf(double x) noexcept {
    return kInvSqrt2Pi * std::exp(-0.5 * x * x);
}

inline double norm_cdf(double x) noexcept {
    return 0.5 * std::erfc(-x * kInvSqrt2);
}

} // namespace

SviEvalSlice evaluate_svi_point(
    const SviParams& params,
    double forward,
    double strike,
    double discount_factor
) noexcept {
    SviEvalSlice out{};
    if (forward <= 0.0 || strike <= 0.0 || params.T <= 0.0) {
        return out;
    }

    const double k = std::log(strike / forward);
    const double dx = k - params.m;
    const double s2 = params.sigma * params.sigma;
    const double root = std::sqrt(dx * dx + s2);
    const double inv_root = 1.0 / root;

    const double w = std::max(1e-8, params.a + params.b * (params.rho * dx + root));
    const double dw = params.b * (params.rho + dx * inv_root);
    const double d2w = params.b * s2 * inv_root * inv_root * inv_root;

    const double sqrt_w = std::sqrt(w);
    const double inv_sqrt_w = 1.0 / sqrt_w;
    const double d1 = (-k * inv_sqrt_w) + 0.5 * sqrt_w;
    const double d2 = d1 - sqrt_w;

    const double nd1 = norm_cdf(d1);
    const double nd2 = norm_cdf(d2);
    const double phi_d2 = norm_pdf(d2);

    const double term1 = 1.0 - (k * dw) / (2.0 * w);
    const double g = term1 * term1 - 0.25 * dw * dw * (1.0 / w + 0.25) + 0.5 * d2w;

    const double skew_corr = -(phi_d2 * dw) / (2.0 * sqrt_w);
    const double survival = std::clamp(nd2 + skew_corr, 0.0, 1.0);
    const double density = std::max(0.0, (phi_d2 / (strike * sqrt_w)) * g);

    out.total_variance = w;
    out.implied_vol = std::sqrt(w / params.T);
    out.dw_dk = dw;
    out.d2w_dk2 = d2w;
    out.durrleman_g = g;
    out.bs_call_undisc = discount_factor * (forward * nd1 - strike * nd2);
    out.bs_flat_digital = nd2;
    out.skew_correction = skew_corr;
    out.bl_survival_prob = survival;
    out.bl_density = density;
    return out;
}

void evaluate_svi_grid(
    const SviParams& params,
    double forward,
    double discount_factor,
    int32_t n_strikes,
    const double* strikes,
    double* out_total_var,
    double* out_iv,
    double* out_g,
    double* out_call,
    double* out_bs_digital,
    double* out_skew_corr,
    double* out_bl_survival,
    double* out_bl_density
) noexcept {
    if (n_strikes <= 0 || !strikes) return;
    if (forward <= 0.0 || params.T <= 0.0) {
        for (int32_t i = 0; i < n_strikes; ++i) {
            if (out_total_var) out_total_var[i] = 0.0;
            if (out_iv) out_iv[i] = 0.0;
            if (out_g) out_g[i] = 0.0;
            if (out_call) out_call[i] = 0.0;
            if (out_bs_digital) out_bs_digital[i] = 0.0;
            if (out_skew_corr) out_skew_corr[i] = 0.0;
            if (out_bl_survival) out_bl_survival[i] = 0.0;
            if (out_bl_density) out_bl_density[i] = 0.0;
        }
        return;
    }

    const double inv_T = 1.0 / params.T;
    const double s2 = params.sigma * params.sigma;
    const double a = params.a;
    const double b = params.b;
    const double rho = params.rho;
    const double m = params.m;

    for (int32_t i = 0; i < n_strikes; ++i) {
        const double strike = strikes[i];
        if (strike <= 0.0) {
            if (out_total_var) out_total_var[i] = 0.0;
            if (out_iv) out_iv[i] = 0.0;
            if (out_g) out_g[i] = 0.0;
            if (out_call) out_call[i] = 0.0;
            if (out_bs_digital) out_bs_digital[i] = 0.0;
            if (out_skew_corr) out_skew_corr[i] = 0.0;
            if (out_bl_survival) out_bl_survival[i] = 0.0;
            if (out_bl_density) out_bl_density[i] = 0.0;
            continue;
        }

        const double k = std::log(strike / forward);
        const double dx = k - m;
        const double root = std::sqrt(dx * dx + s2);
        const double inv_root = 1.0 / root;

        const double w = std::max(1e-8, a + b * (rho * dx + root));
        const double dw = b * (rho + dx * inv_root);
        const double d2w = b * s2 * inv_root * inv_root * inv_root;

        const double sqrt_w = std::sqrt(w);
        const double inv_sqrt_w = 1.0 / sqrt_w;
        const double d1 = (-k * inv_sqrt_w) + 0.5 * sqrt_w;
        const double d2 = d1 - sqrt_w;

        const double nd1 = norm_cdf(d1);
        const double nd2 = norm_cdf(d2);
        const double phi_d2 = norm_pdf(d2);

        const double term1 = 1.0 - (k * dw) / (2.0 * w);
        const double g = term1 * term1 - 0.25 * dw * dw * (1.0 / w + 0.25) + 0.5 * d2w;

        const double skew_corr = -(phi_d2 * dw) / (2.0 * sqrt_w);
        const double survival = std::clamp(nd2 + skew_corr, 0.0, 1.0);
        const double density = std::max(0.0, (phi_d2 / (strike * sqrt_w)) * g);

        if (out_total_var) out_total_var[i] = w;
        if (out_iv) out_iv[i] = std::sqrt(w * inv_T);
        if (out_g) out_g[i] = g;
        if (out_call) out_call[i] = discount_factor * (forward * nd1 - strike * nd2);
        if (out_bs_digital) out_bs_digital[i] = nd2;
        if (out_skew_corr) out_skew_corr[i] = skew_corr;
        if (out_bl_survival) out_bl_survival[i] = survival;
        if (out_bl_density) out_bl_density[i] = density;
    }
}

} // namespace polysurface
