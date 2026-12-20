#include "search.hpp"
#if !defined(JEPA_ARENA) && !defined(JEPA_CONV)
#include "project.hpp"
#endif
#include <thread>
using namespace jepa;
static Engine engine;

uint64_t perft(Board& b,int depth) {
    if(!depth) return 1;
    Movelist list;
    movegen::legalmoves(list,b);
    if(depth==1) return list.size();
    uint64_t n=0;
    for(auto m:list) {
        b.makeMove(m);
        n+=perft(b,depth-1);
        b.unmakeMove(m);
    }
    return n;
}
void position(istringstream& in) {
    string token,fen;
    in>>token;
    Board b;
    if(token=="fen") {
        while(in>>token && token!="moves") fen+=token+" ";
        if(!b.setFen(fen)) throw invalid_argument("bad FEN");
    } else in>>token;
    while(in>>token) {
        auto m=uci::uciToMove(b,token);
        if(!m.move()||!b.isLegal(m)) throw invalid_argument("bad move");
        b.makeMove(m);
    }
    engine.board=b;
}
void option(istringstream& in) {
    string token,k,v;
    in>>token>>k>>token;
    getline(in>>ws,v);
    if(k=="Model" || k=="EvalFile") {
        engine.clear();
        loadNetwork(v);
    } else if(k=="Hash") engine.resize(clamp(stoi(v),1,512));
#ifdef JEPA_WIDE
    else if(k=="Mode") {
        if(v!="conv" && v!="blended") throw invalid_argument("expected conv or blended");
        engine.blended=v=="blended";
        engine.clear();
    }
#elif defined(JEPA_CONV)
    else if(k=="Mode" && v!="conv") throw invalid_argument("expected conv");
#else
    else if(k=="Mode"){
#ifdef JEPA_FIRST
        if(v!="tuned"&&v!="foresight") throw invalid_argument("expected tuned or foresight");
#elif defined(JEPA_PRESEARCH)
        if(v!="tuned"&&v!="ordering"&&v!="order6"&&v!="foresight") throw invalid_argument("expected tuned, ordering, order6 or foresight");
#elif defined(JEPA_DRIFT)
        if(v!="tuned"&&v!="foresight"&&v!="fixedsix"&&v!="drift") throw invalid_argument("expected tuned, foresight, fixedsix or drift");
#elif defined(JEPA_SINGLE)
        if(v!="tuned"&&v!="foresight"&&v!="fixedsix") throw invalid_argument("expected tuned, foresight or fixedsix");
#elif defined(JEPA_NAMED)
        if(v!="tuned"&&v!="exact") throw invalid_argument("expected tuned or exact");
#elif defined(JEPA_HORIZON)
        if(v!="tuned"&&v!="policy"&&v!="six"&&v!="seven") throw invalid_argument("expected tuned, policy, six or seven");
#elif defined(JEPA_BOOSTED)
        if(v!="tuned"&&v!="boosted"&&v!="present") throw invalid_argument("expected tuned, boosted or present");
#endif
        auto it=find(modes.begin(),modes.end(),v);
        if(it==modes.end()) throw invalid_argument("unknown mode "+v);
        engine.mode=Mode(it-modes.begin());
        engine.clear();
    }
#endif
}
Limits limits(istringstream& in) {
    int time=0,inc=0;
    int64_t n;
    bool black=int(engine.board.sideToMove());
    Limits l;
    for(string k;in>>k;) {
        if(k=="infinite" || !(in>>n)) break;
        if(k=="depth") l.depth=clamp<int>(n,1,64);
        if(k=="nodes") l.nodes=max<int64_t>(n,1);
        if(k=="movetime") l.ms=max<int>(1,n-2);
        if(k==(black?"btime":"wtime")) time=max<int>(1,n);
        if(k==(black?"binc":"winc")) inc=n;
    }
    if(!l.ms&&time) l.ms=max(1,min(time/3,time/30+inc/2));
    return l;
}
int main(int argc,char** argv) {
    engine.resize(16);
#ifdef JEPA_CONV
#ifdef JEPA_WIDE
    const auto dir=filesystem::absolute(argv[0]).parent_path();
    auto bundled=dir/"jepa.jpc";
    if(!filesystem::exists(bundled)) bundled=dir.parent_path()/"models"/"conv-wide"/"jepa.jpc";
#else
    const auto bundled=filesystem::absolute(argv[0]).parent_path()/"jepa-conv.jpc";
#endif
    if(filesystem::exists(bundled)) loadNetwork(bundled.string());
#endif
#ifdef JEPA_ARENA
    // The standalone distribution finds the network even if the GUI uses a
    // different working directory. The research build retains its old defaults.
#ifdef JEPA_FIRST
    constexpr auto modelFile="JEPA-first.nnue";
    constexpr Mode defaultMode=FORESIGHT;
#elif defined(JEPA_BOOSTED)
    constexpr auto modelFile="JEPA-Boosted.nnue";
    constexpr Mode defaultMode=BOOSTED;
#elif defined(JEPA_FISH_V1)
    constexpr auto modelFile="JEPAfish-v1.nnue";
    constexpr Mode defaultMode=FORESIGHT;
#elif defined(JEPA_FLEX6)
    constexpr auto modelFile="flex6.nnue";
    constexpr Mode defaultMode=FORESIGHT;
#else
    constexpr auto modelFile="arena.nnue";
    constexpr Mode defaultMode=TUNED;
#endif
    auto bundled=filesystem::absolute(argv[0]).parent_path()/modelFile;
#if defined(JEPA_FIRST) || defined(JEPA_BOOSTED)
    if(!filesystem::exists(bundled)) {
        const auto fallback=bundled.parent_path().parent_path()/"models"/modelFile;
        if(filesystem::exists(fallback)) bundled=fallback;
    }
#endif
    try {
#if defined(JEPA_FIRST) || defined(JEPA_BOOSTED)
        if(filesystem::exists(bundled))
#endif
        loadNetwork(bundled.string());
        engine.mode=defaultMode;
    } catch(const exception& e) {
        cerr<<e.what()<<endl;
        return 1;
    }
#endif
    thread worker;
    for(string line;getline(cin,line);) {
        try {
            istringstream in(line);
            string cmd;
            in>>cmd;
            if(cmd=="isready"){cout<<"readyok"<<endl;continue;}
            if(cmd=="stop"||cmd=="quit") engine.stop=true;
            if(worker.joinable())worker.join();
            if(cmd=="quit") break;
            if(cmd=="uci") {
#ifdef JEPA_CONV
#ifdef JEPA_WIDE
                cout<<"id name JEPAfish Wide CNN\nid author JEPAfish contributors\n"
#else
                cout<<"id name JEPAfish Conv\nid author JEPAfish contributors\n"
#endif
                      "option name Hash type spin default 16 min 1 max 512\n"
                      "option name Threads type spin default 1 min 1 max 1\n"
                      "option name EvalFile type string default "<<bundled.string()<<"\n"
                      "option name Mode type combo default conv var conv";
#ifdef JEPA_WIDE
                cout<<" var blended";
#endif
#else
#if defined(JEPA_FIRST)
                cout<<"id name JEPA-first NNUE\nid author JEPAfish contributors\n"
#elif defined(JEPA_LARGE)
                cout<<"id name JEPAfish Large NNUE\nid author JEPAfish contributors\n"
#elif defined(JEPA_HORIZON)
                cout<<"id name JEPAfish Horizon\nid author JEPAfish contributors\n"
#elif defined(JEPA_PRESEARCH) && defined(JEPA_WIDTH384)
                cout<<"id name JEPAfish Presearch 384\nid author JEPAfish contributors\n"
#elif defined(JEPA_PRESEARCH)
                cout<<"id name JEPAfish Presearch 520\nid author JEPAfish contributors\n"
#elif defined(JEPA_DRIFT)
                cout<<"id name JEPAfish Drift 712\nid author JEPAfish contributors\n"
#elif defined(JEPA_SINGLE)
                cout<<"id name JEPAfish Single 712\nid author JEPAfish contributors\n"
#elif defined(JEPA_NAMED)
                cout<<"id name JEPAfish Named 712\nid author JEPAfish contributors\n"
#elif defined(JEPA_WIDTH712)
                cout<<"id name JEPAfish 712 NNUE\nid author JEPAfish contributors\n"
#elif defined(JEPA_WIDTH384)
                cout<<"id name JEPAfish 384 NNUE\nid author JEPAfish contributors\n"
#elif defined(JEPA_WIDTH520)
                cout<<"id name JEPAfish 520 NNUE\nid author JEPAfish contributors\n"
#elif defined(JEPA_FOCUS200)
                cout<<"id name JEPAfish Focus 200\nid author JEPAfish contributors\n"
#elif defined(JEPA_DELTA)
                cout<<"id name JEPAfish Delta\nid author JEPAfish contributors\n"
#elif defined(JEPA_BOOSTED)
                cout<<"id name JEPA Boosted\nid author JEPAfish contributors\n"
#elif defined(JEPA_ARENA) && defined(JEPA_FISH_V1)
                cout<<"id name JEPAfish v1\nid author JEPAfish contributors\n"
#elif defined(JEPA_ARENA) && defined(JEPA_FLEX6)
                cout<<"id name HQ-JEPA Flex6\nid author JEPAfish contributors\n"
#else
                cout<<"id name JEPAfish Research\nid author JEPAfish contributors\n"
#endif
                      "option name Hash type spin default 16 min 1 max 512\n"
                      "option name Threads type spin default 1 min 1 max 1\n"
#ifdef JEPA_ARENA
                      "option name Model type string default "<<bundled.string()<<"\n"
                      "option name Mode type combo default "<<modes[defaultMode];
#elif defined(JEPA_HORIZON) || defined(JEPA_NAMED) || defined(JEPA_SINGLE)
                      "option name Model type string default <empty>\n"
                      "option name Mode type combo default tuned";
#else
                      "option name Model type string default <empty>\n"
                      "option name Mode type combo default plain";
#endif
#ifdef JEPA_FIRST
                cout<<" var tuned var foresight";
#elif defined(JEPA_PRESEARCH)
                cout<<" var tuned var ordering var order6 var foresight";
#elif defined(JEPA_DRIFT)
                cout<<" var tuned var foresight var fixedsix var drift";
#elif defined(JEPA_SINGLE)
                cout<<" var tuned var foresight var fixedsix";
#elif defined(JEPA_NAMED)
                cout<<" var tuned var exact";
#elif defined(JEPA_HORIZON)
                cout<<" var tuned var policy var six var seven";
#elif defined(JEPA_BOOSTED)
                cout<<" var tuned var boosted var present";
#else
                for(auto& k:modes) cout<<" var "<<k;
#endif
#endif
                cout<<"\nuciok"<<endl;
            } else if(cmd=="ucinewgame") engine.clear();
            else if(cmd=="position") position(in);
            else if(cmd=="setoption") option(in);
            else if(cmd=="go"){
                engine.stop=false;
                worker=thread(&Engine::go,&engine,limits(in));
            } else if(cmd=="perft"){
                int depth=0;in>>depth;
                cout<<"perft "<<perft(engine.board,clamp(depth,0,7))<<endl;
            } else if(cmd=="eval"&&net) {
#ifndef JEPA_CONV
                if(engine.atFrontier()) {
                    if(!pred) throw invalid_argument("Predictor not loaded");
                    Movelist legal;
                    movegen::legalmoves(legal,engine.board);
                    engine.horizon=forecastHorizon(engine.board,legal);
                }
                engine.acc[0].reset(engine.board);
#endif
                cout<<"eval "<<engine.evaluate(0)<<endl;
#if !defined(JEPA_ARENA) && !defined(JEPA_CONV)
            } else if(cmd=="project") {
                string candidate,extra;
                in>>candidate;
                cout<<"projection "<<(in>>extra ? "null" : project(engine.board,candidate))<<endl;
#endif
            }
        } catch (const exception& e) {cout<<"info string ERROR "<<e.what()<<endl;}
    }
    if(worker.joinable()) worker.join();
}
