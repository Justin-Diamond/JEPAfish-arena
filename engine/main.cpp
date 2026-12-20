#include "search.hpp"
#ifndef JEPA_ARENA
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
    if(k=="Model") {
        engine.clear();
        loadNetwork(v);
    } else if(k=="Hash") engine.resize(clamp(stoi(v),1,512));
    else if(k=="Mode"){
        auto it=find(modes.begin(),modes.end(),v);
        if(it==modes.end()) throw invalid_argument("unknown mode "+v);
        engine.mode=Mode(it-modes.begin());
        engine.clear();
    }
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
#ifdef JEPA_ARENA
    // The standalone distribution finds the network even if the GUI uses a
    // different working directory. The research build retains its old defaults.
#ifdef JEPA_FISH_V1
    constexpr auto modelFile="JEPAfish-v1.nnue";
    constexpr Mode defaultMode=FORESIGHT;
#elif defined(JEPA_FLEX6)
    constexpr auto modelFile="flex6.nnue";
    constexpr Mode defaultMode=FORESIGHT;
#else
    constexpr auto modelFile="arena.nnue";
    constexpr Mode defaultMode=TUNED;
#endif
    const auto bundled=filesystem::absolute(argv[0]).parent_path()/modelFile;
    try {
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
#if defined(JEPA_ARENA) && defined(JEPA_FISH_V1)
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
#else
                      "option name Model type string default <empty>\n"
                      "option name Mode type combo default plain";
#endif
                for(auto& k:modes) cout<<" var "<<k;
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
                engine.acc[0].reset(engine.board);
                cout<<"eval "<<engine.evaluate(0)<<endl;
#ifndef JEPA_ARENA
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
