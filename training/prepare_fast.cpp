// Binary shard encoder for prepare_fast.py. Each input line is one game
// consisting of SAN and annotation pairs separated by tabs.
#include "../engine/vendor/chess.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <string>
#include <vector>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

using namespace chess;
using Features = std::array<int16_t,32>;
using Labels = std::array<float,10>;

static Bitboard targets(PieceType type, Square sq, Color side, Bitboard occ) {
    switch(type) {
        case PieceType(PieceType::PAWN): return attacks::pawn(side,sq);
        case PieceType(PieceType::KNIGHT): return attacks::knight(sq);
        case PieceType(PieceType::BISHOP): return attacks::bishop(sq,occ);
        case PieceType(PieceType::ROOK): return attacks::rook(sq,occ);
        case PieceType(PieceType::QUEEN): return attacks::queen(sq,occ);
        default: return attacks::king(sq);
    }
}

static void encode(const Board& board, Features& x, Labels& y) {
    constexpr int value[]={1,3,3,5,9,0};
    Bitboard attacksBy[2]={};
    int index=0;
    // Python scans White first, then Black, from a1 to h8 within each color.
    for(auto side:{Color::WHITE,Color::BLACK}) {
        const int j=Color(side);
        const auto us=board.us(side);
        int mobility=0,material=0;
        auto remaining=us;
        while(remaining) {
            const Square sq(remaining.pop());
            const auto piece=board.at(sq);
            const auto type=piece.type();
            x[index++]=int(piece)*64+sq.index();
            const auto a=targets(type,sq,side,board.occ());
            attacksBy[j]|=a;
            if(type!=PieceType::PAWN && type!=PieceType::KING)
                mobility+=(a&~us).count();
            material+=value[int(type)];
        }
        y[1+j]=material/40.0;
        y[5+j]=std::min(1.0,mobility/48.0);
    }
    std::fill(x.begin()+index,x.end(),768);
    for(auto side:{Color::WHITE,Color::BLACK}) {
        const int j=Color(side);
        const Bitboard half(j ? 0xFFFFFFFFULL : 0xFFFFFFFF00000000ULL);
        y[3+j]=(attacksBy[j]&half).count()/32.0;
        const Square king=board.kingSq(side);
        const auto ring=attacks::king(king);
        const int danger=(attacksBy[1-j]&(ring|Bitboard(1ULL<<king.index()))).count();
        const int shield=(board.pieces(PieceType::PAWN,side)&ring).count();
        // Preserve Python double operations before storing each float32.
        y[7+j]=std::clamp(0.65+0.11*shield-0.16*danger,0.0,1.0);
    }
    y[9]=int(board.sideToMove());
}

template<class T> static void write(const std::vector<T>& v) {
    if(!v.empty()) std::cout.write(reinterpret_cast<const char*>(v.data()),v.size()*sizeof(T));
}

int main() {
#ifdef _WIN32
    _setmode(_fileno(stdout),_O_BINARY);
#endif
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    std::vector<Features> x;
    std::vector<Labels> y;
    std::vector<int32_t> valid;
    x.reserve(32768);
    y.reserve(32768);
    valid.reserve(32768);
    std::string line;
    while(std::getline(std::cin,line)) {
        Board board;
        Movelist moves;
        const int32_t first=x.size();
        size_t start=0;
        int ply=0;
        while(start<line.size()) {
            size_t sep=line.find('\t',start);
            if(sep==std::string::npos) return 2;
            std::string_view san(line.data()+start,sep-start);
            const char* raw=line.c_str()+sep+1;
            char* end=nullptr;
            const double value=std::strtod(raw,&end);
            if(end==raw || (*end && *end!='\t')) break;
            start=end-line.c_str()+1;
            try {
                const Move m=uci::parseSan(board,san,moves);
                if(m==Move::NO_MOVE) break;
                board.makeMove<true>(m);
            } catch(const std::exception&) {
                break;
            }
            if(++ply<6) continue;
            x.emplace_back();
            y.emplace_back();
            y.back()[0]=value;
            encode(board,x.back(),y.back());
        }
        for(int32_t i=first;i+4<int32_t(x.size());++i) valid.push_back(i);
    }
    const int32_t sizes[]={int32_t(x.size()),int32_t(valid.size())};
    std::cout.write(reinterpret_cast<const char*>(sizes),sizeof(sizes));
    write(x);
    write(y);
    write(valid);
    return std::cout ? 0 : 3;
}
