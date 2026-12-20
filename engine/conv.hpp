#pragma once
#include "vendor/chess.hpp"
#include <algorithm>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <immintrin.h>
#include <iostream>
#include <memory>
#include <sstream>

namespace jepa {
using namespace chess;
using namespace std;

// Capture ordering only. These constants do not enter the static score.
constexpr int pieceValue[]={100,320,330,500,900,0,0};

struct ConvFile {
    float first[32][12][3][3], bias1[32];
    float second[16][32], bias2[16];
    float readout[16][64], offset;
};
static_assert(sizeof(ConvFile)==5041*sizeof(float));

struct alignas(32) ConvNet {
    float kernel[12][3][3][32], bias1[32];
    float mix[32][16], bias2[16], readout[64][16], offset;

    explicit ConvNet(const ConvFile& w) {
        for(int i=0;i<32;++i) {
            bias1[i]=w.bias1[i];
            // Sparse scatter reverses the spatial offsets of PyTorch cross-correlation.
            for(int p=0;p<12;++p)
                for(int r=0;r<3;++r)
                    for(int f=0;f<3;++f)
                        kernel[p][r][f][i]=w.first[i][p][2-r][2-f];
            for(int o=0;o<16;++o) mix[i][o]=w.second[o][i];
        }
        for(int o=0;o<16;++o) {
            bias2[o]=w.bias2[o];
            for(int s=0;s<64;++s) readout[s][o]=w.readout[o][s];
        }
        offset=w.offset;
    }

    int evaluate(const Board& board) const {
        // Rebuild the full spatial map for every call. An ignored one-cell rim
        // lets all pieces use the identical 3x3 loop, including edge squares.
        alignas(32) float map[10][10][32];
        for(auto& row:map) for(auto& cell:row) memcpy(cell,bias1,sizeof(bias1));
        const int flip=board.sideToMove()==Color::BLACK;
        auto occ=board.occ();
        while(occ) {
            const int sq=occ.pop(), view=sq^(flip*56);
            const int piece=(int(board.at(Square(sq)))+flip*6)%12;
            for(int y=0;y<3;++y) for(int x=0;x<3;++x) {
                float* dst=map[(view>>3)+y][(view&7)+x];
                for(int k=0;k<32;k+=8)
                    _mm256_store_ps(dst+k,_mm256_add_ps(_mm256_load_ps(dst+k),
                                                        _mm256_load_ps(kernel[piece][y][x]+k)));
            }
        }
        const auto zero=_mm256_setzero_ps();
        auto sum=zero;
        // Four squares in parallel keep eight independent FMA chains busy.
        for(int s=0;s<64;s+=4) {
            __m256 a[4],b[4];
            for(int j=0;j<4;++j) {
                a[j]=_mm256_load_ps(bias2);
                b[j]=_mm256_load_ps(bias2+8);
            }
            for(int i=0;i<32;++i) {
                auto u=_mm256_load_ps(mix[i]),v=_mm256_load_ps(mix[i]+8);
                for(int j=0;j<4;++j) {
                    auto f=_mm256_max_ps(zero,_mm256_broadcast_ss(&map[1+(s>>3)][1+(s&7)+j][i]));
                    a[j]=_mm256_fmadd_ps(f,u,a[j]);
                    b[j]=_mm256_fmadd_ps(f,v,b[j]);
                }
            }
            for(int j=0;j<4;++j) {
                sum=_mm256_fmadd_ps(_mm256_max_ps(zero,a[j]),_mm256_load_ps(readout[s+j]),sum);
                sum=_mm256_fmadd_ps(_mm256_max_ps(zero,b[j]),_mm256_load_ps(readout[s+j]+8),sum);
            }
        }
        auto t=_mm_add_ps(_mm256_castps256_ps128(sum),_mm256_extractf128_ps(sum,1));
        t=_mm_add_ps(t,_mm_movehl_ps(t,t));
        float pawns=_mm_cvtss_f32(_mm_add_ss(t,_mm_shuffle_ps(t,t,1)))+offset;
        return int(round(clamp(pawns,-200.f,200.f)*100.f));
    }
};

inline unique_ptr<ConvNet> net;
inline void loadNetwork(const string& name) {
    net.reset();
    ifstream in(name,ios::binary);
    char magic[8];
    ConvFile raw;
    if(!in.read(magic,8) || memcmp(magic,"JPCONV01",8) ||
       !in.read(reinterpret_cast<char*>(&raw),sizeof(raw)) || in.peek()!=EOF)
        throw invalid_argument("Missing or invalid convolutional model: "+name);
    net=make_unique<ConvNet>(raw);
}
} // namespace jepa
