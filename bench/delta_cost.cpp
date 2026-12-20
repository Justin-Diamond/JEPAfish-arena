// Isolated warm, single-position inference. Build with the flags in delta_cost.py.
#include "../engine/policy.hpp"
#include <chrono>
#include <iomanip>
#include <vector>

using namespace jepa;

// Make every output observable to the compiler. The barrier does not read a
// clock, invoke a system call or copy any of the 128 logits.
__attribute__((noinline)) static void evaluate(const Vector& z, PolicyLogits& result) {
    (*policies)[0].apply(z, result);
    asm volatile("" : : "m"(result) : "memory");
}

int main(int argc, char** argv) {
    if (argc != 4) return 2;
    loadNetwork(argv[1]);
    if (!policies) return 3;
    const int iterations = stoi(argv[2]), repeats = stoi(argv[3]);
    vector<Vector> examples;
    string fen;
    while (getline(cin, fen)) {
        if (fen.empty()) continue;
        Board board(fen);
        Acc a;
        a.reset(board);
        examples.push_back(a.embed(int(board.sideToMove())));
    }
    if (examples.empty()) return 4;
    PolicyLogits out;
    cout << setprecision(10);
    // Validation output precedes all the timed trials.
    for (const auto& z : examples) {
        evaluate(z, out);
        cout << "logits";
        for (float value : out) cout << ' ' << value;
        cout << '\n';
    }
    cout.flush();
    vector<long long> timings;
    timings.reserve(repeats);
    for (int trial = -3; trial < repeats; ++trial) {
        const auto start = chrono::steady_clock::now();
        for (int i = 0; i < iterations; ++i)
            for (const auto& z : examples) evaluate(z, out);
        auto elapsed = chrono::steady_clock::now() - start;
        if (trial >= 0) timings.push_back(chrono::duration_cast<chrono::nanoseconds>(elapsed).count());
    }
    for (auto ns : timings) cout << "ns " << ns << '\n';
}
