#pragma once
#ifdef JEPA_WIDE
#include "wide.hpp"
#elif defined(JEPA_CONV)
#include "conv.hpp"
#elif defined(JEPA_BOOSTED)
#include "boosted.hpp"
#else
#include "nnue.hpp"
#endif
#include <atomic>
#include <chrono>
#include <vector>
#ifdef JEPA_NAMED
#include "named.hpp"
#endif
#ifdef JEPA_SELECTIVE
#include "selective.hpp"
#endif
#ifdef JEPA_POLICY
#include "policy.hpp"
#endif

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
enum Mode {PLAIN, HEURISTIC, SEARCHLESS, ORDERING, ADAPTIVE, SURPRISE, FULL, LATENT, TUNED, GUIDED, FORESIGHT,
           LEAF, JEPAONLY, BOTH, ROOTLEAF,
#ifdef JEPA_HORIZON
           POLICY, SIX_PLY, SEVEN_PLY
#elif defined(JEPA_DRIFT)
           FIXED_SIX, DRIFT
#elif defined(JEPA_SINGLE)
           FIXED_SIX
#elif defined(JEPA_NAMED)
           NAMED_EXACT
#elif defined(JEPA_SELECTIVE)
           ALLOCATE, CURRENT_ORDER
#ifdef JEPA_POLICY
           ,POLICY, DIRECT_POLICY
#endif
#else
           BOOSTED, PRESENT
#endif
           };
inline const vector<string> modes={"plain","heuristic","searchless","ordering","adaptive","surprise","full","latent","tuned","guided","foresight",
                                   "leaf","jepaonly","both","rootleaf"
#ifdef JEPA_HORIZON
                                   ,"policy","six","seven"
#elif defined(JEPA_DRIFT)
                                   ,"fixedsix","drift"
#elif defined(JEPA_PRESEARCH)
                                   ,"order6"
#elif defined(JEPA_SINGLE)
                                   ,"fixedsix"
#elif defined(JEPA_NAMED)
                                   ,"exact"
#elif defined(JEPA_BOOSTED)
                                   ,"boosted","present"
#elif defined(JEPA_SELECTIVE)
                                   ,"allocate","currentorder"
#ifdef JEPA_DELTA
                                   ,"policy"
#elif defined(JEPA_POLICY)
                                   ,"policy","directpolicy"
#endif
#endif
                                   };
struct Limits {
    uint64_t nodes=UINT64_MAX;
    int depth=64, ms=0;
};

