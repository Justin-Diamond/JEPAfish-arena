#pragma once
#include "vendor/chess.hpp"
#include <algorithm>
#include <array>
#include <cctype>
#include <cmath>
#include <filesystem>
#include <fstream>
#ifdef __wasm__
#include <wasm_simd128.h>
#else
#include <immintrin.h>
#endif
#include <iostream>
#include <memory>
#include <sstream>

namespace jepa {
using namespace chess;
using namespace std;
#ifndef JEPA_WIDE
#ifdef JEPA_LARGE
constexpr int N = 456;
#elif defined(JEPA_WIDTH712)
constexpr int N = 356;
#elif defined(JEPA_WIDTH520)
constexpr int N = 260;
#elif defined(JEPA_MINNOW)
constexpr int N = 12;
#elif defined(JEPA_WIDTH384)
constexpr int N = 192;
#else
constexpr int N = 256;
#endif
static_assert((2*N)%8==0);
using Half = array<float,N>;
using Vector = array<float,2*N>;
using Hidden = array<float,64>;

struct Network {
    Half features[768], bias;
    Vector head[9];
    float output[9];
};
struct Predictor {
    Vector w[64];
    Hidden b, v[2*N];
    Vector c;
};
static_assert(sizeof(Network)==(787*N+9)*sizeof(float));
static_assert(sizeof(Predictor)==(258*N+64)*sizeof(float));

template<class T>
unique_ptr<T> load(const string& name) {
    auto model = make_unique<T>();
    ifstream in(name, ios::binary);
    if (!in.read(reinterpret_cast<char*>(model.get()),sizeof(T)) || in.peek()!=EOF) return {};
    return model;
}

inline unique_ptr<Network> net;
inline unique_ptr<Predictor[]> pred;
inline bool flex=false;
inline int defaultHorizon=4;
inline bool structuralConcepts=false;

struct Additive {
    array<float,4> weights;
    Vector residual;
    float bias;
};
inline unique_ptr<Additive> additive;
#ifdef JEPA_POLICY
inline void loadPolicy(const string& path);
#endif
#ifdef JEPA_BOOSTED
inline void loadBoosted(const Network& model,const string& path);
#endif

#ifdef JEPA_FIRST
// The value row is just the sum of the eight readout rows with fixed signs.
// Check every coefficient (and intercept) before allowing this engine to play.
constexpr array<float,4> firstWeights={40.f,1.f,2.f,1.f};
inline void validateFirst(const Network& model) {
    for(int j=0;j<=2*N;++j) {
        auto coeff=[&](int k){ return j==2*N ? model.output[k] : model.head[k][j]; };
        float total=0;
        for(int k=0;k<4;++k)
            total+=firstWeights[k]*(coeff(2*k+1)-coeff(2*k+2));
        if(!(abs(total-coeff(0))<=.00001f*(1.f+abs(total))))
            throw invalid_argument("Expected JEPA-first concept weights");
    }
}
#endif

#ifndef __wasm__
// The eight concept heads are linear. Fold the four weighted differences into
// the search readout once, preserving head zero for the separate root report.
inline void loadNetwork(const string& path) {
    net.reset();
    pred.reset();
    flex=false;
    defaultHorizon=4;
    additive.reset();
    structuralConcepts=false;
    auto model=load<Network>(path);
    if(!model) throw invalid_argument("Model not loaded: "+path);
#ifdef JEPA_POLICY
    loadPolicy(path+".policy");
#endif
#if defined(JEPA_NAMED) || defined(JEPA_SINGLE)
#ifdef JEPA_PRESEARCH
    static_assert(N==260 || N==192);
    constexpr int firstSelector=N-4;
#else
    static_assert(N==356);
    constexpr int firstSelector=252;
#endif
    for(int k=0;k<8;++k) {
        if(model->output[k+1]!=0) throw invalid_argument("Unexpected named bias");
        for(int j=0;j<2*N;++j)
            if(model->head[k+1][j]!=(j==firstSelector+k/2+(k%2)*N ? 1.f : 0.f))
                throw invalid_argument("Expected named concept selectors");
    }
#ifdef JEPA_SINGLE
    defaultHorizon=6;
    const string sidecar=path+".pred";
    if(filesystem::exists(sidecar)) {
        const auto bytes=filesystem::file_size(sidecar);
        flex=bytes==3*sizeof(Predictor);
        if(!flex && bytes!=sizeof(Predictor))
            throw invalid_argument("Expected a shared or three-head "+to_string(2*N)+" predictor");
        const int count=flex ? 3 : 1;
        auto heads=make_unique<Predictor[]>(count);
        ifstream in(sidecar,ios::binary);
        if(!in.read(reinterpret_cast<char*>(heads.get()),sizeof(Predictor)*count)
           || in.peek()!=EOF) throw invalid_argument("Invalid "+to_string(2*N)+" predictor: "+sidecar);
        pred=std::move(heads);
    }
#endif
#elif defined(JEPA_BOOSTED)
    loadBoosted(*model,path+".boost");
    defaultHorizon=6;
#else
#ifdef JEPA_FIRST
    validateFirst(*model);
    flex=true;
    defaultHorizon=6;
#else
    string name=filesystem::path(path).filename().string();
    for(char& ch:name) ch=char(tolower(static_cast<unsigned char>(ch)));
    const string sidecar=path+".add";
    const bool structuralAdditive=name=="structural.nnue" || name=="structural-only.nnue";
    const bool structuralJepa=name=="structural-jepa.nnue";
    if(structuralAdditive || name=="residual.nnue" || name=="concepts.nnue" ||
       (!structuralJepa && filesystem::exists(sidecar))) {
        auto w=load<array<float,4>>(sidecar);
        if(!w || !all_of(w->begin(),w->end(),[](float v){return isfinite(v);}))
            throw invalid_argument("Missing or invalid additive weights: "+sidecar);
        additive=make_unique<Additive>(Additive{*w,model->head[0],model->output[0]});
        for(int k=0;k<4;++k) {
            int a=1+2*k, b=a+1;
            for(int j=0;j<2*N;++j)
                model->head[0][j]+=(*w)[k]*(model->head[a][j]-model->head[b][j]);
            model->output[0]+=(*w)[k]*(model->output[a]-model->output[b]);
        }
    }
    const bool adaptiveSix=name=="flex6.nnue" || name=="jepafish-v1.nnue" || name=="large-fish.nnue";
    flex=name=="flex.nnue" || adaptiveSix;
    if(adaptiveSix || name=="fixed6.nnue") defaultHorizon=6;
    structuralConcepts=structuralAdditive || structuralJepa;
#endif
    const int count=flex ? 3 : 1;
    auto heads=make_unique<Predictor[]>(count);
    ifstream in(path+".pred",ios::binary);
    if(in.read(reinterpret_cast<char*>(heads.get()),sizeof(Predictor)*count) && in.peek()==EOF)
        pred=std::move(heads);
    else if(flex) throw invalid_argument("Missing or invalid flex predictors: "+path+".pred");
    else if(defaultHorizon==6) throw invalid_argument("Missing or invalid fixed6 predictor: "+path+".pred");
#endif
    net=std::move(model);
}
#endif

// Summing in eight lanes maintains high SIMD throughput without globally enabling fast math.
template<size_t D>
inline float dot(const array<float,D>& x, const array<float,D>& y) {
#ifdef __wasm__
    // WebAssembly SIMD has four lanes per vector. Retain both halves of the
    // native accumulator and the same horizontal reduction order.
    v128_t lo=wasm_f32x4_splat(0),hi=lo;
    for(size_t i=0;i<D;i+=8) {
        lo=wasm_f32x4_add(lo,wasm_f32x4_mul(wasm_v128_load(&x[i]),wasm_v128_load(&y[i])));
        hi=wasm_f32x4_add(hi,wasm_f32x4_mul(wasm_v128_load(&x[i+4]),wasm_v128_load(&y[i+4])));
    }
    auto t=wasm_f32x4_add(lo,hi);
    return (wasm_f32x4_extract_lane(t,0)+wasm_f32x4_extract_lane(t,2))
          +(wasm_f32x4_extract_lane(t,1)+wasm_f32x4_extract_lane(t,3));
#else
    __m256 s=_mm256_setzero_ps();
    for (int i=0;i<D;i+=8)
        s=_mm256_fmadd_ps(_mm256_loadu_ps(&x[i]),_mm256_loadu_ps(&y[i]),s);
    __m128 t=_mm_add_ps(_mm256_castps256_ps128(s),_mm256_extractf128_ps(s,1));
    t=_mm_add_ps(t,_mm_movehl_ps(t,t));
    return _mm_cvtss_f32(_mm_add_ss(t,_mm_shuffle_ps(t,t,1)));
#endif
}

inline float clip(float x) {return clamp(x,0.f,1.f);}
#endif

constexpr int pieceValue[]={100,320,330,500,900,0,0};
#ifndef JEPA_FIRST
// White-oriented integer contributions in both phases. Switching phase at 14
// pieces must also update the value of the stationary king.
inline const auto pieceSquare=[] {
    array<array<array<int,64>,12>,2> table{};
    for(int phase=0;phase<2;++phase) for(int p=0;p<12;++p) for(int s=0;s<64;++s) {
        int rank=(s>>3) ^ (p>=6 ? 7 : 0);
        int center=14-abs(2*(s%8)-7)-abs(2*rank-7);
        int bonus=0;
        switch(p%6) {
            case 0: bonus=rank*rank*2+center; break;
            case 1: bonus=center*5; break;
            case 2: bonus=center*2; break;
            case 3: bonus=rank==6?20:0; break;
            case 5: bonus=phase ? center*4 : -center*3; break;
        }
        table[phase][p][s]=(pieceValue[p%6]+bonus)*(p>=6 ? -1 : 1);
    }
    return table;
}();
#endif

#ifndef JEPA_WIDE
struct alignas(32) Acc {
    Half side[2];
#ifndef JEPA_FIRST
    int positional[2];
#endif
    static const Half& row(int view, int p, int sq) {
        return net->features[((p + view*6)%12)*64 + (sq ^ (view*56))];
    }
    void reset(const Board& board) {
        side[0]=side[1]=net->bias;
#ifndef JEPA_FIRST
        positional[0]=positional[1]=0;
#endif
        auto occ=board.occ();
        while(occ) {
            int sq=occ.pop(),p=board.at(Square(sq));
            for(int view=0;view<2;++view) {
#ifndef JEPA_FIRST
                positional[view]+=pieceSquare[view][p][sq];
#endif
                auto& w=row(view,p,sq);
                for(int j=0;j<N;++j) side[view][j]+=w[j];
            }
        }
    }
    // board is the position before the move. Castling targets the rook in this library.
    void update(const Acc& parent,const Board& board,Move m) {
        int a=m.from().index(),b=m.to().index(),p=board.at(m.from()),q=p;
        int capture=board.at(m.to()),captureSq=b;
        bool castle=m.typeOf()==Move::CASTLING;
        if (m.typeOf()==Move::PROMOTION) q=p+int(m.promotionType());
        if (m.typeOf()==Move::ENPASSANT) {
            captureSq=b^8;
            capture=board.at(Square(captureSq));
        }
        for(int view=0;view<2;++view) {
#ifndef JEPA_FIRST
            const auto& ps=pieceSquare[view];
            int next=parent.positional[view]-ps[p][a]+ps[q][castle ? a+(a<b ? 2 : -2) : b];
            if(capture!=int(Piece::NONE)) next-=ps[capture][captureSq];
            if(castle) next+=ps[capture][a+(a<b ? 1 : -1)];
            positional[view]=next;
#endif
            const auto& src=parent.side[view];
            auto& dest=side[view];
            const auto& sub=row(view,p,a);
            const auto& add=row(view,q,castle ? a+(a<b ? 2 : -2) : b);
            if (capture==int(Piece::NONE)) {
                for(int j=0;j<N;++j) dest[j]=src[j]-sub[j]+add[j];
            } else {
                const auto& take=row(view,capture,captureSq);
                if(castle) {
                    const auto& rook=row(view,capture,a+(a<b ? 1 : -1));
                    for(int j=0;j<N;++j) dest[j]=src[j]-sub[j]+add[j]-take[j]+rook[j];
                } else {
                    for(int j=0;j<N;++j) dest[j]=src[j]-sub[j]+add[j]-take[j];
                }
            }
        }
    }
    // Fuse clipping and the value dot product. Preserve the original FMA order.
    int score(int stm) const {
#ifdef __wasm__
        float val=dot(embed(stm),net->head[0])+net->output[0];
#else
        __m256 sum=_mm256_setzero_ps();
        for(int v=0;v<2;++v) {
            const auto& a=side[stm^v];
            for(int j=v*(N%8);j+8<=N;j+=8) {
                __m256 x=_mm256_loadu_ps(&a[j]);
                x=_mm256_max_ps(x,_mm256_setzero_ps());
                x=_mm256_min_ps(x,_mm256_set1_ps(1.f));
                sum=_mm256_fmadd_ps(_mm256_loadu_ps(&net->head[0][v*N+j]),x,sum);
            }
            if constexpr(N%8==4) {
                // One AVX vector straddles the two perspectives. Load its
                    // halves separately, preserving contiguous readout order.
                if(!v) {
                    auto lo=_mm_loadu_ps(&a[N-4]);
                    auto hi=_mm_loadu_ps(&side[1-stm][0]);
                    auto x=_mm256_insertf128_ps(_mm256_castps128_ps256(lo),hi,1);
                    x=_mm256_max_ps(x,_mm256_setzero_ps());
                    x=_mm256_min_ps(x,_mm256_set1_ps(1.f));
                    sum=_mm256_fmadd_ps(_mm256_loadu_ps(&net->head[0][N-4]),x,sum);
                }
            }
        }
        __m128 t=_mm_add_ps(_mm256_castps256_ps128(sum),_mm256_extractf128_ps(sum,1));
        t=_mm_add_ps(t,_mm_movehl_ps(t,t));
        float val=_mm_cvtss_f32(_mm_add_ss(t,_mm_shuffle_ps(t,t,1)))+net->output[0];
#endif
        return int(round(clamp(val*100,-20000.f,20000.f)));
    }
    Vector embed(int stm) const {
        Vector result;
        for(int j=0;j<N;++j) {
            result[j]=clip(side[stm][j]);
            result[j+N]=clip(side[1-stm][j]);
        }
        return result;
    }
};
inline int forecastHorizon(const Board& board,const Movelist& legal) {
#ifndef JEPA_SINGLE
    if(!flex) return defaultHorizon;
#endif
    const int tactical=defaultHorizon-2;
    if(board.inCheck()) return tactical;
    int captures=0;
    for(auto m:legal) {
        if(m.typeOf()==Move::PROMOTION) return tactical;
        if(board.isCapture(m) && ++captures>=4) return tactical;
    }
#ifdef JEPA_SINGLE
    return captures<=1 ? 8 : defaultHorizon;
#else
    return captures==0 ? 8 : defaultHorizon;
#endif
}
inline Vector forecast(const Vector& x,int horizon) {
    const int index=!flex || horizon<defaultHorizon ? 0 : horizon==defaultHorizon ? 1 : 2;
    const auto& head=pred[index];
    Hidden h;
#ifdef JEPA_SINGLE
    // The fixed sign pattern encodes distance without any additional weights.
    // Three separate heads use the same selector and need no conditioning.
    const float t=flex ? 0.f : (horizon-6)*.5f;
    for(int i=0;i<64;++i)
        h[i]=max(0.f,dot(head.w[i],x)+head.b[i]+t*(i%2==0 ? .125f : -.125f));
#else
    for(int i=0;i<64;++i) h[i]=max(0.f,dot(head.w[i],x)+head.b[i]);
#endif
    Vector y;
    for(int i=0;i<2*N;++i) y[i]=clip(x[i]+dot(head.v[i],h)+head.c[i]);
    return y;
}
inline float readout(const Vector& x,int k) {return dot(net->head[k],x)+net->output[k];}
inline int value(const Vector& x) {return int(round(clamp(readout(x,0)*100,-20000.f,20000.f)));}
#ifdef JEPA_FIRST
// White's perspective throughout the report. Keep signed fractional
// contributions so readers can distinguish tiny changes near a tie.
inline void reportFirst(ostream& out,const Vector& x,int stm,const char* label) {
    const int sign=stm ? -1 : 1;
    out<<",\""<<label<<"Cp\":"<<sign*value(x)<<",\""<<label<<"TermsCp\":[";
    for(int k=0;k<4;++k) {
        if(k) out<<',';
        const float contribution=sign*100.f*firstWeights[k]*(readout(x,2*k+1)-readout(x,2*k+2));
        out<<round(contribution*1000.f)/1000.f;
    }
    out<<']';
}
#endif
inline void reportBreakdown(ostream& out,const Vector& x,int stm) {
    const int sign=stm ? -1 : 1;
    const int total=sign*value(x);
    array<int,5> parts;
    array<float,5> errors;
    int diff=total;
    for(int k=0;k<5;++k) {
        const float raw=sign*100.f*(k==4 ? dot(additive->residual,x)+additive->bias :
            additive->weights[k]*(readout(x,1+2*k)-readout(x,2+2*k)));
        parts[k]=int(round(raw));
        errors[k]=raw-parts[k];
        diff-=parts[k];
    }
    // Give any remaining centipawns to the terms most affected by rounding.
    // Only extreme evaluations can hit the search score's ±200-pawn cap.
    if(abs(diff)>3) {
        parts[4]+=diff;
    } else while(diff) {
        const int d=diff>0 ? 1 : -1;
        int best=0;
        for(int k=1;k<5;++k)
            if(d*errors[k]>d*errors[best]) best=k;
        parts[best]+=d;
        errors[best]-=d;
        diff-=d;
    }
    out<<",\"staticCp\":"<<total<<",\"breakdown\":[";
    for(int k=0;k<5;++k) out<<(k ? "," : "")<<parts[k];
    out<<']';
}
inline string concepts(const Vector& x,int stm) {
    ostringstream os;
    os << '[';
    for(int k=0;k<4;++k) {
        auto val=[&](int s) {
#if defined(JEPA_FIRST) || defined(JEPA_BOOSTED)
            // No clipping: the score uses the model's actual readout.
            return round(readout(x,1+2*k+(stm^s))*(k ? 100.f : 40.f)*1000.f)/1000.f;
#else
            return round(clamp(readout(x,1+2*k+(stm^s))*(k ? 100.f : 40.f),0.f,100.f)*10)/10;
#endif
        };
        if(k) os << ',';
        os << '[' << val(0) << ',' << val(1) << ']';
    }
    os << ']';
    return os.str();
}

#endif
} // namespace jepa

