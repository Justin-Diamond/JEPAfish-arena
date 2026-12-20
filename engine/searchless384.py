"""Build and check greedy and oracle 384 players without linking any search code.

Run .venv/Scripts/python.exe -B engine/searchless384.py to rebuild or add
--verify-only to check an installed copy. Model paths in the UCI protocol
are relative to the process's working directory when not absolute.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

os.environ["OPENBLAS_NUM_THREADS"]="1"
from test_drift import boards
from test_engine import HERE, chess, embed, forecast, np, readout, score, unpack
from test_boosted import positional
import chess.engine

EXE=HERE/"searchless384.exe"
TUNED=HERE/"jepa-384.exe"
MODEL=HERE.parent/"models/dozen-million/dozen.nnue"
LIVE=HERE.parent/"models/super384/live.nnue"
BASELINE=HERE.parent/"models/benchmark384-million/benchmark.nnue"

SOURCE=r'''
#include "nnue.hpp"
using namespace jepa;
static_assert(N==192 && sizeof(Network)==604452);
static_assert(sizeof(Predictor)==198400);
static string modelPath;
static bool oracle=false;

static void loadModel(const string& path) {
    modelPath=path;
    pred.reset();
    net=load<Network>(path);
    if(!net) throw invalid_argument("Cannot load 384 evaluator: "+path);
}

static void requirePredictor() {
    if(pred) return;
    auto weights=make_unique<Predictor[]>(1);
    ifstream in(modelPath+".pred",ios::binary);
    if(!in.read(reinterpret_cast<char*>(weights.get()),sizeof(Predictor)) || in.peek()!=EOF)
        throw invalid_argument("Oracle needs one four-ply predictor next to the evaluator");
    pred=std::move(weights);
}

struct Static {
    int cp, rules, total;
    Static(const Board& b, const Acc& a) {
        const int stm=b.sideToMove();
        cp=a.score(stm);
        rules=(stm ? -1 : 1)*a.positional[b.occ().count()<14];
        total=(cp+rules)/2;
    }
};

static void choose(Board& board, bool inspect) {
    // The sole legal-move list belongs to the supplied position.
    Movelist legal;
    movegen::legalmoves(legal,board);
    Acc root;
    root.reset(board);
    const int stm=board.sideToMove(), sign=stm ? -1 : 1;
    const Static now(board,root);
    int best=-100000, ties=0, calls=0, chosenRules=0, chosenNeural=0;
    Vector selectedX{}, selectedY{};
    string selected="0000";
    if(oracle && !legal.empty()) requirePredictor();
    for(Move m:legal) {
        board.makeMove(m);
        // Reset in square order for bit-identical standalone UCI eval scores.
        // No reply, terminal test, tactical extension or time management.
        Acc child;
        child.reset(board);
        // The successor and its four-ply latent forecast have the same
        // player to move. Keep the actual successor's rule contribution.
        const int rules=-sign*child.positional[board.occ().count()<14];
        Vector x=child.embed(1-stm), y;
        if(oracle) {y=forecast(x,4); ++calls;}
        const int neural=value(oracle ? y : x);
        const int cp=-((neural+rules)/2);
        board.unmakeMove(m);
        const string text=uci::moveToUci(m);
        if(inspect) cout<<"candidate "<<text<<' '<<cp<<' '<<neural<<' '<<rules<<'\n';
        if(cp==best) ++ties;
        if(cp>best || (cp==best && text<selected)) {
            if(cp>best) ties=1;
            best=cp; selected=text;
            selectedX=x;
            if(oracle) selectedY=y;
            chosenRules=-sign*rules;
            chosenNeural=-sign*neural;
        }
    }
    cout<<"info depth 0 seldepth 0 nodes 0 nps 0";
    if(!legal.empty()) cout<<" score cp "<<best<<" pv "<<selected;
    cout<<"\ninfo string jepa {\"mode\":\""<<(oracle?"oracle":"greedy")
        <<"\",\"current\":"<<concepts(root.embed(stm),stm)
        <<",\"blendCp\":["<<sign*now.cp<<','<<sign*now.rules<<','<<sign*now.total
        <<"],\"candidates\":"<<legal.size()<<",\"ties\":"<<ties<<",\"predictions\":"<<calls;
    if(!legal.empty()) {
        if(oracle) cout<<",\"horizon\":4";
        cout<<",\"chosen\":{\"move\":\""<<selected<<"\",\"originPly\":1"
            <<",\"current\":"<<concepts(selectedX,1-stm)
            <<",\"currentCp\":"<<(oracle ? -sign*value(selectedX) : chosenNeural)
            <<",\"rulesCp\":"<<chosenRules<<",\"blendedCp\":"<<sign*best;
        if(oracle) cout<<",\"forecastCp\":"<<chosenNeural<<",\"horizon\":4"
                       <<",\"forecast\":"<<concepts(selectedY,1-stm);
        cout<<'}';
    }
    cout<<"}\nbestmove "<<selected<<endl;
}

static Board position(istringstream& in) {
    string token,fen;
    in>>token;
    Board b;
    if(token=="fen") {
        while(in>>token && token!="moves") fen+=token+" ";
        if(!b.setFen(fen)) throw invalid_argument("bad FEN");
    } else if(token=="startpos") in>>token;
    else throw invalid_argument("bad position");
    while(in>>token) {
        auto m=uci::uciToMove(b,token);
        if(!m.move() || !b.isLegal(m)) throw invalid_argument("bad move");
        b.makeMove(m);
    }
    return b;
}

int main(int argc,char** argv) {
    const auto path=filesystem::absolute(argv[0]).parent_path().parent_path()
                        /"models"/"dozen-million"/"dozen.nnue";
    if(filesystem::exists(path)) loadModel(path.string());
    string line,cmd;
    Board board;
    while(getline(cin,line)) {
        istringstream in(line);
        if(!(in>>cmd)) continue;
        try {
            if(cmd=="quit") break;
            if(cmd=="uci")
                cout<<"id name JEPAfish 384 Static\nid author JEPAfish contributors\n"
                    <<"option name Model type string default "<<path.string()<<"\n"
                    <<"option name Mode type combo default greedy var greedy var oracle\n"
                    <<"option name Threads type spin default 1 min 1 max 1\nuciok"<<endl;
            else if(cmd=="isready") cout<<"readyok"<<endl;
            else if(cmd=="setoption") {
                string skip,key,value;
                in>>skip>>key>>skip;
                getline(in>>ws,value);
                if(key=="Model") loadModel(value);
                else if(key=="Mode") {
                    if(value!="greedy" && value!="oracle") throw invalid_argument("expected greedy or oracle");
                    oracle=value=="oracle";
                    if(!oracle) pred.reset();
                }
                else if(key=="Threads" && value!="1") throw invalid_argument("expected one thread");
            } else if(cmd=="position") board=position(in);
            else if(cmd=="ucinewgame") board=Board();
            else if(cmd=="eval" || cmd=="go" || cmd=="inspect") {
                if(!net) throw invalid_argument("Model not loaded");
                if(cmd=="eval") {
                    Acc a;
                    a.reset(board);
                    cout<<"eval "<<Static(board,a).total<<endl;
                } else choose(board,cmd=="inspect");
            }
        } catch(const exception& e) {
            cout<<"info string ERROR "<<e.what()<<endl;
            if(cmd=="go") cout<<"bestmove 0000"<<endl;
        }
    }
}
'''


def generate(tmp):
    (tmp/"main.cpp").write_text(SOURCE,encoding="utf8")
    compiler=HERE/".compiler/ziglang/zig.exe"
    subprocess.run([compiler,"c++","-std=c++17","-O3","-DNDEBUG","-march=haswell",
                    "-ffp-contract=fast","-fno-math-errno","-fno-trapping-math",
                    "-DJEPA_WIDTH384","-I",HERE,"-s","main.cpp","-o",EXE.name],
                   cwd=tmp,check=True)
    return tmp/EXE.name


def send(exe,cmds):
    p=subprocess.run([exe],cwd=HERE,input="\n".join([*cmds,"quit",""]),
                     text=True,capture_output=True,timeout=60,check=True)
    assert "ERROR" not in p.stdout,p.stdout[-700:]
    return p.stdout.splitlines()


def positions():
    b=chess.Board()
    for m in ("f2f3","e7e5","g2g4"):
        b.push_uci(m)
    # The legal d8h4 successor receives an ordinary static score even though
    # it ends the game. A drawn kings-only position still has legal moves.
    return boards()[:64]+[b,b.mirror(),chess.Board("8/8/4k3/8/8/8/8/K7 w - - 100 70"),
        chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"),
        chess.Board("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1")]


def reference(path,states):
    # Only UCI eval calls on the real tuned binary. No search is queried.
    cmds=[f"setoption name Model value {path}","setoption name Mode value tuned"]
    for b in states:
        cmds+=["position fen "+b.fen(),"eval"]
    lines=send(TUNED,cmds)
    assert len(lines)==len(states)
    return [int(t.split()[1]) for t in lines]


def verify(exe,path,mode,roots):
    oracle=mode=="oracle"
    w=unpack(path,[(768,192),(192,),(9,384),(9,)])
    if oracle:
        p=unpack(Path(str(path)+".pred"),[(64,384),(64,),(384,64),(384,)])
    children=[]
    states=[]
    commands=[f"setoption name Mode value {mode}",f"setoption name Model value {path}"]
    for b in roots:
        choices={}
        states.append(b)
        for move in b.legal_moves:
            after=b.copy(stack=False)
            after.push(move)
            choices[move.uci()]=after
            states.append(after)
        children.append(choices)
        commands+=["position fen "+b.fen(),"eval","inspect","go nodes 1"]
    output=iter(send(exe,commands))
    native=iter(reference(path,states))
    selected=[]
    for b,choices in zip(roots,children,strict=True):
        sign=1 if b.turn else -1
        root_eval=next(native)
        assert next(output)=="eval "+str(root_eval)
        observed={}
        for _ in choices:
            tag,m,cp,neural,rules=next(output).split()
            assert tag=="candidate" and m not in observed
            observed[m]=int(cp),int(neural),int(rules)
        assert observed.keys()==choices.keys()
        trace=[next(output) for _ in range(3)]
        assert trace==[next(output) for _ in range(3)]
        stats,report,best=trace
        assert stats.startswith("info depth 0 seldepth 0 nodes 0 nps 0")
        info=json.loads(report.removeprefix("info string jepa "))
        assert info["mode"]==mode and info["candidates"]==len(choices)
        assert info["predictions"]==(len(choices) if oracle else 0)
        z=embed(b,w,b.turn)
        np.testing.assert_allclose(info["current"],readout(z,w,b.turn),atol=.051,rtol=0)
        assert info["blendCp"][1:]==[positional(b),sign*root_eval]
        assert abs(info["blendCp"][0]-sign*100*score(z,w)[0])<.505
        if not choices:
            assert best=="bestmove 0000" and "chosen" not in info
            continue
        scores={}
        for m,after in choices.items():
            actual=next(native)
            x=embed(after,w,after.turn)
            y=forecast(x,p) if oracle else x
            cp,neural,rules=observed[m]
            assert rules==-sign*positional(after)
            expected=np.clip(100*score(y,w)[0],-20000,20000)
            assert abs(neural-expected)<.505,(m,neural,expected)
            assert cp==-int((neural+rules)/2)
            if not oracle:
                assert cp==-actual
            scores[m]=cp
        move=min(scores,key=lambda m:(-scores[m],m))
        selected.append(move)
        assert stats.endswith(f" score cp {scores[move]} pv {move}")
        assert best=="bestmove "+move and info["ties"]==sum(t==scores[move] for t in scores.values())
        chosen=info["chosen"]
        assert chosen["move"]==move and chosen["originPly"]==1
        assert chosen["blendedCp"]==sign*scores[move] and chosen["rulesCp"]==positional(choices[move])
        after=choices[move]
        x=embed(after,w,after.turn)
        assert abs(chosen["currentCp"]+sign*100*score(x,w)[0])<.505
        np.testing.assert_allclose(chosen["current"],readout(x,w,after.turn),atol=.051,rtol=0)
        if oracle:
            assert info["horizon"]==chosen["horizon"]==4
            assert chosen["forecastCp"]==-sign*observed[move][1]
            np.testing.assert_allclose(chosen["forecast"],readout(forecast(x,p),w,after.turn),atol=.051,rtol=0)
        else:
            assert "forecast" not in report and "horizon" not in report
    assert next(output,None) is None and next(native,None) is None
    print("Verified",path.name,mode,len(roots),"positions,",sum(map(len,children)),"successors.",flush=True)
    return selected


def check(exe):
    metadata=json.loads(MODEL.with_suffix(".json").read_bytes())
    assert metadata["training_games"]==1000000
    assert LIVE.read_bytes()==MODEL.read_bytes()
    assert sha256(MODEL.read_bytes()).hexdigest()==metadata["sha256"]
    assert sha256(Path(str(LIVE)+".pred").read_bytes()).hexdigest()==metadata["predictor_sha256"]
    cases=positions()
    greedy=verify(exe,MODEL,"greedy",cases)
    oracle=verify(exe,LIVE,"oracle",cases)
    verify(exe,BASELINE,"greedy",cases)
    print("Oracle changed",sum(x!=y for x,y in zip(greedy,oracle)),"of",len(greedy),"legal selections.")
    engine=chess.engine.SimpleEngine.popen_uci(str(exe),cwd=str(HERE),timeout=15)
    try:
        assert "Hash" not in engine.options
        for mode,model in (("oracle",LIVE),("greedy",MODEL)):
            engine.configure({"Model":str(model),"Mode":mode,"Threads":1})
            for limit in (chess.engine.Limit(nodes=1000),chess.engine.Limit(time=.02),chess.engine.Limit(depth=4)):
                r=engine.play(chess.Board(),limit,game=object(),info=chess.engine.INFO_ALL)
                assert all(r.info[k]==0 for k in ("depth","seldepth","nps","nodes"))
                assert r.info["pv"]==[r.move]
                t=json.loads(r.info["string"].removeprefix("jepa "))
                assert t["mode"]==mode and t["candidates"]==20
                assert t["predictions"]==(20 if mode=="oracle" else 0)
    finally:
        engine.quit()


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Checks require assertions.")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only",action="store_true")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="static384-") as folder:
        exe=EXE if args.verify_only else generate(Path(folder))
        check(exe)
        if not args.verify_only:
            shutil.copyfile(exe,EXE)
    print(EXE,EXE.stat().st_size,"bytes")