struct Engine {
    Board board;
#ifdef JEPA_CONV
    static constexpr Mode mode=TUNED;
#elif defined(JEPA_HORIZON) || defined(JEPA_NAMED) || defined(JEPA_SINGLE)
    Mode mode=TUNED;
#else
    Mode mode=PLAIN;
#endif
    atomic<bool> stop{false};
    vector<Entry> table;
    Limits limit;
    Clock::time_point start;
    uint64_t nodes,probes,hits;
#ifdef JEPA_POLICY
    uint64_t policyCalls=0, policyMoves=0;
    bool rootPolicyReady=false;
    PolicyLogits policyLogits[MAXPLY];
#ifdef JEPA_HORIZON
    bool hasPolicy() const {return mode==POLICY || mode==SIX_PLY || mode==SEVEN_PLY;}
    int policyPlies() const {return mode==SIX_PLY ? 6 : mode==SEVEN_PLY ? 7 : 0;}
#elif defined(JEPA_DELTA)
    PolicyDeltas rootPolicyDelta;
    bool hasPolicy() const {return mode==POLICY;}
#else
    bool hasPolicy() const {return mode==POLICY || mode==DIRECT_POLICY;}
#endif
#else
    bool hasPolicy() const {return false;}
#endif
#ifdef JEPA_BOOSTED
    uint64_t corrections=0;
#endif
    int selective,history[2][64][64];
    Move killer[MAXPLY][2];
#ifndef JEPA_CONV
    Acc acc[MAXPLY+1];
#endif
    Move pv[MAXPLY+1][MAXPLY+1];
    int ends[MAXPLY+1];
#ifndef JEPA_CONV
    int expected[65536],delta[65536],predictionError[65536];
    int predictions,horizon=4;
    uint64_t leafForecasts=0, internalForecasts=0;
    int rootBias[65536];
#endif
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
#ifdef JEPA_CONV
    bool tuned() const {return true;}
#ifdef JEPA_WIDE
    bool blended=false;
    int evaluate(int) const {
        const int cp=net->evaluate(board);
        return blended ? (cp+wideRules(board))/2 : cp;
    }
#else
    int evaluate(int) const {return net->evaluate(board);}
#endif
    int searchEval(int ply,bool) const {return evaluate(ply);}
#else
    bool forecastOnly() const {return mode==JEPAONLY || mode==BOTH;}
    bool atFrontier() const {return mode==LEAF || mode==ROOTLEAF || forecastOnly();}
#ifdef JEPA_PRESEARCH
    int bestQuiet;
    bool orderForecast() const {return mode==ORDERING || mode==FIXED_SIX;}
    bool rootAdjustment() const {return mode==FORESIGHT;}
#elif defined(JEPA_DRIFT)
    double driftMse=0;
    Vector driftSix;
    int driftHorizon(const Vector& x) {
        driftSix=forecast(x,6);
        double sum=0;
        for(size_t j=0;j<x.size();++j) {
            const double delta=double(driftSix[j])-double(x[j]);
            sum+=delta*delta;
        }
        driftMse=sum/x.size();
        // Thresholds were fixed from a separate calibration set before play.
        return driftMse<=0.0009580397494134589 ? 8 : driftMse>=0.002437420366288793 ? 4 : 6;
    }
    bool rootAdjustment() const {return mode==DRIFT || mode==FORESIGHT || mode==FIXED_SIX;}
#elif defined(JEPA_SINGLE)
    bool rootAdjustment() const {return mode==FORESIGHT || mode==FIXED_SIX;}
#else
    bool rootAdjustment() const {return mode==FORESIGHT || mode==ROOTLEAF || mode==BOTH;}
#endif
#if defined(JEPA_BOOSTED) || defined(JEPA_NAMED) || defined(JEPA_SINGLE)
    bool tuned() const {return true;}
#else
    bool tuned() const {return mode==TUNED || mode==GUIDED || mode==FORESIGHT || atFrontier() || allocation() || hasPolicy();}
#endif
#ifdef JEPA_SELECTIVE
    int topQuiet;
    bool allocation() const {return mode==ALLOCATE || mode==CURRENT_ORDER;}
#else
    bool allocation() const {return false;}
#endif
#ifdef JEPA_PRESEARCH
    bool predictive() const {return orderForecast() || rootAdjustment();}
#else
    bool predictive() const {return (mode>=ORDERING&&mode<=FULL)||mode==GUIDED||rootAdjustment()||allocation();}
#endif
    bool needsPredictor() const {return predictive() || atFrontier();}
    static int correction(int change) {return clamp(change/12,-16,16);}
    int evaluate(int ply, bool frontier=true) const {
        int stm=board.sideToMove();
#ifdef JEPA_FIRST
        // The validated row is the entire static score, including at cutoffs.
        return acc[ply].score(stm);
#elif defined(JEPA_NAMED)
        int neural;
        if(mode==NAMED_EXACT) {
            auto x=acc[ply].embed(stm);
            exactChannels(x,board);
            neural=value(x);
        } else neural=acc[ply].score(stm);
        return (neural+(stm?-1:1)*acc[ply].positional[board.occ().count()<14])/2;
#elif defined(JEPA_BOOSTED)
        const int rules=(stm ? -1 : 1)*acc[ply].positional[board.occ().count()<14];
        if(mode==TUNED) return (acc[ply].score(stm)+rules)/2;
        const auto x=acc[ply].embed(stm);
        return (value(x)+boostCorrection(x,board,mode==BOOSTED)+rules)/2;
#else
        // All trained horizons are even: the predicted value already uses
        // the perspective of the player to move at this search node.
        if (forecastOnly()) return value(forecast(acc[ply].embed(stm),horizon));
        int cp=acc[ply].score(stm);
        const int neural=cp;
        if (mode==HEURISTIC || tuned())
            cp=(cp+(stm?-1:1)*acc[ply].positional[board.occ().count()<14])/2;
        if (frontier && atFrontier())
            cp+=correction(value(forecast(acc[ply].embed(stm),horizon))-neural);
        return cp;
#endif
    }
    int searchEval(int ply,bool frontier) {
#ifdef JEPA_BOOSTED
        if(mode!=TUNED) ++corrections;
#endif
        if (frontier && atFrontier()) ++leafForecasts;
        if (!frontier && forecastOnly()) ++internalForecasts;
        return evaluate(ply,frontier);
    }
    void predict(const Movelist& root) {
#ifdef JEPA_PRESEARCH
        bestQuiet=-INF;
#endif
#ifdef JEPA_SELECTIVE
        topQuiet=-INF;
#endif
        for(auto m:root) {
            int idx=m.move();
#ifdef JEPA_PRESEARCH
            if(orderForecast() && (board.isCapture(m) || m.typeOf()==Move::PROMOTION)) continue;
#endif
            acc[1].update(acc[0],board,m);
            auto x=acc[1].embed(1-int(board.sideToMove()));
#ifdef JEPA_SELECTIVE
            if(allocation()) {
                // Compare moves from the mover's perspective. The control uses
                // the same allocation policy on the immediate child vector.
                const bool useForecast=mode==ALLOCATE;
                expected[idx]=-value(useForecast ? forecast(x,horizon) : x);
                if(!board.isCapture(m) && m.typeOf()!=Move::PROMOTION)
                    topQuiet=max(topQuiet,expected[idx]);
                predictions+=useForecast;
                continue;
            }
#endif
            auto y=forecast(x,horizon);
            expected[idx]=-value(y);
#ifdef JEPA_PRESEARCH
            if(orderForecast()) {
                // Horizons start after the candidate move. Even distances keep
                // the opponent to move, hence the minus sign for the mover.
                bestQuiet=max(bestQuiet,expected[idx]);
                ++predictions;
                continue;
            }
#endif
            delta[idx]=expected[idx]+value(x);
            // Apply a small correction only to this move at the root. An
            // identity forecast yields exactly zero, regardless of the value.
            if(rootAdjustment()) {
                board.makeMove(m);
                const bool terminal=board.isRepetition() || board.isInsufficientMaterial() ||
                    board.halfMoveClock()>=100 || !movegen::anylegalmoves(board);
                board.unmakeMove(m);
                rootBias[idx]=terminal ? 0 : correction(delta[idx]);
            }
            predictionError[idx]=0;
            ++predictions;
        }
    }
#endif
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
        if (ply==MAXPLY) return searchEval(ply,true);
        bool q=depth<=0;
        auto key=board.hash();
#ifndef JEPA_CONV
        // A single head is held fixed for this search. Later searches of
        // the same board can start from a root with a different horizon.
        if (atFrontier()) key^=0x9e3779b97f4a7c15ULL*uint64_t(horizon);
#endif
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
            best=searchEval(ply,true);
            if (best>=beta) return movegen::anylegalmoves(board) ? best : 0;
            alpha=max(alpha,best);
        }
        Movelist list;
