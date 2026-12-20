#pragma once
// Private replacement for wide.hpp in the isolated JEPA_WIDE build. The
// preprocessor excludes the NNUE network but retains its piece-square table.
#include "nnue.hpp"
#include <cstring>

namespace jepa {
struct GridFile {
    float conv1[13][12][3][3], b1[13];
    float conv2[32][13][3][3], b2[32];
    float conv3[23][32], b3[23];
    float dense[384][368], b4[384];
    float head[9][384], out[9];
};
static_assert(sizeof(GridFile)==(148033+8*385)*sizeof(float));
static_assert(sizeof(GridFile)+8==604460);

inline int wideRules(const Board& b) {
    auto occ=b.occ();
    const auto& values=pieceSquare[occ.count()<14];
    int sum=0;
    while(occ) {
        int sq=occ.pop();
        sum+=values[b.at(Square(sq))][sq];
    }
    return b.sideToMove() ? -sum : sum;
}

struct alignas(64) GridNet {
    // 13 -> 16 and 23 -> 24 are zero padding in memory only. Each AVX load
    // spans eight output channels, and each active input is broadcast once.
    float first[12][3][3][16]={}, b1[16]={};
    float stride[3][3][13][32], b2[32];
    float mix[32][24]={}, b3[24]={};
    float dense[16][23][384], b4[384];
    float head[9][384], out[9];

    explicit GridNet(const GridFile& w) {
        memcpy(b1,w.b1,sizeof(w.b1));
        memcpy(b2,w.b2,sizeof(w.b2));
        memcpy(b3,w.b3,sizeof(w.b3));
        memcpy(b4,w.b4,sizeof(w.b4));
        memcpy(head,w.head,sizeof(w.head));
        memcpy(out,w.out,sizeof(w.out));
        for(int y=0;y<3;++y) for(int x=0;x<3;++x) {
            // Reverse PyTorch cross-correlation for input-driven scatter.
            for(int p=0;p<12;++p) for(int o=0;o<13;++o)
                first[p][y][x][o]=w.conv1[o][p][2-y][2-x];
            for(int i=0;i<13;++i) for(int o=0;o<32;++o)
                stride[y][x][i][o]=w.conv2[o][i][y][x];
        }
        for(int i=0;i<32;++i) for(int o=0;o<23;++o) mix[i][o]=w.conv3[o][i];
        for(int s=0;s<16;++s) for(int i=0;i<23;++i) for(int o=0;o<384;++o)
            dense[s][i][o]=w.dense[o][16*i+s];
    }

    static unsigned active(const float* v) {
        return _mm256_movemask_ps(_mm256_cmp_ps(_mm256_load_ps(v),_mm256_setzero_ps(),_CMP_GT_OQ));
    }

    void cell(const float (&map)[10][10][16], int y, int x, float* hidden) const {
        __m256 a[4];
        for(int j=0;j<4;++j) a[j]=_mm256_load_ps(b2+8*j);
        // Output centers lie at (0,2,4,6) in both dimensions. Skip the top
        // and left map borders because the stride-two input padding is zero.
        for(int r=(y==0);r<3;++r) for(int f=(x==0);f<3;++f) {
            const float* src=map[2*y+r][2*x+f];
            unsigned mask=active(src)|(active(src+8)<<8);
            while(mask) {
                int i=__builtin_ctz(mask);
                __m256 v=_mm256_broadcast_ss(src+i);
                for(int j=0;j<4;++j)
                    a[j]=_mm256_fmadd_ps(v,_mm256_load_ps(stride[r][f][i]+8*j),a[j]);
                mask&=mask-1;
            }
        }
        alignas(32) float second[32], third[24];
        __m256 c[3];
        for(int j=0;j<3;++j) c[j]=_mm256_load_ps(b3+8*j);
        for(int k=0;k<4;++k) {
            _mm256_store_ps(second+8*k,a[k]);
            unsigned mask=active(second+8*k);
            while(mask) {
                int i=8*k+__builtin_ctz(mask);
                __m256 v=_mm256_broadcast_ss(second+i);
                for(int j=0;j<3;++j)
                    c[j]=_mm256_fmadd_ps(v,_mm256_load_ps(mix[i]+8*j),c[j]);
                mask&=mask-1;
            }
        }
        for(int j=0;j<3;++j) _mm256_store_ps(third+8*j,c[j]);
        unsigned mask=active(third)|(active(third+8)<<8)|(active(third+16)<<16);
        while(mask) {
            int i=__builtin_ctz(mask);
            __m256 v=_mm256_broadcast_ss(third+i);
            const float* w=dense[4*y+x][i];
            for(int j=0;j<384;j+=8)
                _mm256_store_ps(hidden+j,_mm256_fmadd_ps(v,_mm256_load_ps(w+j),_mm256_load_ps(hidden+j)));
            mask&=mask-1;
        }
    }

