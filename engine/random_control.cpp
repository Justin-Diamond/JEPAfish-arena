// Reproducible random legal policy for the transition-only JEPA control.
#include "vendor/chess.hpp"
#include <random>
#include <sstream>
#include <iostream>
using namespace std;
using namespace chess;
int main() {
    Board b;
    for(string line;getline(cin,line);) {
        istringstream in(line);
        string cmd,token;
        in>>cmd;
        if(cmd=="quit") break;
        if(cmd=="uci") cout<<"id name Random legal control\nuciok"<<endl;
        if(cmd=="isready") cout<<"readyok"<<endl;
        if(cmd=="position") {
            in>>token;
            if(token=="fen") {
                string fen;
                while(in>>token && token!="moves") fen+=token+" ";
                if(!b.setFen(fen)) return 1;
            } else {b=Board();in>>token;}
            while(in>>token) {
                auto m=uci::uciToMove(b,token);
                if(!b.isLegal(m)) return 2;
                b.makeMove(m);
            }
        }
        if(cmd=="go") {
            Movelist list;
            movegen::legalmoves(list,b);
            // The opening, move history and fixed seed fully determine a draw.
            mt19937_64 rng(b.hash()^(uint64_t(b.fullMoveNumber())*1234567ULL)^724ULL);
            if(list.empty()) cout<<"bestmove 0000"<<endl;
            else {
                auto move=uci::moveToUci(list[uniform_int_distribution<int>(0,list.size()-1)(rng)]);
                cout<<"info depth 1 nodes "<<list.size()<<" time 0 pv "<<move<<"\nbestmove "<<move<<endl;
            }
        }
    }
}