#ifdef JEPA_SELECTIVE
        // Capture generation omits non-capturing promotions. If one is
        // possible, or an evasion is required, keep the complete move list.
        const bool capturesOnly=q && !check && !(board.pieces(PieceType::PAWN,board.sideToMove())
             & (board.sideToMove() ? 0xFF00ULL : 0xFF000000000000ULL));
        if(capturesOnly) {
            movegen::legalmoves<movegen::MoveGenType::CAPTURE>(list,board);
            if(list.empty()) return movegen::anylegalmoves(board) ? best : 0;
        } else
#endif
        movegen::legalmoves(list,board);
        if(list.empty()) return check ? -MATE+ply : 0;
        // Additional cutoffs only in the experimental search, outside the PV.
        if (tuned() && !q && !check && ply && beta==alpha+1 &&
            abs(beta)<MATE-MAXPLY && board.hasNonPawnMaterial(board.sideToMove()) &&
            board.halfMoveClock()<85) {
            int eval=searchEval(ply,false);
            if(depth<=3 && eval>=beta+115*depth) return eval;
            if(allowNull && depth>=3 && eval>=beta && board.occ().count()>8) {
#ifndef JEPA_CONV
                acc[ply+1]=acc[ply];
#endif
                board.makeNullMove();
                int s=-search(depth-3-depth/5,-beta,1-beta,ply+1,false);
                board.unmakeNullMove();
                if(stop) return 0;
                if(s>=beta) return beta;
            }
        }
        int stm=board.sideToMove();
        int count=0;
