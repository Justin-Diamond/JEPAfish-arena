// JEPA policy: pick the legal successor nearest the predicted next latent map.
#include "vendor/chess.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <immintrin.h>
#include <iostream>
#include <memory>
#include <sstream>
#include <vector>
using namespace std;
using namespace chess;
namespace fs=std::filesystem;

template<int Inputs> struct FileLayers {
    float first[32][Inputs][3][3], bias1[32], second[16][32], bias2[16];
};
struct FileWeights {
    FileLayers<12> encoder;
    FileLayers<16> predictor;
};
static_assert(sizeof(FileWeights)==9184*sizeof(float));
struct alignas(32) Map {float z[64][16];};
struct alignas(32) Hidden {float z[10][10][32];};

template<int Inputs> struct alignas(32) Layers {
    float kernel[Inputs][3][3][32], bias1[32], mix[32][16], bias2[16];

    void load(const FileLayers<Inputs>& w) {
        memcpy(bias1,w.bias1,sizeof(bias1));
        memcpy(bias2,w.bias2,sizeof(bias2));
        for(int i=0;i<32;++i) {
            // Scatter reverses the kernel offsets of PyTorch cross-correlation.
            for(int p=0;p<Inputs;++p) for(int y=0;y<3;++y) for(int x=0;x<3;++x)
                kernel[p][y][x][i]=w.first[i][p][2-y][2-x];
            for(int o=0;o<16;++o) mix[i][o]=w.second[o][i];
        }
    }

    void reset(Hidden& hidden) const {
        for(auto& row:hidden.z) for(auto& cell:row) memcpy(cell,bias1,sizeof(bias1));
    }

    // An unused one-square rim handles all edges. The encoder sees sparse
    // piece planes, the predictor sees the floating-point feature maps.
    void scatter(Hidden& hidden,int sq,int plane,float scale) const {
        const auto v=_mm256_set1_ps(scale);
        for(int y=0;y<3;++y) for(int x=0;x<3;++x) {
            auto dst=hidden.z[(sq>>3)+y][(sq&7)+x];
            for(int k=0;k<32;k+=8) {
                const auto w=_mm256_load_ps(kernel[plane][y][x]+k);
                _mm256_store_ps(dst+k,_mm256_fmadd_ps(v,w,_mm256_load_ps(dst+k)));
            }
        }
    }

    // Pointwise convolution over rectified features. Only the encoder
    // rectifies its output. The predictor adds a signed residual to z.
    void finish(const Hidden& h,Map& result,const Map* residual=nullptr) const {
        const auto zero=_mm256_setzero_ps();
        for(int s=0;s<64;s+=4) {
            __m256 a[4],b[4];
            for(int j=0;j<4;++j) {
                a[j]=_mm256_load_ps(bias2);
                b[j]=_mm256_load_ps(bias2+8);
            }
            for(int i=0;i<32;++i) {
                auto u=_mm256_load_ps(mix[i]),v=_mm256_load_ps(mix[i]+8);
                for(int j=0;j<4;++j) {
                    auto f=_mm256_max_ps(zero,_mm256_broadcast_ss(&h.z[1+(s>>3)][1+(s&7)+j][i]));
                    a[j]=_mm256_fmadd_ps(f,u,a[j]);
                    b[j]=_mm256_fmadd_ps(f,v,b[j]);
                }
            }
            for(int j=0;j<4;++j) {
                if(residual) {
                    a[j]=_mm256_add_ps(a[j],_mm256_load_ps(residual->z[s+j]));
                    b[j]=_mm256_add_ps(b[j],_mm256_load_ps(residual->z[s+j]+8));
                } else {
                    a[j]=_mm256_max_ps(a[j],zero);
                    b[j]=_mm256_max_ps(b[j],zero);
                }
                _mm256_store_ps(result.z[s+j],a[j]);
                _mm256_store_ps(result.z[s+j]+8,b[j]);
            }
        }
    }
};

struct Policy {
    Layers<12> encoder;
    Layers<16> predictor;

    explicit Policy(const fs::path& path) {
        ifstream in(path,ios::binary);
        char magic[8];
        FileWeights w;
        if(!in.read(magic,8) || memcmp(magic,"JPPURE01",8) ||
           !in.read(reinterpret_cast<char*>(&w),sizeof(w)) || in.peek()!=EOF)
            throw invalid_argument("Missing or invalid pure policy: "+path.string());
        encoder.load(w.encoder);
        predictor.load(w.predictor);
    }