    float readout(const float* z,int i) const {
        auto acc=_mm256_setzero_ps();
        for(int j=0;j<384;j+=8)
            acc=_mm256_fmadd_ps(_mm256_load_ps(z+j),_mm256_load_ps(head[i]+j),acc);
        auto t=_mm_add_ps(_mm256_castps256_ps128(acc),_mm256_extractf128_ps(acc,1));
        t=_mm_add_ps(t,_mm_movehl_ps(t,t));
        return _mm_cvtss_f32(_mm_add_ss(t,_mm_shuffle_ps(t,t,1)))+out[i];
    }

    int evaluate(const Board& b, float* labels=nullptr) const {
        alignas(32) float map[10][10][16], z[384];
        for(auto& row:map) for(auto& square:row) memcpy(square,b1,sizeof(b1));
        const int flip=b.sideToMove();
        auto occ=b.occ();
        while(occ) {
            int sq=occ.pop(), view=sq^(56*flip);
            int p=(int(b.at(Square(sq)))+6*flip)%12;
            for(int y=0;y<3;++y) for(int x=0;x<3;++x) {
                float* dst=map[(view>>3)+y][(view&7)+x];
                for(int i=0;i<16;i+=8)
                    _mm256_store_ps(dst+i,_mm256_add_ps(_mm256_load_ps(dst+i),
                                                         _mm256_load_ps(first[p][y][x]+i)));
            }
        }
        memcpy(z,b4,sizeof(z));
        for(int y=0;y<4;++y) for(int x=0;x<4;++x) cell(map,y,x,z);
        for(int i=0;i<384;i+=8)
            _mm256_store_ps(z+i,_mm256_min_ps(_mm256_set1_ps(1),
                _mm256_max_ps(_mm256_load_ps(z+i),_mm256_setzero_ps())));
        if(labels) for(int i=0;i<8;++i) labels[i]=readout(z,i+1);
        return int(round(clamp(100.f*readout(z,0),-20000.f,20000.f)));
    }

    void report(const Board& b, bool blended) const {
        float labels[8];
        const int cp=evaluate(b,labels), rules=wideRules(b), score=blended ? (cp+rules)/2 : cp;
        const int flip=b.sideToMove(), sign=flip?-1:1;
        // The wide evaluator fields use side-to-move. blendCp and the concept
        // pairs follow the White-oriented convention used by the NNUE worker.
        ostringstream text;
        text<<"info string jepa {\"mode\":\""<<(blended ? "blended" : "conv")
            <<"\",\"evalCp\":"<<score<<",\"neuralCp\":"<<cp<<",\"rulesCp\":"<<rules
            <<",\"predictions\":0,\"blendCp\":["<<sign*cp<<','<<sign*rules<<','<<sign*score
            <<"],\"current\":[";
        for(int i=0;i<8;i+=2) {
            float scale=i ? 100.f : 40.f;
            text<<(i?",[":"[")<<round(labels[i+flip]*scale*1000)/1000<<','
                <<round(labels[i+1-flip]*scale*1000)/1000<<']';
        }
        cout<<text.str()<<"]}\n";
    }
};

inline unique_ptr<GridNet> net;
inline void loadNetwork(const string& name) {
    net.reset();
    ifstream in(name,ios::binary);
    char magic[8];
    auto w=make_unique<GridFile>();
    if(!in.read(magic,8) || memcmp(magic,"JPG38401",8) ||
       !in.read(reinterpret_cast<char*>(w.get()),sizeof(GridFile)) || in.peek()!=EOF)
        throw invalid_argument("Missing or invalid grid384 model: "+name);
    net=make_unique<GridNet>(*w);
}
} // namespace jepa
