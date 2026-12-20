#pragma once
#include "wide.hpp"

namespace jepa {
using PolicyLogits=array<float,128>;
struct alignas(32) HorizonHead {
    float w[64][712],b[64],output[128][64],bias[128];

    // All row lengths are multiples of eight. The file payload is read
    // directly into aligned arrays, independently of the CNN file offset.
    template<int R,int D>
    static void project(const float (&weights)[R][D],const float (&offset)[R],
                        const float (&x)[D],float* out) {
        static_assert(R%8==0 && D%8==0);
        for(int i=0;i<R;i+=8) {
            __m256 sums[8]={};
            for(int j=0;j<D;j+=8) {
                auto input=_mm256_load_ps(x+j);
                for(int k=0;k<8;++k)
                    sums[k]=_mm256_fmadd_ps(input,_mm256_load_ps(weights[i+k]+j),sums[k]);
            }
            for(int k=0;k<8;++k) {
                auto t=_mm_add_ps(_mm256_castps256_ps128(sums[k]),_mm256_extractf128_ps(sums[k],1));
                t=_mm_add_ps(t,_mm_movehl_ps(t,t));
                out[i+k]=_mm_cvtss_f32(_mm_add_ss(t,_mm_shuffle_ps(t,t,1)))+offset[i+k];
            }
        }
    }

    void apply(const float (&x)[712],PolicyLogits& result) const {
        alignas(32) float hidden[64];
        project(w,b,x,hidden);
        for(float& v:hidden) v=max(0.f,v);
        project(output,bias,hidden,result.data());
    }
};
static_assert(N==356 && sizeof(WideFile<712>)==273881*4 && sizeof(HorizonHead)==53952*4);

struct HorizonPolicy {
    WideNet<712> cnn;
    HorizonHead heads[2];
    explicit HorizonPolicy(const WideFile<712>& weights) : cnn(weights) {}
    void apply(const Board& board,int plies,PolicyLogits& scores) const {
        // The CNN sees the board directly. The NNUE does not supply policy features.
        alignas(32) float z[712];
        cnn.embed(board,z);
        heads[plies==7].apply(z,scores);
        if(!plies) {
            PolicyLogits other;
            heads[1].apply(z,other);
            for(int i=0;i<128;++i) scores[i]=(scores[i]+other[i])*.5f;
        }
    }
};
inline unique_ptr<HorizonPolicy> policies;
inline void loadPolicy(const string& path) {
    policies.reset();
    if(!filesystem::exists(path)) return;
    ifstream in(path,ios::binary);
    char magic[8];
    auto raw=make_unique<WideFile<712>>();
    if(!in.read(magic,8) || memcmp(magic,"JPHORIZ1",8) ||
       !in.read(reinterpret_cast<char*>(raw.get()),sizeof(*raw)))
        throw invalid_argument("Invalid horizon model: "+path);
    auto loaded=make_unique<HorizonPolicy>(*raw);
    if(!in.read(reinterpret_cast<char*>(loaded->heads),sizeof(loaded->heads)) || in.peek()!=EOF)
        throw invalid_argument("Invalid horizon heads: "+path);
    policies=std::move(loaded);
}
} // namespace jepa