    void encode(const Board& board,bool flip,Map& z) const {
        Hidden h;
        encoder.reset(h);
        auto occ=board.occ();
        while(occ) {
            int sq=occ.pop();
            int plane=(int(board.at(Square(sq)))+flip*6)%12;
            encoder.scatter(h,sq^(flip*56),plane,1.f);
        }
        encoder.finish(h,z);
    }

    void predict(const Map& z,Map& target) const {
        Hidden h;
        predictor.reset(h);
        for(int s=0;s<64;++s) for(int c=0;c<16;++c)
            if(z.z[s][c]!=0.f) predictor.scatter(h,s,c,z.z[s][c]);
        predictor.finish(h,target,&z);
    }

    vector<pair<string,double>> moves(Board& board) const {
        // Keep a single shared viewpoint, even after the side to move changes.
        const bool flip=board.sideToMove()==Color::BLACK;
        Map current,target,child;
        encode(board,flip,current);
        predict(current,target);
        Movelist legal;
        movegen::legalmoves(legal,board);
        vector<pair<string,double>> scores;
        scores.reserve(legal.size());
        for(auto m:legal) {
            board.makeMove(m);
            encode(board,flip,child);
            board.unmakeMove(m);
            double error=0;
            for(int s=0;s<64;++s) for(int i=0;i<16;++i) {
                double d=double(child.z[s][i])-target.z[s][i];
                error+=d*d;
            }
            if(!isfinite(error)) throw runtime_error("Non-finite policy distance");
            scores.emplace_back(uci::moveToUci(m),error/1024);
        }
        sort(scores.begin(),scores.end());
        return scores;
    }
};

static Board position(istringstream& in) {
    Board b;
    string token,fen;
    in>>token;
    if(token=="fen") {
        while(in>>token && token!="moves") fen+=token+" ";
        if(!b.setFen(fen)) throw invalid_argument("bad FEN");
    } else if(token=="startpos") {
        if(in>>token && token!="moves") throw invalid_argument("expected moves");
    } else throw invalid_argument("expected fen or startpos");
    while(in>>token) {
        auto m=uci::uciToMove(b,token);
        if(!m.move() || !b.isLegal(m)) throw invalid_argument("bad move "+token);
        b.makeMove(m);
    }
    return b;
}

int main(int argc,char** argv) {
    using Clock=chrono::steady_clock;
    const auto folder=fs::absolute(argv[0]).parent_path();
    auto bundled=folder/"jepa-pure.jpp";
    const auto fallback=folder.parent_path()/"models"/"conv-pilot"/"pure.jpp";
    if(!fs::exists(bundled) && fs::exists(fallback)) bundled=fallback;
    unique_ptr<Policy> model;
    Board board;
    for(string line;getline(cin,line);) {
        istringstream in(line);
        string cmd;
        in>>cmd;
        try {
            if(cmd=="quit") break;
            if(cmd=="uci") {
                cout<<"id name JEPAfish Pure\nid author JEPAfish contributors\n"
                      "option name EvalFile type string default "<<bundled.string()<<"\nuciok"<<endl;
            } else if(cmd=="isready") cout<<"readyok"<<endl;
            else if(cmd=="ucinewgame") board=Board();
            else if(cmd=="position") board=position(in);
            else if(cmd=="setoption") {
                string name,key,value,file;
                in>>name>>key>>value;
                getline(in>>ws,file);
                if(name=="name" && key=="EvalFile" && value=="value") {
                    model.reset();
                    bundled=file;
                    model=make_unique<Policy>(bundled);
                }
            } else if(cmd=="policy" || cmd=="go") {
                if(!model) model=make_unique<Policy>(bundled);
                const auto begin=Clock::now();
                auto scores=model->moves(board);
                if(cmd=="policy") {
                    cout<<"policy {"<<setprecision(17);
                    for(size_t i=0;i<scores.size();++i)
                        cout<<(i?",":"")<<"\""<<scores[i].first<<"\":"<<scores[i].second;
                    cout<<"}"<<endl;
                    continue;
                }
                if(scores.empty()) {cout<<"bestmove 0000"<<endl;continue;}
                auto best=min_element(scores.begin(),scores.end(),
                                      [](const auto& a,const auto& b){return a.second<b.second;});
                auto elapsed=chrono::duration_cast<chrono::milliseconds>(Clock::now()-begin).count();
                cout<<"info depth 1 nodes "<<scores.size()<<" time "<<elapsed<<" pv "<<best->first
                    <<"\nbestmove "<<best->first<<endl;
            }
        } catch(const exception& e) {
            cout<<"info string ERROR "<<e.what()<<endl;
            if(cmd=="go") cout<<"bestmove 0000"<<endl;
        }
    }
}
