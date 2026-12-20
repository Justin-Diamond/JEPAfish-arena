#pragma once
#include "nnue.hpp" // Only the shared piece values and piece-square tables.
#include <cstring>

namespace jepa {
template<int D> struct WideFile {
    float first[16][12][3][3], b1[16];
    float second[86][16][3][3], b2[86];
    float third[22][86], b3[22];
    float dense[D][352], b4[D];
    float head[9][D], offset[9];
};
static_assert(sizeof(WideFile<512>)+8==805932);
static_assert(sizeof(WideFile<544>)+8==852268);

inline int wideRules(const Board& board) {
    const auto& values=pieceSquare[board.occ().count()<14];
    auto occ=board.occ();
    int score=0;
    while(occ) {
        int s=occ.pop();
        score+=values[board.at(Square(s))][s];
    }
    return board.sideToMove() ? -score : score;
}

struct WideModel {
    virtual ~WideModel()=default;
    virtual int evaluate(const Board&,float* labels=nullptr) const=0;
    virtual void report(const Board&,bool blended) const=0;
};

template<int D> struct alignas(64) WideNet final : WideModel {
    alignas(64)
    float kernel[12][3][3][16], b1[16];
    float stride[3][3][16][88]={}, b2[88]={};
    float mix[88][24]={}, b3[24]={};
    float dense[16][22][D], b4[D];
    float head[9][D], offset[9];

    explicit WideNet(const WideFile<D>& w) {
        memcpy(b1,w.b1,sizeof(w.b1));
        memcpy(b2,w.b2,sizeof(w.b2));
        memcpy(b3,w.b3,sizeof(w.b3));
        memcpy(b4,w.b4,sizeof(w.b4));
        memcpy(head,w.head,sizeof(w.head));
        memcpy(offset,w.offset,sizeof(w.offset));
        // Sparse scatter reverses the cross-correlation offsets of layer one.
        for(int y=0;y<3;++y) for(int x=0;x<3;++x) {
            for(int p=0;p<12;++p) for(int k=0;k<16;++k)
                kernel[p][y][x][k]=w.first[k][p][2-y][2-x];
            for(int i=0;i<16;++i) for(int o=0;o<86;++o)
                stride[y][x][i][o]=w.second[o][i][y][x];
        }
        for(int i=0;i<86;++i) for(int o=0;o<22;++o) mix[i][o]=w.third[o][i];
        // The training tensor was flattened in channel-major NCHW order.
        for(int s=0;s<16;++s) for(int i=0;i<22;++i) for(int o=0;o<D;++o)
            dense[s][i][o]=w.dense[o][16*i+s];
    }

    static unsigned active(const float* p) {
        auto bits=_mm256_cmp_ps(_mm256_load_ps(p),_mm256_setzero_ps(),_CMP_GT_OQ);
        return _mm256_movemask_ps(bits);
    }

    // Keep one complete spatial cell in SIMD registers. Zero ReLU inputs
    // need no multiply or weight load, including the padded output lanes.
    void project(const float (&map)[10][10][16],int y,int x,float* hidden) const {
        __m256 a[11];
        for(int k=0;k<11;++k) a[k]=_mm256_load_ps(b2+8*k);
        // Centers are at 0, 2, 4, 6. Only the top and left padding can
        // participate in this stride-two convolution, and both equal zero.
        for(int r=(y==0);r<3;++r) for(int f=(x==0);f<3;++f) {
            const auto* in=map[y*2+r][x*2+f];
            unsigned mask=active(in)|(active(in+8)<<8);
            while(mask) {
                const int i=__builtin_ctz(mask);
                const auto v=_mm256_broadcast_ss(in+i);
                for(int k=0;k<11;++k)
                    a[k]=_mm256_fmadd_ps(v,_mm256_load_ps(stride[r][f][i]+8*k),a[k]);
                mask&=mask-1;
            }
        }
        alignas(32) float second[88];
        for(int k=0;k<11;++k) _mm256_store_ps(second+8*k,a[k]);
        __m256 c[3];
        for(int k=0;k<3;++k) c[k]=_mm256_load_ps(b3+8*k);
        for(int j=0;j<88;j+=8) {
            unsigned mask=active(second+j);
            while(mask) {
                const int i=j+__builtin_ctz(mask);
                const auto v=_mm256_broadcast_ss(second+i);
                for(int k=0;k<3;++k) c[k]=_mm256_fmadd_ps(v,_mm256_load_ps(mix[i]+8*k),c[k]);
                mask&=mask-1;
            }
        }
        alignas(32) float third[24];
        for(int k=0;k<3;++k) _mm256_store_ps(third+8*k,c[k]);
        unsigned mask=active(third)|(active(third+8)<<8)|(active(third+16)<<16);
        while(mask) {
            const int i=__builtin_ctz(mask);
            const auto v=_mm256_broadcast_ss(third+i);
            const auto* row=dense[4*y+x][i];
            for(int j=0;j<D;j+=8) {
                const auto prev=_mm256_load_ps(hidden+j);
                _mm256_store_ps(hidden+j,_mm256_fmadd_ps(v,_mm256_load_ps(row+j),prev));
            }
            mask&=mask-1;
        }
    }

    float readout(const float* z,int i) const {
        auto sum=_mm256_setzero_ps();
        for(int j=0;j<D;j+=8)
            sum=_mm256_fmadd_ps(_mm256_load_ps(z+j),_mm256_load_ps(head[i]+j),sum);
        auto t=_mm_add_ps(_mm256_castps256_ps128(sum),_mm256_extractf128_ps(sum,1));
        t=_mm_add_ps(t,_mm_movehl_ps(t,t));
        return _mm_cvtss_f32(_mm_add_ss(t,_mm_shuffle_ps(t,t,1)))+offset[i];
    }

    void embed(const Board& board,float (&z)[D]) const {
        alignas(32) float map[10][10][16];
        for(auto& row:map) for(auto& cell:row) memcpy(cell,b1,sizeof(b1));
        const int flip=board.sideToMove();
        auto occ=board.occ();
        while(occ) {
            const int sq=occ.pop(), view=sq^(flip*56);
            const int p=(int(board.at(Square(sq)))+flip*6)%12;
            for(int y=0;y<3;++y) for(int x=0;x<3;++x) {
                float* dst=map[(view>>3)+y][(view&7)+x];
                for(int i=0;i<16;i+=8)
                    _mm256_store_ps(dst+i,_mm256_add_ps(_mm256_load_ps(dst+i),
                                                         _mm256_load_ps(kernel[p][y][x]+i)));
            }
        }
        memcpy(z,b4,sizeof(z));
        for(int y=0;y<4;++y) for(int x=0;x<4;++x) project(map,y,x,z);
        for(int j=0;j<D;j+=8)
            _mm256_store_ps(z+j,_mm256_min_ps(_mm256_set1_ps(1),_mm256_max_ps(_mm256_load_ps(z+j),_mm256_setzero_ps())));
    }

    int evaluate(const Board& board,float* labels=nullptr) const override {
        alignas(32) float z[D];
        embed(board,z);
        if(labels) for(int k=0;k<8;++k) labels[k]=readout(z,k+1);
        return int(round(clamp(100.f*readout(z,0),-20000.f,20000.f)));
    }

    void report(const Board& board,bool blended) const override {
        float labels[8];
        const int neural=evaluate(board,labels), rules=wideRules(board), flip=board.sideToMove();
        ostringstream out;
        out<<"info string jepa {\"mode\":\""<<(blended ? "blended" : "conv")
           <<"\",\"evalCp\":"<<(blended ? (neural+rules)/2 : neural)
           <<",\"neuralCp\":"<<neural<<",\"rulesCp\":"<<rules<<",\"current\":[";
        for(int i=0;i<8;i+=2) {
            const float scale=i ? 100.f : 40.f;
            out<<(i ? ",[" : "[")<<round(labels[i+flip]*scale*1000)/1000<<','
               <<round(labels[i+1-flip]*scale*1000)/1000<<']';
        }
        cout<<out.str()<<"]}\n";
    }
};

#ifndef JEPA_HORIZON
inline unique_ptr<WideModel> net;
template<int D> inline void readWide(ifstream& in,const string& name) {
    auto w=make_unique<WideFile<D>>();
    if(!in.read(reinterpret_cast<char*>(w.get()),sizeof(WideFile<D>)) || in.peek()!=EOF)
        throw invalid_argument("Missing or invalid wide model: "+name);
    net=make_unique<WideNet<D>>(*w);
}
inline void loadNetwork(const string& name) {
    net.reset();
    ifstream in(name,ios::binary);
    char magic[8];
    if(in.read(magic,8)) {
        if(!memcmp(magic,"JPWIDE01",8)) return readWide<512>(in,name);
        if(!memcmp(magic,"JPWIDE02",8)) return readWide<544>(in,name);
        if(!memcmp(magic,"JPWIDE03",8)) return readWide<712>(in,name);
    }
    throw invalid_argument("Missing or invalid wide model: "+name);
}
#endif
} // namespace jepa
