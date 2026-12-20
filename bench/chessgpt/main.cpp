// Single-threaded inference for LLM-course/ChessDux. See README.md for provenance.
// The board supplies legal moves and piece identities only. There is no chess search.
#include "vendor/chess.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
using namespace std;
using namespace chess;

constexpr int D = 96, Heads = 4, H = D / Heads, Inner = 288, Layers = 4, Ctx = 384, Vocab = 148;
using State = array<float, D>;
using Logits = array<float, Vocab>;

// Keep independent reduction lanes for the vectorized matrix-vector products.
template <int N>
float dot(const float* x, const float* y) {
    static_assert(N % 8 == 0);
    float part[8] = {};
    for (int i = 0; i < N; i += 8)
        for (int j = 0; j < 8; ++j) part[j] += x[i+j] * y[i+j];
    float result = 0;
    for (float p : part) result += p;
    return result;
}

template <int I, int O>
struct Linear {
    float bias[O], weight[O][I];

    array<float, O> operator()(const array<float, I>& x) const {
        array<float, O> y;
        for (int i = 0; i < O; ++i) y[i] = bias[i] + dot<I>(weight[i], x.data());
        return y;
    }
};

struct LayerNorm {
    State bias, weight;

    State operator()(const State& x) const {
        float mean = 0;
        for (float v : x) mean += v;
        mean /= D;
        State y;
        for (int i = 0; i < D; ++i) y[i] = x[i] - mean;
        float scale = 1.0f / sqrtf(dot<D>(y.data(), y.data()) / D + 1e-5f);
        for (int i = 0; i < D; ++i) y[i] = y[i] * scale * weight[i] + bias[i];
        return y;
    }
};

// Layout follows the pinned safetensors payload, including the bias-before-weight order.
struct Block {
    Linear<D, 3*D> qkv;
    Linear<D, D> projection;
    LayerNorm ln1, ln2;
    Linear<D, Inner> up;
    Linear<Inner, D> down;
};

struct Model {
    Block layers[Layers];
    LayerNorm final_norm;
    State positions[Ctx], tokens[Vocab];  // output embeddings are tied
};
static_assert(sizeof(Model) == 424512 * sizeof(float) && sizeof(float) == 4);
Model model;

void load(const string& file) {
    ifstream in(file, ios::binary);
    char header[4328];  // 8-byte length + JSON
    if (!in.read(header, sizeof(header)) || !in.read(reinterpret_cast<char*>(&model), sizeof(model))
        || in.peek() != EOF) throw runtime_error("Cannot read the pinned ChessDux checkpoint: " + file);
    // Guard direct binary loading against accidental substitutions. build.py also checks SHA-256.
    uint64_t digest = 0xcbf29ce484222325ULL;
    auto check = [&](const char* data, size_t n) {
        for (size_t i = 0; i < n; ++i)
            digest = (digest ^ static_cast<unsigned char>(data[i])) * 0x100000001b3ULL;
    };
    check(header, sizeof(header));
    check(reinterpret_cast<const char*>(&model), sizeof(model));
    if (digest != 0xb86d2b681ae7b2f9ULL) throw runtime_error("Wrong ChessDux checkpoint");
}

struct Cache {
    State key[Ctx], value[Ctx];

    State attend(const array<float, 3*D>& qkv, int pos) {
        copy_n(qkv.data() + D, D, key[pos].data());
        copy_n(qkv.data() + 2*D, D, value[pos].data());
        State output{};
        for (int h = 0; h < D; h += H) {
            float score[Ctx], peak = -numeric_limits<float>::infinity();
            for (int t = 0; t <= pos; ++t) {
                score[t] = dot<H>(qkv.data()+h, key[t].data()+h) / sqrtf(H);
                peak = max(peak, score[t]);
            }
            float total = 0;
            for (int t = 0; t <= pos; ++t) total += (score[t] = expf(score[t] - peak));
            for (int t = 0; t <= pos; ++t) {
                float p = score[t] / total;
                for (int i = h; i < h+H; ++i) output[i] += p * value[t][i];
            }
        }
        return output;
    }
};

Cache cache[Layers];
vector<int> cached;

State step(int token, int pos) {
    State x;
    for (int i = 0; i < D; ++i) x[i] = model.tokens[token][i] + model.positions[pos][i];
    for (int l = 0; l < Layers; ++l) {
        const Block& block = model.layers[l];
        auto qkv = block.qkv(block.ln1(x));
        auto attention = block.projection(cache[l].attend(qkv, pos));
        for (int i = 0; i < D; ++i) x[i] += attention[i];
        auto hidden = block.up(block.ln2(x));
        for (float& v : hidden) v *= 0.5f * (1.0f + erff(v * 0.7071067811865475f));
        auto mlp = block.down(hidden);
        for (int i = 0; i < D; ++i) x[i] += mlp[i];
    }
    return x;
}

Logits project(const State& x) {
    auto y = model.final_norm(x);
    Logits logits;
    for (int i = 0; i < Vocab; ++i) logits[i] = dot<D>(model.tokens[i].data(), y.data());
    return logits;
}

Logits history_logits(const vector<int>& history) {
    // Reuse only matching history. Candidate prefixes occupy later slots and are disposable.
    size_t begin = 0;
    while (begin + 1 < history.size() && begin < cached.size() && history[begin] == cached[begin])
        ++begin;
    State x;
    for (size_t i = begin; i < history.size(); ++i) x = step(history[i], int(i));
    cached = history;
    return project(x);
}

struct Candidate {
    string name;
    array<int, 4> ids;