#ifdef JEPA_POLICY
#ifdef JEPA_HORIZON
        const bool orderPolicy=hasPolicy() && !check && !q && (!ply || (depth>=4 && beta>alpha+1));
#elif defined(JEPA_FOCUS)
        // Prefer an existing table move in narrow-window searches. Spend
        // prediction time on PV nodes and wide, uncharted branches instead.
        const bool orderPolicy=hasPolicy() && !check && !q &&
            (!ply || (depth>=3 && (beta>alpha+1 || (depth>=4 && !hash.move() && list.size()>=6))));
#else
        const bool orderPolicy=hasPolicy() && !check && !q && (!ply || depth>=3);
#endif
        if(orderPolicy && (ply || !rootPolicyReady)) {
            // The root input never changes within one iterative search.
#ifdef JEPA_HORIZON
            policies->apply(board,policyPlies(),policyLogits[ply]);
#elif defined(JEPA_DELTA)
            (*policies)[0].apply(acc[ply].embed(stm),policyLogits[ply],ply ? nullptr : &rootPolicyDelta);
#else
            (*policies)[mode==DIRECT_POLICY].apply(acc[ply].embed(stm),policyLogits[ply]);
#endif
            if(!ply) rootPolicyReady=true;
            ++policyCalls;
        }
#endif
        for(auto m:list) {
            bool promotion=m.typeOf()==Move::PROMOTION;
            bool capture=board.isCapture(m);
            if (q&&!check&&!promotion&&!capture) continue;
            int score=history[stm][m.from().index()][m.to().index()];
            if (capture) score=17000+pieceValue[board.getCapturing<PieceType>(m)]*8-pieceValue[board.at(m.from()).type()];
            else if (m==killer[ply][0]) score=14500;
            else if (m==killer[ply][1]) score=13500;
            if (promotion) score=25000+pieceValue[m.promotionType()];
#ifdef JEPA_POLICY
            if(orderPolicy && !capture && !promotion && score<13500 && m!=hash) {
                const auto& logits=policyLogits[ply];
                const int flip=stm*56;
                const float prior=logits[m.from().index()^flip]+logits[64+(policyTarget(m)^flip)];
                score=min(13499,score+int(clamp(3000.f+400.f*prior,0.f,9500.f)));
                ++policyMoves;
            }
#endif
#ifndef JEPA_CONV
#ifdef JEPA_PRESEARCH
            // Root-only ordering prior. Each cp behind the best quiet costs
            // 12 history points. Keep TT, captures, promotions and killers intact.
            if(!ply && orderForecast() && !capture && !promotion && m!=hash && score<13500)
                score=min(13499,score+3000-clamp((bestQuiet-expected[m.move()])*12,0,3000));
#else
            if (!ply && (mode==ORDERING||mode==FULL||mode==GUIDED)) score+=clamp(expected[m.move()]*8,-4000,4000);
#endif
#ifdef JEPA_SELECTIVE
            if(!ply && allocation() && !capture && !promotion && score<13500)
                score+=3000-clamp((topQuiet-expected[m.move()])*12,0,3000);
#endif
            if (!ply && (mode==SURPRISE||mode==FULL)) score+=min(4000,predictionError[m.move()]*8);
#endif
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
#ifdef JEPA_SELECTIVE
            int victim=q ? pieceValue[board.getCapturing<PieceType>(m)] : 0;
#endif
#ifndef JEPA_CONV
            acc[ply+1].update(acc[ply],board,m);
#endif
            board.makeMove(m);
            bool reducible=depth>=3 && i>=4 && !check && quiet && !board.inCheck();
            int r=reducible ? 1+(depth>=6 && i>=10) : 0;
#ifdef JEPA_SELECTIVE
            if(tuned() && q && !check && m.typeOf()==Move::NORMAL && board.occ().count()>7
               && abs(alpha)<MATE-MAXPLY && !board.inCheck()
               && (best+victim+175<alpha || losingCapture(board,m.to(),victim))) {
                board.unmakeMove(m);
                continue;
            }
            if(tuned() && ply && !check && quiet && m.typeOf()==Move::NORMAL && beta==alpha+1
               && best>-MATE+MAXPLY && m!=hash && m!=killer[ply][0] && m!=killer[ply][1]) {
                int h=history[stm][m.from().index()][m.to().index()];
                if(depth<=3 && i>=4+depth*depth && h<16 && board.occ().count()>8 && !board.inCheck()) {
                    board.unmakeMove(m);
                    continue;
                }
                if(reducible && h<32 && i>=7) r=min(depth-2,r+1);
                if(reducible && h>=128) r=max(0,r-1);
            }
#endif
            int s;
#ifdef JEPA_WATCH
            // Translate both bounds into the child's unmodified score scale.
            // Keep the same adjustment on every re-search, even after a retry.
            const int offset = !ply && watchSeed ? watchOffset(m.move()) : 0;
            const int originalAlpha = alpha, originalBeta = beta;
            if (offset) {
                if (abs(alpha)<MATE-MAXPLY) alpha-=offset;
                if (abs(beta)<MATE-MAXPLY) beta-=offset;
            }
#endif
#ifndef JEPA_CONV
            if(!ply&&reducible) {
#ifdef JEPA_SELECTIVE
                if(allocation()) {
                    const int deficit=topQuiet-expected[m.move()];
                    if(deficit<=25) r=max(0,r-1);
                    if(deficit>=130 && depth>=4) r=min(depth-2,r+1);
                }
#endif
                if(mode==ADAPTIVE||mode==FULL) {
                    if(delta[m.move()]<-15) ++r;
                    if(delta[m.move()]>15) --r;
                }
                if((mode==SURPRISE||mode==FULL)&&predictionError[m.move()]>35) r=0;
            }
            if(!ply && rootAdjustment() && rootBias[m.move()]!=0) {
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
            else
#endif
            if (i==0) s=-search(depth-1,-beta,-alpha,ply+1);
            else {
                s=-search(depth-1-r,-alpha-1,-alpha,ply+1);
                if(!stop&&s>alpha&&r) s=-search(depth-1,-alpha-1,-alpha,ply+1);
                if(!stop&&s>alpha&&s<beta) s=-search(depth-1,-beta,-alpha,ply+1);
            }
#ifdef JEPA_WATCH
            if (offset) {
                alpha=originalAlpha;
                beta=originalBeta;
                if (abs(s)<MATE-MAXPLY) s+=offset;
            }
#endif
            board.unmakeMove(m);
            if (stop) return 0;
#ifndef JEPA_CONV
#ifndef JEPA_PRESEARCH
            if (!ply && predictive()) {
                // A fail-low gives an upper bound, hence only excess predicted value is a known error.
                int diff=expected[m.move()]-s;
                predictionError[m.move()]=s<=alpha ? max(0,diff) : abs(diff);
            }
#endif
#endif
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
#ifdef JEPA_WATCH
            if (!ply && watchSeed) entry.depth=0;
#endif
#ifdef JEPA_SELECTIVE
            // Retain the hash move, but never cut off a later descendant
            // using a score that was adjusted only at the root.
            if(!ply && rootAdjustment()) entry.depth=0;
#endif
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
#ifndef JEPA_CONV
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
#endif
    void go(Limits limits) {
        start=Clock::now();
        limit=limits;
#ifdef JEPA_POLICY
        policyCalls=policyMoves=0;
        rootPolicyReady=false;
        if(hasPolicy() && !policies) {
            cout<<"info string ERROR Policy not loaded\nbestmove 0000"<<endl;
            return;
        }
#endif
#ifdef JEPA_BOOSTED
        corrections=0;
#endif
#ifdef JEPA_CONV
        nodes=probes=hits=selective=0;
#else
        nodes=probes=hits=predictions=selective=0;
        leafForecasts=internalForecasts=0;
#endif
        for(auto& a:history) for(auto& b:a) for(int& h:b) h/=2;
        Movelist root;
        movegen::legalmoves(root,board);
#ifdef JEPA_CONV
        if(!net || root.empty()) {
            if(!net) cout<<"info string ERROR Model not loaded\n";
            cout<<"bestmove 0000"<<endl;
            return;
        }
        Move best=root[0];
#else
        if(!net || (needsPredictor()&&!pred) || root.empty()) {
            if (!net) cout<<"info string ERROR Model not loaded\n";
            if (needsPredictor()&&!pred) cout<<"info string ERROR Predictor not loaded\n";
            cout<<"bestmove 0000"<<endl;
            return;
        }
        acc[0].reset(board);
#ifdef JEPA_DRIFT
        if(mode==DRIFT && flex) {
            cout<<"info string ERROR Drift requires the shared predictor\nbestmove 0000"<<endl;
            return;
        }
        auto x=acc[0].embed(board.sideToMove());
        horizon=mode==DRIFT ? driftHorizon(x) : mode==FIXED_SIX ? 6 : forecastHorizon(board,root);
        if(predictive()) predict(root);
#else
        horizon=forecastHorizon(board,root);
#ifdef JEPA_SINGLE
        if(mode==FIXED_SIX) horizon=6;
#endif
        if(predictive()) predict(root);
        auto x=acc[0].embed(board.sideToMove());
#endif
#ifdef JEPA_NAMED
        if(mode==NAMED_EXACT) exactChannels(x,board);
#endif
        Move best=root[0];
        if(mode==SEARCHLESS||mode==LATENT) {
            best=onePly(root,x);
            report(best,x);
            return;
        }
#endif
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
#ifdef JEPA_WATCH
            // Report the selected line's real score, also on timeout.
            scoreInfo(d,abs(s)<MATE-MAXPLY ? s-watchOffset(best.move()) : s,line);
#else
            scoreInfo(d,s,line);
#endif
            if (abs(s)>=MATE-MAXPLY || nodes>=limit.nodes ||
                (limit.ms && int64_t(ms())*100>=int64_t(limit.ms)*percent)) break;
        }
#ifdef JEPA_WATCH
        if (stop && reached && abs(score)<MATE-MAXPLY) score-=watchOffset(best.move());
#endif
        if(stop) scoreInfo(reached,score,reached?line:" "+uci::moveToUci(best));
#ifdef JEPA_CONV
#ifdef JEPA_WIDE
        net->report(board,blended);
        cout<<"bestmove "<<uci::moveToUci(best)<<endl;
#else
        cout<<"info string jepa {\"mode\":\"conv\",\"evalCp\":"<<evaluate(0)<<"}\n"
            <<"bestmove "<<uci::moveToUci(best)<<endl;
#endif
    }
#else
        report(best,x,reached>0 && abs(score)<MATE-MAXPLY);
    }
    void report(Move best,const Vector& x,bool biasApplied=false) const {
        ostringstream out;
        out<<"info string jepa {\"mode\":\""<<modes[mode]<<"\",\"current\":"<<concepts(x,board.sideToMove());
#ifdef JEPA_POLICY
        out<<",\"policyCalls\":"<<policyCalls<<",\"policyMoves\":"<<policyMoves;
#ifdef JEPA_HORIZON
        if(hasPolicy()) out<<",\"policyHorizon\":"<<(policyPlies() ? double(policyPlies()) : 6.5);
#endif
        if(rootPolicyReady) {
            const int flip=int(board.sideToMove())*56;
            out<<",\"policyFrom\":"<<policyLogits[0][best.from().index()^flip]
               <<",\"policyTo\":"<<policyLogits[0][64+(policyTarget(best)^flip)];
#ifdef JEPA_DELTA
            out<<",\"policyDelta\":[";
            for(int i=0;i<8;++i) out<<(i ? "," : "")<<rootPolicyDelta[i];
            out<<']';
#endif
        }
#endif
        if(structuralConcepts) out<<",\"conceptSet\":\"structural\"";
        if(mode==PLAIN && additive) reportBreakdown(out,x,board.sideToMove());
#ifndef JEPA_ARENA
        if(tuned() && !atFrontier()) {
            const int stm=board.sideToMove(), sign=stm ? -1 : 1;
#ifdef JEPA_NAMED
            out<<",\"blendCp\":["<<sign*(mode==NAMED_EXACT ? value(x) : acc[0].score(stm))<<','
#else
            out<<",\"blendCp\":["<<sign*acc[0].score(stm)<<','
#endif
               <<acc[0].positional[board.occ().count()<14]<<','<<sign*evaluate(0)<<']';
        }
#endif
        if(atFrontier()) {
            out<<",\"leafForecasts\":"<<leafForecasts<<",\"internalForecasts\":"<<internalForecasts
               <<",\"rootForecasts\":"<<predictions<<",\"evalCp\":"<<evaluate(0);
        }
        if(rootAdjustment()) {
            int sign=board.sideToMove() ? -1 : 1;
            out<<",\"forecastDeltaCp\":"<<sign*delta[best.move()]
               <<",\"forecastBiasCp\":"<<(biasApplied ? sign*rootBias[best.move()] : 0);
        }
#ifdef JEPA_SELECTIVE
        if(allocation()) out<<",\"priorityCp\":"<<expected[best.move()]
                            <<",\"prioritySource\":\""<<(mode==ALLOCATE ? "forecast" : "current")<<"\"";
#endif
#ifdef JEPA_BOOSTED
        const int stm=board.sideToMove(), sign=stm ? -1 : 1;
        const int base=sign*acc[0].score(stm);
        const int delta=mode==TUNED ? 0 : sign*boostCorrection(x,board,mode==BOOSTED);
        const int rules=acc[0].positional[board.occ().count()<14];
        out<<",\"baseCp\":"<<base<<",\"correctionCp\":"<<delta
           <<",\"rulesCp\":"<<rules<<",\"staticCp\":"<<(base+delta+rules)/2
           <<",\"corrections\":"<<corrections;
        reportBoosted(out,x,board,mode==BOOSTED);
#elif defined(JEPA_FIRST)
        // The displayed board and the board used to score the chosen move
        // have different origins. These extra reports run after the search.
        const int stm=board.sideToMove();
        const auto future=forecast(x,horizon);
        out<<",\"forecast\":"<<concepts(future,stm)<<",\"horizon\":"<<horizon;
        reportFirst(out,x,stm,"current");
        reportFirst(out,future,stm,"forecast");
        Acc child;
        child.update(acc[0],board,best);
        const auto after=child.embed(1-stm),later=forecast(after,horizon);
        out<<",\"chosen\":{\"move\":\""<<uci::moveToUci(best)<<"\",\"originPly\":1"
           <<",\"current\":"<<concepts(after,1-stm)
           <<",\"forecast\":"<<concepts(later,1-stm)<<",\"horizon\":"<<horizon;
        reportFirst(out,after,1-stm,"current");
        reportFirst(out,later,1-stm,"forecast");
        out<<'}';
#elif defined(JEPA_DRIFT)
        if(mode==DRIFT) {
            const auto precision=out.precision(12);
            out<<",\"driftMse\":"<<driftMse<<",\"calibrationForecasts\":1";
            out.precision(precision);
        }
        if(pred) {
            const auto reported=mode==DRIFT && horizon==6 ? driftSix : forecast(x,horizon);
            out<<",\"forecast\":"<<concepts(reported,board.sideToMove())<<",\"horizon\":"<<horizon;
        }
#else
        if(pred) out<<",\"forecast\":"<<concepts(forecast(x,horizon),board.sideToMove())<<",\"horizon\":"<<horizon;
#endif
        out<<",\"tt\":"<<(probes ? 100.0*hits/probes : 0.0)<<",\"predictions\":"<<(predictions+leafForecasts+internalForecasts)<<"}\n";
        out<<"bestmove "<<uci::moveToUci(best)<<"\n";
        cout<<out.str()<<flush;
    }
#endif

};
} // namespace jepa
