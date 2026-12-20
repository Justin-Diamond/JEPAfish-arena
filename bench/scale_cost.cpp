// Run through scale_cost.py. Each call consumes a prebuilt accumulator for
// exactly one position. Network loading, hash tables and search are excluded.
#include "../engine/nnue.hpp"
#include <chrono>
#include <vector>

using namespace jepa;
struct Input { Acc acc; int stm, positional; };
struct ModelInputs { unique_ptr<Network> weights; vector<Input> positions; };

__attribute__((noinline)) static int evaluate(const Input& x) {
    int score=(x.acc.score(x.stm)+x.positional)/2;
    asm volatile("" : "+r"(score) : : "memory");
    return score;
}

int main(int argc,char** argv) {
    vector<Board> boards;
    for (int i=0;i<80;++i) {
        string fen;
        if(!getline(cin,fen)) return 2;
        boards.emplace_back(fen);
    }
    vector<ModelInputs> data(argc-1);
    for(int i=1;i<argc;++i) {
        loadNetwork(argv[i]);
        auto& m=data[i-1];
        m.positions.resize(boards.size());
        for(size_t j=0;j<boards.size();++j) {
            const auto& b=boards[j];
            auto& p=m.positions[j];
            p.stm=b.sideToMove();
            p.acc.reset(b);
            p.positional=(p.stm ? -1 : 1)*p.acc.positional[b.occ().count()<14];
            cout<<evaluate(p)<<' ';
        }
        cout<<endl;
        m.weights=std::move(net);
    }
    int index,loops;
    while(cin>>index>>loops) {
        auto& m=data.at(index);
        net=std::move(m.weights);
        for(int i=0;i<32;++i) for(auto& p:m.positions) evaluate(p);
        long long check=0;
        auto start=chrono::steady_clock::now();
        for(int i=0;i<loops;++i) for(auto& p:m.positions) check+=evaluate(p);
        auto elapsed=chrono::steady_clock::now()-start;
        m.weights=std::move(net);
        cout<<chrono::duration_cast<chrono::nanoseconds>(elapsed).count()<<' '<<check<<endl;
    }
}
