#include "polysurface/frank_wolfe.hpp"
#include "polysurface/lob.hpp"
#include "polysurface/svi.hpp"

#include <chrono>
#include <cstdio>
#include <vector>

int main() {
    using namespace polysurface;

    std::printf("=== POLYSURFACE C++20 NATIVE BENCHMARK ===\n\n");

    // 1. Intrusive L3 LOB 5,000,000-message replay benchmark
    const auto lob = run_lob_benchmark(5000000LL, 20261117ULL);
    std::printf("[1] Intrusive L3 Order Book Replay (5,000,000 messages)\n");
    std::printf("    sizeof(OrderNode): %d B | Elapsed: %.2f ms\n", lob.sizeof_order_node, lob.elapsed_ms);
    std::printf("    Throughput       : %.2fM msgs/sec (%.2f ns/msg)\n", lob.msgs_per_sec * 1e-6, lob.ns_per_msg);
    std::printf("    Percentiles below summarize mean ns/op in 16-operation batches.\n");
    std::printf("    Add    (p50/p99/p99.9): %.1f / %.1f / %.1f ns\n", lob.add_p50_ns, lob.add_p99_ns, lob.add_p999_ns);
    std::printf("    Cancel (p50/p99/p99.9): %.1f / %.1f / %.1f ns\n", lob.cancel_p50_ns, lob.cancel_p99_ns, lob.cancel_p999_ns);
    std::printf("    Modify (p50/p99)      : %.1f / %.1f ns\n", lob.modify_p50_ns, lob.modify_p99_ns);
    std::printf("    Match  (p50/p99)      : %.1f / %.1f ns\n", lob.match_p50_ns, lob.match_p99_ns);
    std::printf("    Checksum              : %llu\n\n", static_cast<unsigned long long>(lob.checksum));

    // 2. SVI + Breeden-Litzenberger 200-strike grid benchmark
    const SviParams svi{0.024, 0.095, -0.32, 0.015, 0.24, 30.0 / 365.0};
    constexpr int N_K = 200;
    std::vector<double> strikes(N_K), tv(N_K), iv(N_K), g(N_K), call(N_K), bsd(N_K), skew(N_K), bls(N_K), dens(N_K);
    for (int i = 0; i < N_K; ++i) {
        strikes[i] = 60000.0 + 400.0 * static_cast<double>(i);
    }
    const auto ts0 = std::chrono::steady_clock::now();
    constexpr int SVI_ITERS = 2000;
    double svi_accum = 0.0;
    for (int it = 0; it < SVI_ITERS; ++it) {
        evaluate_svi_grid(svi, 92000.0, 0.996, N_K, strikes.data(),
                          tv.data(), iv.data(), g.data(), call.data(),
                          bsd.data(), skew.data(), bls.data(), dens.data());
        svi_accum += dens[N_K / 2];
    }
    volatile double svi_sink = svi_accum;
    (void)svi_sink;
    const auto ts1 = std::chrono::steady_clock::now();
    const double svi_us = std::chrono::duration<double, std::micro>(ts1 - ts0).count() / SVI_ITERS;
    std::printf("[2] SVI + Breeden-Litzenberger 200-Strike Evaluation\n");
    std::printf("    Mean Latency: %.2f us/surface (%.1f ns/strike)\n\n", svi_us, (svi_us * 1e3) / N_K);

    // 3. Away-Step Frank-Wolfe KL Bregman Projection on 24x32 Event Lattice
    constexpr int M = 24;
    constexpr int S = 32; // 8 BTC brackets x 4 FOMC outcomes
    std::vector<double> A(M * S, 0.0);
    // Rows 0..7: BTC brackets
    for (int b = 0; b < 8; ++b) {
        for (int f = 0; f < 4; ++f) A[b * S + (b * 4 + f)] = 1.0;
    }
    // Rows 8..12: BTC >= threshold (b >= 3,4,5,6,7)
    for (int k = 0; k < 5; ++k) {
        const int b_min = k + 3;
        for (int b = b_min; b < 8; ++b) {
            for (int f = 0; f < 4; ++f) A[(8 + k) * S + (b * 4 + f)] = 1.0;
        }
    }
    // Rows 13..16: FOMC outcomes
    for (int f = 0; f < 4; ++f) {
        for (int b = 0; b < 8; ++b) A[(13 + f) * S + (b * 4 + f)] = 1.0;
    }
    // Rows 17..18: FOMC cumulative cuts
    for (int f = 0; f <= 1; ++f) {
        for (int b = 0; b < 8; ++b) A[17 * S + (b * 4 + f)] = 1.0;
    }
    for (int f = 0; f <= 2; ++f) {
        for (int b = 0; b < 8; ++b) A[18 * S + (b * 4 + f)] = 1.0;
    }
    // Rows 19..23: Joint macro-crypto intersections
    for (int b = 5; b < 8; ++b) for (int f = 0; f <= 1; ++f) A[19 * S + (b * 4 + f)] = 1.0;
    for (int b = 6; b < 8; ++b) for (int f = 0; f <= 1; ++f) A[20 * S + (b * 4 + f)] = 1.0;
    for (int b = 0; b <= 2; ++b) A[21 * S + (b * 4 + 3)] = 1.0;
    for (int b = 5; b < 8; ++b) A[22 * S + (b * 4 + 0)] = 1.0;
    for (int b = 4; b < 8; ++b) for (int f = 0; f <= 2; ++f) A[23 * S + (b * 4 + f)] = 1.0;

    std::vector<double> q(M, 0.25);
    q[0] = 0.04; q[1] = 0.08; q[2] = 0.14; q[3] = 0.22; q[4] = 0.24; q[5] = 0.16; q[6] = 0.08; q[7] = 0.06;
    q[8] = 0.72; q[9] = 0.51; q[10] = 0.29; q[11] = 0.13; q[12] = 0.07;
    q[13] = 0.12; q[14] = 0.45; q[15] = 0.31; q[16] = 0.15;
    q[17] = 0.62; q[18] = 0.86;
    q[19] = 0.24; q[20] = 0.11; q[21] = 0.09; q[22] = 0.06; q[23] = 0.52;

    std::vector<double> p_out(S), mu_out(M);
    const auto fw = solve_fw_kl_bregman(M, S, A.data(), q.data(), nullptr, 500, 1e-10, true, p_out.data(), mu_out.data(), nullptr);
    std::printf("[3] Away-Step Frank-Wolfe KL Bregman Projection (24x32 Event Lattice)\n");
    std::printf("    Iters: %d | KL: %.6f | Dual Gap: %.2e | Latency: %.2f us\n",
                fw.iterations, fw.kl_divergence, fw.dual_gap, fw.elapsed_us);
    return 0;
}