    Candidate(const Board& board, Move move) : name(uci::moveToUci(move)) {
        // ChessDux squares are file-major. For castling use the king's actual destination.
        auto square = [&](int i) { return 8 * (name[i] - 'a') + name[i+1] - '1'; };
        ids = {4 + int(board.at(move.from())), 16 + square(0), 80 + square(2), -1};
        if (name.size() == 5) ids[3] = 144 + int(string_view("qrbn").find(name[4]));
    }

    int length() const { return ids[3] < 0 ? 3 : 4; }
};

Board board;
vector<int> history{1};

void position(istringstream& in) {
    string word;
    in >> word;
    board = Board();
    if (word == "fen") {
        string fen;
        while (in >> word && word != "moves") fen += word + " ";
        if (!board.setFen(fen)) throw runtime_error("Invalid FEN");
    } else if (word == "startpos") {
        if (in >> word && word != "moves") throw runtime_error("Expected moves after startpos");
    } else throw runtime_error("Expected startpos or fen");

    vector<Candidate> plies;
    int count = 1;  // BOS, no EOS in a live game
    while (in >> word) {
        auto move = uci::uciToMove(board, word);
        if (!move.move() || !board.isLegal(move)) throw runtime_error("Illegal move " + word);
        plies.emplace_back(board, move);
        count += plies.back().length();
        board.makeMove(move);
    }
    // Drop whole move pairs to keep side alignment. Allow up to three input
    // tokens to score the fourth (promotion) token within the learned positions.
    size_t first = 0;
    while (count + 3 > Ctx) {
        count -= plies[first].length() + plies[first+1].length();
        first += 2;
    }
    history.assign(1, 1);
    for (size_t i = first; i < plies.size(); ++i) {
        const auto& m = plies[i];
        history.insert(history.end(), m.ids.begin(), m.ids.begin() + m.length());
    }
}

struct Policy {
    bool debug;
    string best = "0000";
    double best_score = -numeric_limits<double>::infinity();

    // Each group shares an input prefix. Score with full-vocabulary log-softmax
    // before masking. A prefix can be skipped only if even probability 1 for
    // every remaining token cannot beat the best complete legal move.
    void rank(const Candidate* first, const Candidate* end, int d, double prefix, const Logits& logits) {
        double peak = *max_element(logits.begin(), logits.end());
        double sum = 0;
        for (float v : logits) sum += exp(v - peak);
        double normalizer = peak + log(sum);
        struct Group { const Candidate *first, *end; double score; };
        vector<Group> groups;
        for (auto it = first; it != end;) {
            auto begin = it;
            int id = begin->ids[d];
            while (it != end && it->ids[d] == id) ++it;
            double score = prefix + (logits[id] - normalizer);
            if (d + 1 == begin->length()) {
                if (debug) cout << "move " << begin->name << ' ' << score << '\n';
                if (score > best_score || (score == best_score && begin->name < best)) {
                    best_score = score;
                    best = begin->name;
                }
            } else groups.push_back({begin, it, score});
        }
        sort(groups.begin(), groups.end(), [](auto& a, auto& b) { return a.score > b.score; });
        for (auto& g : groups) {
            if (!debug && g.score < best_score) break;
            auto x = step(g.first->ids[d], int(history.size()) + d);
            rank(g.first, g.end, d+1, g.score, project(x));
        }
    }

    void play() {
        auto start = chrono::steady_clock::now();
        Movelist moves;
        movegen::legalmoves(moves, board);
        vector<Candidate> choices;
        for (auto move : moves) choices.emplace_back(board, move);
        if (!choices.empty()) {
            sort(choices.begin(), choices.end(), [](auto& a, auto& b) { return a.ids < b.ids; });
            auto logits = history_logits(history);
            if (debug) {
                cout << setprecision(10) << "tokens";
                for (int t : history) cout << ' ' << t;
                cout << "\nlogits";
                for (float v : logits) cout << ' ' << v;
                cout << '\n';
            }
            rank(choices.data(), choices.data()+choices.size(), 0, 0.0, logits);
            if (!isfinite(best_score)) throw runtime_error("Invalid ChessDux score");
            auto elapsed = chrono::duration_cast<chrono::milliseconds>(chrono::steady_clock::now() - start);
            cout << "info time " << elapsed.count() << " pv " << best << '\n';
        }
        cout << "bestmove " << best << endl;
    }
};
}  // namespace

int main(int argc, char** argv) {
    try {
        string path = argc ? argv[0] : "";
        auto sep = path.find_last_of("/\\");
        load((sep == string::npos ? "" : path.substr(0, sep+1)) + "chessgpt.bin");
        string line, command;
        while (getline(cin, line)) {
            istringstream in(line);
            if (!(in >> command)) continue;
            if (command == "quit") break;
            if (command == "uci") {
                cout << "id name ChessDux\nid author julesdamidaux (model), JEPAfish (adapter)\n"
                        "option name EvalFile type string default chessgpt.bin\nuciok" << endl;
            } else if (command == "isready") cout << "readyok" << endl;
            else if (command == "ucinewgame") {
                board = Board();
                history.assign(1, 1);
                cached.clear();
            } else if (command == "setoption" && line.find("name EvalFile value ") != string::npos) {
                load(line.substr(line.find("name EvalFile value ") + string("name EvalFile value ").size()));
                cached.clear();
            } else if (command == "position") position(in);
            else if (command == "go" || command == "policy") Policy{command == "policy"}.play();
        }
    } catch (const exception& e) {
        cerr << e.what() << endl;
        return 1;
    }
}
