// Re-search each Arena position with the deployed evaluator, without modifying the game.
#define JEPA_MINNOW
#include "search.hpp"
using namespace jepa;
static Engine engine;
int main(int argc,char** argv){
    if(argc!=2 && argc!=3) return 1;
    const bool extend=argc==3;
    net=make_unique<Network>();
    if(!ifstream(argv[1],ios::binary).read(reinterpret_cast<char*>(net.get()),sizeof(Network))) return 2;
    engine.mode=PLAIN;
    engine.resize(16);
    string row,id,san;
    int side;
    while(getline(cin,row)){
        istringstream input(row);
        input>>id>>side;
        string mask;
        if(extend) input>>mask;
        int turn=0;
        engine.clear();
        Board board;
        cout<<id;
        while(input>>san){
            if(int(board.sideToMove())==side && (!extend || mask.at(turn++)=='1')){
                engine.board=board;
                engine.stop=false;
                Limits limits;
                limits.depth=6;
                limits.nodes=extend ? 60000 : 12000;
                ostringstream log;
                auto output=cout.rdbuf(log.rdbuf());
                engine.go(limits);
                cout.rdbuf(output);
                const string result=log.str();
                auto info=result.rfind("info depth ");
                auto pv=result.find(" pv ",info);
                auto end=result.find('\n',pv);
                if(info==string::npos || pv==string::npos) return 3;
                string line=result.substr(pv+4,end-pv-4);
                Board check=board;
                istringstream moves(line);
                string token;
                while(moves>>token){
                    auto move=uci::uciToMove(check,token);
                    if(!check.isLegal(move)) return 4;
                    check.makeMove(move);
                }
                cout<<'|'<<stoi(result.substr(info+11))<<' '<<stoi(result.substr(result.find(" nodes ",info)+7))<<' '<<line;
            }
            auto move=uci::parseSan(board,san);
            if(!board.isLegal(move)) return 5;
            board.makeMove(move);
        }
        cout<<endl;
    }
}
