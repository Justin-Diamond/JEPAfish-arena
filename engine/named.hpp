#pragma once
#include "nnue.hpp"

namespace jepa {
// Same side-specific labels as training/prepare.py. Replace only after
// activation clipping so material can legitimately exceed 40 on promotion.
inline void exactChannels(Vector& x,const Board& board) {
    constexpr int unit[]={1,3,3,5,9,0};
    const int stm=board.sideToMove();
    const auto occupied=board.occ();
    Bitboard attacked[2];
    for(int s=0;s<2;++s) {
        const Color color(s);
        auto own=board.us(color), remaining=own;
        int material=0,mobility=0;
        while(remaining) {
            const Square sq(remaining.pop());
            const int pt=board.at(sq).type();
            material+=unit[pt];
            Bitboard mask;
            switch(pt) {
                case 0: mask=attacks::pawn(color,sq); break;
                case 1: mask=attacks::knight(sq); break;
                case 2: mask=attacks::bishop(sq,occupied); break;
                case 3: mask=attacks::rook(sq,occupied); break;
                case 4: mask=attacks::queen(sq,occupied); break;
                default: mask=attacks::king(sq); break;
            }
            attacked[s]|=mask;
            if(pt!=0 && pt!=5) mobility+=(mask & ~own).count();
        }
        const int i=252+(s^stm)*N;
        x[i]=material/40.f;
        x[i+1]=(attacked[s] & (s ? 0xffffffffULL : 0xffffffff00000000ULL)).count()/32.f;
        x[i+2]=min(mobility,48)/48.f;
    }
    for(int s=0;s<2;++s) {
        const Color color(s);
        const auto k=board.kingSq(color);
        const auto ring=attacks::king(k);
        const int danger=(attacked[1-s] & (ring | (1ULL<<k.index()))).count();
        const int shield=(board.pieces(PieceType::PAWN,color) & ring).count();
        x[255+(s^stm)*N]=clamp(65+11*shield-16*danger,0,100)/100.f;
    }
}
}
