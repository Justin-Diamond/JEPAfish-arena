#pragma once
#include "nnue.hpp"
#include <vector>

namespace jepa {
// Approximate the predicted embedding with a reachable board. No search state,
// value head, observed continuation or opponent policy participates in ranking.
inline string project(Board root,const string& candidate) {
    if(!net || !pred || root.isGameOver().second!=GameResult::NONE) return "null";
    constexpr int width=32;
    Movelist legal;
    movegen::legalmoves(legal,root);
    const int horizon=forecastHorizon(root,legal);
    Acc parent, child;
    parent.reset(root);
    if(!candidate.empty()) {
        auto it=find_if(legal.begin(),legal.end(),[&](Move m){return uci::moveToUci(m)==candidate;});
        if(it==legal.end()) return "null";
        // Match Engine::predict, including the incremental floating-point sum.
        child.update(parent,root,*it);
        root.makeMove(*it);
        if(root.isGameOver().second!=GameResult::NONE) return "null";
    }
    const int view=root.sideToMove();
    const auto source=(candidate.empty()?parent:child).embed(view), target=forecast(source,horizon);
    auto mse=[&](Vector x) {
        for(size_t i=0;i<x.size();++i) x[i]-=target[i];
        return dot(x,x)/x.size();
    };
    struct Line { Board board; array<Move,8> moves{}; };
    struct Candidate { float error; size_t parent; Move move; };
    vector<Line> beam{{root}}, next;
    vector<Candidate> choices;
    size_t candidates=0;
    for(int ply=0;ply<horizon;++ply) {
        choices.clear();
        for(size_t i=0;i<beam.size();++i) {
            const auto& board=beam[i].board;
            parent.reset(board);
            Movelist legal;
            movegen::legalmoves(legal,board);
            for(auto m:legal) {
                child.update(parent,board,m);
                // Keep the source perspective even when the other side moves.
                choices.push_back({mse(child.embed(view)),i,m});
            }
        }
        candidates+=choices.size();
        stable_sort(choices.begin(),choices.end(),[](const Candidate& a,const Candidate& b){
            return a.error<b.error;
        });
        next.clear();
        for(const auto& c:choices) {
            auto line=beam[c.parent];
            line.moves[ply]=c.move;
            line.board.makeMove(c.move);
            if(ply+1<horizon && line.board.isGameOver().second!=GameResult::NONE) continue;
            next.push_back(std::move(line));
            if(ply+1==horizon || next.size()==width) break;
        }
        if(next.empty()) return "null";
        beam.swap(next);
    }
    const auto& best=beam.front();
    child.reset(best.board);
    ostringstream out;
    out.precision(9);
    out<<"{\"moves\":[";
    for(int i=0;i<horizon;++i) out<<(i ? "," : "")<<'"'<<uci::moveToUci(best.moves[i])<<'"';
    out<<"],\"horizon\":"<<horizon<<",\"mse\":"<<mse(child.embed(view))
       <<",\"copyMse\":"<<mse(source)<<",\"candidates\":"<<candidates
       <<",\"forecast\":"<<concepts(target,view);
    if(!candidate.empty()) {
        const int expected=-value(target);
        out<<",\"candidate\":\""<<candidate<<"\",\"expectedCp\":"<<expected
           <<",\"deltaCp\":"<<(expected+value(source));
    }
    out<<"}";
    return out.str();
}
} // namespace jepa
