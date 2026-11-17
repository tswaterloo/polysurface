#pragma once

#include <cstdint>

namespace polysurface {

struct SviParams {
    double a;
    double b;
    double rho;
    double m;
    double sigma;
    double T;
};

struct SviEvalSlice {
    double total_variance;
    double implied_vol;
    double dw_dk;
    double d2w_dk2;
    double durrleman_g;
    double bs_call_undisc;
    double bs_flat_digital;
    double skew_correction;
    double bl_survival_prob;
    double bl_density;
};

SviEvalSlice evaluate_svi_point(
    const SviParams& params,
    double forward,
    double strike,
    double discount_factor = 1.0
) noexcept;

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
) noexcept;

} // namespace polysurface
