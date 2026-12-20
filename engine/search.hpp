#pragma once
#include "nnue.hpp"
#include <atomic>
#include <chrono>
#include <vector>

namespace jepa {
using Clock=chrono::steady_clock;
constexpr int MAXPLY=92, MATE=30000, INF=31000;
struct Entry {
    uint64_t key;
    int16_t score;
    uint16_t move;
    uint8_t depth,bound;
};
enum Bound {EMPTY, EXACT, LOWER, UPPER};
enum Mode {PLAIN, HEURISTIC, SEARCHLESS, ORDERING, ADAPTIVE, SURPRISE, FULL, LATENT, TUNED, GUIDED, FORESIGHT};
inline const vector<string> modes={"plain","heuristic","searchless","ordering","adaptive","surprise","full","latent","tuned","guided","foresight"};
struct Limits {
    uint64_t nodes=UINT64_MAX;
    int depth=64, ms=0;
};

struct Engine {
    Board board;
    Mode mode=PLAIN;
    atomic<bool> stop{false};
    vector<Entry> table;
    Limits limit;
    Clock::time_point start;
    uint64_t nodes,probes,hits;
    int selective,history[2][64][64];
    Move killer[MAXPLY][2];
    Acc acc[MAXPLY+1];
    Move pv[MAXPLY+1][MAXPLY+1];
    int ends[MAXPLY+1];
    int expected[65536],delta[65536],predictionError[65536];
    int predictions,horizon=4;
    int rootBias[65536];
    void resize(int mb) {
        table.assign((mb*1024*1024ULL)/sizeof(Entry),{});
    }
    void clear(){
        fill(table.begin(),table.end(),Entry{});
        memset(history,0,sizeof(history));
        memset(killer,0,sizeof(killer));
    }
    int ms() const {
        return int(chrono::duration_cast<chrono::milliseconds>(Clock::now()-start).count());
    }
    int evaluate(int ply) const {
        int stm=board.sideToMove();
        int cp=acc[ply].score(stm);
        if (mode==HEURISTIC || tuned())
            cp=(cp+(stm?-1:1)*acc[ply].positional[board.occ().count()<14])/2;
        return cp;
    }
    bool tuned() const {return mode==TUNED || mode==GUIDED || mode==FORESIGHT;}
    bool predictive() const {return (mode>=ORDERING&&mode<=FULL)||mode==GUIDED||mode==FORESIGHT;}
    void predict(const Movelist& root) {
        for(auto m:root) {
            int idx=m.move();
            acc[1].update(acc[0],board,m);
            auto x=acc[1].embed(1-int(board.sideToMove()));
            auto y=forecast(x,horizon);
            expected[idx]=-value(y);
            delta[idx]=expected[idx]+value(x);
            // Apply a small correction only to this move at the root. An
            // identity forecast yields exactly zero, regardless of the value.
            if(mode==FORESIGHT) {
                board.makeMove(m);
                const bool terminal=board.isRepetition() || board.isInsufficientMaterial() ||
                    board.halfMoveClock()>=100 || !movegen::anylegalmoves(board);
                board.unmakeMove(m);
                rootBias[idx]=terminal ? 0 : clamp(delta[idx]/12,-16,16);
            }
            predictionError[idx]=0;
            ++predictions;
        }
    }
    int search(int depth,int alpha,int beta,int ply,bool allowNull=true) {
        ends[ply]=ply;
        if (stop || nodes>=limit.nodes || (limit.ms && !(nodes&127) && ms()>=limit.ms)) {
            stop=true; return 0;
        }
        ++nodes;
        selective=max(selective,ply);
        if (ply && (board.isRepetition() || board.isInsufficientMaterial())) return 0;
        bool check=board.inCheck();
        if (ply && board.halfMoveClock()>=100) return check&&!movegen::anylegalmoves(board) ? -MATE+ply : 0;
        if (ply==MAXPLY) return evaluate(ply);
        bool q=depth<=0;
        auto key=board.hash();
        auto& entry=table[key%table.size()];
        Move hash(0);
        if (!q) {
            ++probes;
            if (entry.bound && entry.key==key) {
                ++hits; hash=Move(entry.move);
                if (ply && entry.depth>=depth && beta==alpha+1 && board.halfMoveClock()<90) {
                    int s=entry.score;
                    if(s>MATE-MAXPLY) s-=ply;
                    if(s<-MATE+MAXPLY) s+=ply;
                    if (entry.bound==EXACT || (entry.bound==LOWER ? s>=beta : s<=alpha)) return s;
                }
            }
        }

        int best=-INF,original=alpha;
        if(q&&!check) {
            best=evaluate(ply);
            if (best>=beta) return movegen::anylegalmoves(board) ? best : 0;
            alpha=max(alpha,best);
        }
        Movelist list;
        movegen::legalmoves(list,board);
        if(list.empty()) return check ? -MATE+ply : 0;
        // Additional cutoffs only in the experimental search, outside the PV.
        if (tuned() && !q && !check && ply && beta==alpha+1 &&
            abs(beta)<MATE-MAXPLY && board.hasNonPawnMaterial(board.sideToMove()) &&
            board.halfMoveClock()<85) {
            int eval=evaluate(ply);
            if(depth<=3 && eval>=beta+115*depth) return eval;
            if(allowNull && depth>=3 && eval>=beta && board.occ().count()>8) {
                acc[ply+1]=acc[ply];
                board.makeNullMove();
                int s=-search(depth-3-depth/5,-beta,1-beta,ply+1,false);
                board.unmakeNullMove();
                if(stop) return 0;
                if(s>=beta) return beta;
            }
        }
        int stm=board.sideToMove();
        int count=0;
        for(auto m:list) {
            bool promotion=m.typeOf()==Move::PROMOTION;
            bool capture=board.isCapture(m);
            if (q&&!check&&!promotion&&!capture) continue;
            int score=history[stm][m.from().index()][m.to().index()];
            if (capture) score=17000+pieceValue[board.getCapturing<PieceType>(m)]*8-pieceValue[board.at(m.from()).type()];
            else if (m==killer[ply][0]) score=14500;
            else if (m==killer[ply][1]) score=13500;
            if (promotion) score=25000+pieceValue[m.promotionType()];
            if (!ply && (mode==ORDERING||mode==FULL||mode==GUIDED)) score+=clamp(expected[m.move()]*8,-4000,4000);
            if (!ply && (mode==SURPRISE||mode==FULL)) score+=min(4000,predictionError[m.move()]*8);
            if (m==hash) score=32767;
            m.setScore(min(score,32766));
            list[count++]=m;
        }
        Move choice(0);
        for(int i=0;i<count;++i) {
            int pos=i;
            for(int j=i+1;j<count;++j) if(list[j].score()>list[pos].score()) pos=j;
            swap(list[i],list[pos]);
            Move m=list[i];
            bool quiet=!board.isCapture(m)&&m.typeOf()!=Move::PROMOTION;
            acc[ply+1].update(acc[ply],board,m);
            board.makeMove(m);
            bool reducible=depth>=3 && i>=4 && !check && quiet && !board.inCheck();
            int r=reducible ? 1+(depth>=6 && i>=10) : 0;
            if(!ply&&reducible) {
                if(mode==ADAPTIVE||mode==FULL) {
                    if(delta[m.move()]<-15) ++r;
                    if(delta[m.move()]>15) --r;
                }
                if((mode==SURPRISE||mode==FULL)&&predictionError[m.move()]>35) r=0;
            }
            int s;
            if(!ply && mode==FORESIGHT && rootBias[m.move()]!=0) {
                // Translate the root window into the ordinary child score
                // scale. Descendant values and the TT are never biased.
                const int bonus=rootBias[m.move()];
                const auto adjust=[](int x,int by){return abs(x)>=MATE-MAXPLY ? x : x+by;};
                const int lo=adjust(alpha,-bonus), hi=adjust(beta,-bonus);
                if(i==0) s=-search(depth-1,-hi,-lo,ply+1);
                else {
                    s=-search(depth-1-r,-lo-1,-lo,ply+1);
                    if(!stop&&s>lo&&r) s=-search(depth-1,-lo-1,-lo,ply+1);
                    if(!stop&&s>lo&&s<hi) s=-search(depth-1,-hi,-lo,ply+1);
                }
                s=adjust(s,bonus);
            }
            else if (i==0) s=-search(depth-1,-beta,-alpha,ply+1);
            else {
                s=-search(depth-1-r,-alpha-1,-alpha,ply+1);
                if(!stop&&s>alpha&&r) s=-search(depth-1,-alpha-1,-alpha,ply+1);
                if(!stop&&s>alpha&&s<beta) s=-search(depth-1,-beta,-alpha,ply+1);
            }
            board.unmakeMove(m);
            if (stop) return 0;
            if (!ply && predictive()) {
                // A fail-low gives an upper bound, hence only excess predicted value is a known error.
                int diff=expected[m.move()]-s;
                predictionError[m.move()]=s<=alpha ? max(0,diff) : abs(diff);
            }
            if(s>best){best=s;choice=m;}
            if(s>alpha) {
                alpha=s;
                pv[ply][ply]=m;
                ends[ply]=ends[ply+1];
                for(int j=ply+1;j<ends[ply];++j) pv[ply][j]=pv[ply+1][j];
                if(alpha>=beta) {
                    if (quiet && !q) {
                        if(m!=killer[ply][0]) {
                            killer[ply][1]=killer[ply][0];
                            killer[ply][0]=m;
                        }
                        int& h=history[stm][m.from().index()][m.to().index()];
                        h=min(12000,h+depth*depth);
                    }
                    break;
                }
            }
        }
        if (!q) {
            int s=best;
            if(s>MATE-MAXPLY) s+=ply;
            if(s<-MATE+MAXPLY) s-=ply;
            entry={key,int16_t(s),choice.move(),uint8_t(depth),uint8_t(best>=beta?LOWER:best<=original?UPPER:EXACT)};
        }
        return best;
    }
    void scoreInfo(int d,int score,const string& line) {
        int used=0;
        for(int j=0;j<1000;++j) used+=table[j].bound!=EMPTY;
        auto elapsed=ms();
        ostringstream out;
        out<<"info depth "<<d<<" seldepth "<<selective;
        if (abs(score)>=MATE-MAXPLY) out<<" score mate "<<(score>0?1:-1)*((MATE-abs(score)+1)/2);
        else if (mode!=LATENT && d>0) out<<" score cp "<<score;
        out<<" nodes "<<nodes<<" nps "<<nodes*1000/max(elapsed,1)<<" time "<<elapsed
           <<" hashfull "<<used<<" pv"<<line<<"\n";
        cout<<out.str()<<flush;
    }
    // A searchless player enumerates legal children exactly once. The latent
    // player never accesses the supervised readouts when choosing a move.
    Move onePly(const Movelist& root,const Vector& x) {
        bool latent=mode==LATENT;
        Vector target;
        if(latent) {
            target=pred?forecast(x,horizon):x;
            if(pred) ++predictions;
            else cout<<"info string WARNING latent fallback to copy target (no predictor)\n";
        }
        Move choice=root[0];
        float best=-INF;
        selective=1;
        for(auto m:root) {
            if(stop||nodes>=limit.nodes) break;
            ++nodes;
            acc[1].update(acc[0],board,m);
            int mover=board.sideToMove();
            board.makeMove(m);
            float score=0;
            if(!movegen::anylegalmoves(board)) {
                if(board.inCheck()) score=MATE-1;
            } else if(!board.isRepetition()&&!board.isInsufficientMaterial()&&board.halfMoveClock()<100) {
                if(latent) {
                    const auto child=acc[1].embed(mover);
                    score=dot(target,child)/sqrt(max(1e-20f,dot(target,target)*dot(child,child)));
                } else score=-evaluate(1);
            }
            board.unmakeMove(m);
            if(score>best){best=score;choice=m;}
        }
        scoreInfo(nodes?1:0,nodes?int(best):0," "+uci::moveToUci(choice));
        return choice;
    }
    void go(Limits limits) {
        start=Clock::now();
        limit=limits;
        nodes=probes=hits=predictions=selective=0;
        for(auto& a:history) for(auto& b:a) for(int& h:b) h/=2;
        Movelist root;
        movegen::legalmoves(root,board);
        if(!net || (predictive()&&!pred) || root.empty()) {
            if (!net) cout<<"info string ERROR Model not loaded\n";
            if (predictive()&&!pred) cout<<"info string ERROR Predictor not loaded\n";
            cout<<"bestmove 0000"<<endl;
            return;
        }
        acc[0].reset(board);
        horizon=forecastHorizon(board,root);
        if(predictive()) predict(root);
        auto x=acc[0].embed(board.sideToMove());
        Move best=root[0];
        if(mode==SEARCHLESS||mode==LATENT) {
            best=onePly(root,x);
            report(best,x);
            return;
        }
        int reached=0,score=0,stable=0;
        string line;
        for(int d=1;d<=limit.depth;++d) {
            int s=search(d,-INF,INF,0);
            if(stop) break;
            // A changing move or a swing of half a pawn deserves more of the
            // available time. Keep the hard clock and all fixed-depth tests intact.
            int percent=50;
            if(tuned() && limit.ms>=500) {
                bool changed=d==1 || best!=pv[0][0] || abs(score-s)>=50;
                stable=changed ? 0 : stable+1;
                percent=stable>=3 ? 45 : (stable==0 ? 80 : 65);
            }
            score=s;
            reached=d;
            best=pv[0][0];
            line.clear();
            for(int j=0;j<ends[0];++j) line+=" "+uci::moveToUci(pv[0][j]);
            scoreInfo(d,s,line);
            if (abs(s)>=MATE-MAXPLY || nodes>=limit.nodes ||
                (limit.ms && int64_t(ms())*100>=int64_t(limit.ms)*percent)) break;
        }
        if(stop) scoreInfo(reached,score,reached?line:" "+uci::moveToUci(best));
        report(best,x,reached>0 && abs(score)<MATE-MAXPLY);
    }
    void report(Move best,const Vector& x,bool biasApplied=false) const {
        ostringstream out;
        out<<"info string jepa {\"mode\":\""<<modes[mode]<<"\",\"current\":"<<concepts(x,board.sideToMove());
        if(structuralConcepts) out<<",\"conceptSet\":\"structural\"";
        if(mode==PLAIN && additive) reportBreakdown(out,x,board.sideToMove());
#ifndef JEPA_ARENA
        if(tuned()) {
            const int stm=board.sideToMove(), sign=stm ? -1 : 1;
            out<<",\"blendCp\":["<<sign*acc[0].score(stm)<<','
               <<acc[0].positional[board.occ().count()<14]<<','<<sign*evaluate(0)<<']';
        }
#endif
        if(mode==FORESIGHT) {
            int sign=board.sideToMove() ? -1 : 1;
            out<<",\"forecastDeltaCp\":"<<sign*delta[best.move()]
               <<",\"forecastBiasCp\":"<<(biasApplied ? sign*rootBias[best.move()] : 0);
        }
        if(pred) out<<",\"forecast\":"<<concepts(forecast(x,horizon),board.sideToMove())<<",\"horizon\":"<<horizon;
        out<<",\"tt\":"<<(probes ? 100.0*hits/probes : 0.0)<<",\"predictions\":"<<predictions<<"}\n";
        out<<"bestmove "<<uci::moveToUci(best)<<"\n";
        cout<<out.str()<<flush;
    }
};
} // namespace jepa
