#pragma once
#include "nnue.hpp"

namespace jepa {
using BoostHidden = array<float,16>;
using BoostLabels = array<float,8>;
struct BoostProjection {
    Vector w[16];
    BoostHidden b, folded;
    float bias;
    BoostHidden hidden(const Vector& x) const {
        BoostHidden h;
        for(int i=0;i<16;++i) h[i]=max(0.f,dot(w[i],x)+b[i]);
        return h;
    }
};
struct BoostWeights {
    BoostProjection future;
    BoostHidden output[512];
    Vector bias;
    BoostProjection present;
    BoostLabels gap, presentGap;
};
static_assert(sizeof(BoostWeights)==100680);
inline unique_ptr<BoostWeights> boostWeights;
inline Vector boostSkip[2];

inline void loadBoosted(const Network& model,const string& path) {
    auto weights=load<BoostWeights>(path);
    if(!weights) throw invalid_argument("Missing or invalid JEPA Boosted sidecar: "+path);
    // The six-ply prediction is z + output(h). The exporter folds the
    // projected output and *all* intercepts into the hidden readout.
    // Only the skip connection's weighted 512 coefficients remain.
    for(int future=0;future<=1;++future) {
        const auto& gap=future ? weights->gap : weights->presentGap;
        auto& skip=boostSkip[future];
        skip.fill(0.f);
        for(int i=0;i<8;++i)
            for(int j=0;j<512;++j)
                skip[j]+=gap[i]*model.head[i+1][j];
    }
    boostWeights=std::move(weights);
}

// Reproduce training/prepare.py::encode in mover, other order. Count attacks
// including defended squares for space, excluding friendly pieces for mobility.
inline BoostLabels exactLabels(const Board& b) {
    const int stm=b.sideToMove();
    const auto occ=b.occ();
    Bitboard attacksBy[2], pawns[2], ring[2];
    Square king[2];
    BoostLabels result;
    for(int j=0;j<2;++j) {
        const Color side=j ? Color::BLACK : Color::WHITE;
        const auto us=b.us(side);
        king[j]=b.kingSq(side);
        ring[j]=attacks::king(king[j]);
        pawns[j]=b.pieces(PieceType::PAWN,side);
        auto all=ring[j] | (j
            ? attacks::pawnLeftAttacks<Color::BLACK>(pawns[j]) | attacks::pawnRightAttacks<Color::BLACK>(pawns[j])
            : attacks::pawnLeftAttacks<Color::WHITE>(pawns[j]) | attacks::pawnRightAttacks<Color::WHITE>(pawns[j]));
        int material=pawns[j].count(),mobility=0;
        auto gather=[&](PieceType type,int points,auto attacksFrom) {
            auto pieces=b.pieces(type,side);
            material+=pieces.count()*points;
            while(pieces) {
                auto a=attacksFrom(Square(pieces.pop()));
                all|=a;
                mobility+=(a & ~us).count();
            }
        };
        gather(PieceType::KNIGHT,3,[](Square s){return attacks::knight(s);});
        gather(PieceType::BISHOP,3,[&](Square s){return attacks::bishop(s,occ);});
        gather(PieceType::ROOK,5,[&](Square s){return attacks::rook(s,occ);});
        gather(PieceType::QUEEN,9,[&](Square s){return attacks::queen(s,occ);});
        const int k=stm^j;
        attacksBy[j]=all;
        result[k]=material/40.f;
        result[2+k]=(all & (j ? 0xFFFFFFFFULL : 0xFFFFFFFF00000000ULL)).count()/32.f;
        result[4+k]=min(48,mobility)/48.f;
    }
    for(int j=0;j<2;++j) {
        int danger=(attacksBy[1-j] & (ring[j] | (1ULL<<king[j].index()))).count();
        int shield=(ring[j] & pawns[j]).count();
        result[6+(stm^j)]=clamp(65+11*shield-16*danger,0,100)/100.f;
    }
    return result;
}

inline int boostCorrection(const Vector& x,const Board& board,bool future) {
    const auto& weights=*boostWeights;
    const auto& projection=future ? weights.future : weights.present;
    const auto h=projection.hidden(x);
    float delta=dot(h,projection.folded)+projection.bias;
    const auto& gap=future ? weights.gap : weights.presentGap;
    delta+=dot(boostSkip[future],x)-dot(gap,exactLabels(board));
    return int(round(clamp(delta*100,-100.f,100.f)));
}

// Compute all 512 future coordinates only once for the analysis display.
inline void reportBoosted(ostream& out,const Vector& x,const Board& board,bool future) {
    const int stm=board.sideToMove();
    const auto now=exactLabels(board);
    out<<",\"deterministic\":[";
    for(int i=0;i<8;i+=2) {
        float scale=i ? 100.f : 40.f;
        out<<(i ? ",[" : "[")<<round(now[i+stm]*scale*1000)/1000<<','
           <<round(now[i+1-stm]*scale*1000)/1000<<']';
    }
    out<<']';
    if(!future) return;
    const auto& weights=*boostWeights;
    const auto h=weights.future.hidden(x);
    Vector y;
    for(int i=0;i<512;++i) y[i]=x[i]+dot(weights.output[i],h)+weights.bias[i];
    out<<",\"forecast\":"<<concepts(y,stm)<<",\"horizon\":6,\"gapTermsCp\":[";
    for(int i=0;i<8;i+=2) {
        const float diff=weights.gap[i]*(readout(y,i+1)-now[i])
                        +weights.gap[i+1]*(readout(y,i+2)-now[i+1]);
        if(i) out<<',';
        out<<round(diff*(stm ? -100000.f : 100000.f))/1000;
    }
    out<<']';
}
} // namespace jepa
