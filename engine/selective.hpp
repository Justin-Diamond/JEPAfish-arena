#pragma once

namespace jepa {
// Estimate material after a capture by alternating least valuable recaptures.
// The position already includes the first capture. Recompute sliding attacks
// using the updated occupancy so x-rays can enter the exchange.
inline bool losingCapture(const Board& b,Square target,int victim) {
    int taken=pieceValue[b.at(target).type()];
    if(taken<=victim+90) return false;
    int gain[32]={victim},depth=0;
    auto occ=b.occ();
    auto side=b.sideToMove();
    const auto knights=attacks::knight(target)&b.pieces(PieceType::KNIGHT);
    const auto kings=attacks::king(target)&b.pieces(PieceType::KING);
    const auto diagonal=b.pieces(PieceType::BISHOP,PieceType::QUEEN);
    const auto straight=b.pieces(PieceType::ROOK,PieceType::QUEEN);
    while(depth<31) {
        auto choices=(knights | kings | (attacks::pawn(~side,target)&b.pieces(PieceType::PAWN))
                    | (attacks::bishop(target,occ)&diagonal) | (attacks::rook(target,occ)&straight))
                    & b.us(side) & occ;
        if(!choices) break;
        int p=0;
        while(p<5 && !(choices & b.pieces(PieceType::underlying(p)))) ++p;
        if(p==5) {
            // Do not prune on the assumption a king can safely recapture.
            if(side!=b.sideToMove()) return false;
            break;
        }
        auto sources=choices & b.pieces(PieceType::underlying(p));
        const auto sq=sources.pop();
        occ=occ & ~(1ULL<<sq);
        if(side==b.sideToMove()) {
            auto king=b.kingSq(side);
            if(((attacks::bishop(king,occ)&diagonal) | (attacks::rook(king,occ)&straight))
                & occ & b.us(~side) & ~(1ULL<<target.index())) return false;
        }
        gain[depth+1]=taken-gain[depth];
        ++depth;
        taken=pieceValue[p];
        side=~side;
    }
    while(depth) {
        gain[depth-1]=min(gain[depth-1],-gain[depth]);
        --depth;
    }
    return gain[0]<-90;
}
} // namespace jepa
