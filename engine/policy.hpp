#pragma once
#include "nnue.hpp"
#ifdef JEPA_HORIZON
#include "horizon.hpp"
#endif

namespace jepa {
#ifndef JEPA_HORIZON
#ifdef JEPA_FOCUS200
constexpr int policyWidth=200;
#else
constexpr int policyWidth=32;
#endif
static_assert(policyWidth%8==0 && N==256);
using PolicyHidden=array<float,policyWidth>;
using PolicyLogits=array<float,128>;
using PolicyDeltas=array<float,8>;

struct Policy {
    Vector w[policyWidth];
    PolicyHidden b;
#ifdef JEPA_DELTA
    PolicyHidden changes[8];
    PolicyDeltas intercept, output[128];
#else
    PolicyHidden output[128];
#endif
    PolicyLogits bias;

    void apply(const Vector& x,PolicyLogits& logits,PolicyDeltas* report=nullptr) const {
        PolicyHidden h;
        // Reuse each block of eight input features across independent rows.
        // Multiple accumulators hide the latency of dependent FMA operations.
        for(int i=0;i<policyWidth;i+=8) {
            __m256 sums[8]={};
            for(int j=0;j<512;j+=8) {
                const auto a=_mm256_loadu_ps(&x[j]);
                for(int k=0;k<8;++k)
                    sums[k]=_mm256_fmadd_ps(_mm256_loadu_ps(&w[i+k][j]),a,sums[k]);
            }
            for(int k=0;k<8;++k) {
                __m128 t=_mm_add_ps(_mm256_castps256_ps128(sums[k]),_mm256_extractf128_ps(sums[k],1));
                t=_mm_add_ps(t,_mm_movehl_ps(t,t));
                const float v=_mm_cvtss_f32(_mm_add_ss(t,_mm_shuffle_ps(t,t,1)));
                h[i+k]=max(0.f,v+b[i+k]);
            }
        }
#ifdef JEPA_DELTA
        // Preserve the signed normalized concept changes, with no activation
        // or connection bypassing these eight channels on the way to logits.
        PolicyDeltas delta;
        for(int i=0;i<8;++i) delta[i]=dot(changes[i],h)+intercept[i];
        if(report) *report=delta;
        for(int i=0;i<128;++i) logits[i]=dot(output[i],delta)+bias[i];
#else
        for(int i=0;i<128;++i) logits[i]=dot(output[i],h)+bias[i];
#endif
    }
};
#ifdef JEPA_DELTA
using PolicySet=array<Policy,1>;
static_assert(sizeof(PolicySet)==17832*sizeof(float));
#else
using PolicySet=array<Policy,2>;
static_assert(sizeof(PolicySet)==(policyWidth==200 ? 1026624 : 165120));
#endif
inline unique_ptr<PolicySet> policies;

inline void loadPolicy(const string& path) {
    policies.reset();
    if(!filesystem::exists(path)) return; // Allow a plain tuned evaluator.
    auto pair=load<PolicySet>(path);
    if(!pair) throw invalid_argument("Invalid policy weights: "+path);
    for(const auto& layer:*pair) {
        auto validate=[](const auto& row) {
            for(float value:row) if(!isfinite(value)) throw invalid_argument("Non-finite policy weights");
        };
        for(const auto& row:layer.w) validate(row);
#ifdef JEPA_DELTA
        for(const auto& row:layer.changes) validate(row);
        validate(layer.intercept);
#endif
        for(const auto& row:layer.output) validate(row);
        validate(layer.b);
        validate(layer.bias);
    }
    policies=std::move(pair);
}
#endif

inline int policyTarget(Move m) {
    // Training excluded castling. For inference use the standard UCI king
    // destination instead of the rook square used by the native move type.
    const int from=m.from().index(),to=m.to().index();
    return m.typeOf()==Move::CASTLING ? from+(to>from ? 2 : -2) : to;
}
} // namespace jepa
