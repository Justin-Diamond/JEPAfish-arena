"""Build the six-distance Oracle policy. No alpha-beta or reply generator.

--smoke uses transient offsets with the existing four-ply predictor.
--verify-only requires the final multi-horizon training export.
"""
import argparse
from pathlib import Path
import json
from tempfile import TemporaryDirectory
import shutil
from hashlib import sha256
import searchless384 as base
from searchless384 import HERE, LIVE, MODEL, send, positions, embed, score, np, unpack, positional

EXE=HERE/"oracle384.exe"
NET=HERE.parent/"models/oracle384/live.nnue"
H=[2,4,6,8,10,12]

def source():
    s=base.SOURCE
    def change(a,b):
        nonlocal s
        assert s.count(a)==1,a
        s=s.replace(a,b)
    change("static bool oracle=false;",r"""static bool oracle=false,multi=false,loadedMulti=false;
static Hidden offsets[6];""")
    change("    if(pred) return;", "    if(pred && loadedMulti==multi) return;")
    change("sizeof(Predictor)) || in.peek()!=EOF)", """sizeof(Predictor)) ||
       (multi && !in.read(reinterpret_cast<char*>(offsets),sizeof(offsets))) || in.peek()!=EOF)""")
    change("Oracle needs one four-ply predictor next to the evaluator", "Incorrect predictor size for Oracle mode")
    change("    pred=std::move(weights);", """    pred=std::move(weights);
    loadedMulti=multi;""")
    change("    Vector selectedX{}, selectedY{};", """    Vector selectedX{}, selectedY{};
    array<Vector,6> forecasts,chosenZ;
    array<int,6> scores,chosenScores;""")
    change("""        if(oracle) {y=forecast(x,4); ++calls;}
        const int neural=value(oracle ? y : x);""",r"""        int neural;
        if(multi) {
            // Six direct forecasts with the same candidate as origin. Share
            // the first matrix multiply. Never feed one prediction into another.
            const auto& p=pred[0];
            Hidden first,hidden;
            for(int j=0;j<64;j++) first[j]=dot(p.w[j],x)+p.b[j];
            int sum=0;
            for(int t=0;t<6;t++) {
                for(int j=0;j<64;j++) hidden[j]=max(0.f,first[j]+offsets[t][j]);
                auto& z=forecasts[t];
                for(int j=0;j<384;j++) z[j]=clip(x[j]+dot(p.v[j],hidden)+p.c[j]);
                int projected=value(z);
                sum+=projected;
                scores[t]=-sign*projected;
                ++calls;
            }
            neural=int(round(double(sum)/6));
        } else {
            if(oracle) {y=forecast(x,4); ++calls;}
            neural=value(oracle ? y : x);
        }""")
    change(r"""        if(inspect) cout<<"candidate "<<text<<' '<<cp<<' '<<neural<<' '<<rules<<'\n';""",
           r"""        if(inspect) {
            cout<<"candidate "<<text<<' '<<cp<<' '<<neural<<' '<<rules;
            if(multi) for(int n:scores) cout<<' '<<n;
            cout<<'\n';
        }""")
    change("if(oracle) selectedY=y;", "if(multi) {chosenZ=forecasts;chosenScores=scores;} else if(oracle) selectedY=y;")
    change('(oracle?"oracle":"greedy")','(multi?"multioracle":oracle?"oracle":"greedy")')
    change(r'''if(oracle) cout<<",\"horizon\":4";''',r'''if(multi) cout<<",\"horizons\":[2,4,6,8,10,12]";
        else if(oracle) cout<<",\"horizon\":4";''')
    change(r'''        if(oracle) cout<<",\"forecastCp\":"''',r'''        if(multi) {
            cout<<",\"forecastCp\":"<<chosenNeural<<",\"forecastCps\":[";
            for(int t=0;t<6;t++) cout<<(t?",":"")<<chosenScores[t];
            cout<<"],\"forecasts\":[";
            for(int t=0;t<6;t++) cout<<(t?",":"")<<concepts(chosenZ[t],1-stm);
            cout<<"]";
        }
        else if(oracle) cout<<",\"forecastCp\":"''')
    change("id name JEPAfish 384 Static","id name Oracle JEPAfish")
    change("default greedy var greedy var oracle","default greedy var greedy var oracle var multioracle")
    change('if(value!="greedy" && value!="oracle") throw invalid_argument("expected greedy or oracle");',
           'if(value!="greedy" && value!="oracle" && value!="multioracle") throw invalid_argument("unknown policy");')
    change('oracle=value=="oracle";','multi=value=="multioracle"; oracle=multi || value=="oracle";')
    return s

def generate():
    with TemporaryDirectory() as tmp:
        base.EXE=EXE
        base.SOURCE=source()
        out=base.generate(Path(tmp))
        shutil.copyfile(out,EXE)

def verify(net):
    pred=Path(str(net)+".pred")
    assert net.read_bytes()==MODEL.read_bytes() and pred.stat().st_size==49984*4
    W=unpack(net,[(768,192),(192,),(9,384),(9,)])
    a,b,c,d,offsets=unpack(pred,[(64,384),(64,),(384,64),(384,),(6,64)])
    boards=positions()
    commands=[f"setoption name Model value {net}","setoption name Mode value multioracle"]
    for board in boards:commands+=["position fen "+board.fen(),"inspect","go movetime 20"]
    lines=iter(send(EXE,commands))
    calls=0
    changed=0
    for board in boards:
        options={}
        sign=1 if board.turn else -1
        for _ in board.legal_moves:
            tag,move,cp,neural,rules,*values=next(lines).split()
            assert tag=="candidate" and len(values)==6
            values=np.array(list(map(int,values)))
            cp,neural,rules=map(int,(cp,neural,rules))
            after=board.copy(stack=False)
            after.push_uci(move)
            z=embed(after,W,after.turn)
            y=np.clip(z+np.maximum(0,z@a.T+b+offsets)@c.T+d,0.,1.)
            expected=np.clip([float(-sign*100*score(v,W)[0]) for v in y],-20000,20000)
            assert np.max(np.abs(expected-values))<.51,(move,expected,values)
            assert rules==-sign*positional(after)
            mean=-sign*sum(values)/6
            assert neural==int(np.sign(mean)*np.floor(abs(mean)+.5)) and cp==-int((neural+rules)/2)
            options[move]=(cp,values.tolist(),y)
            changed+=int(np.ptp(values)>0)
            calls+=6
        assert len(options)==board.legal_moves.count()
        trace=[next(lines) for _ in range(3)]
        assert trace==[next(lines) for _ in range(3)]
        assert trace[0].startswith("info depth 0 seldepth 0 nodes 0")
        meta=json.loads(trace[1].removeprefix("info string jepa "))
        assert meta["mode"]=="multioracle" and meta["predictions"]==6*len(options)
        if not options:
            assert trace[2]=="bestmove 0000"
            continue
        best=min(options,key=lambda move:(-options[move][0],move))
        assert trace[2]=="bestmove "+best and meta["horizons"]==H and meta["chosen"]["move"]==best
        assert meta["chosen"]["forecastCps"]==options[best][1]
        for z,view in zip(options[best][2],meta["chosen"]["forecasts"],strict=True):
            np.testing.assert_allclose(view,base.readout(z,W,not board.turn),atol=.051,rtol=0)
    assert next(lines,None) is None and changed>0
    base.verify(EXE,LIVE,"oracle",boards)
    base.verify(EXE,MODEL,"greedy",boards)
    print("Oracle verified on",len(boards),"boards,",calls//6,"moves,",calls,"forecasts,",changed,"with score variation")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--smoke",action="store_true")
    parser.add_argument("--verify-only",action="store_true")
    args=parser.parse_args()
    if not args.verify_only:generate()
    if args.smoke:
        with TemporaryDirectory() as tmp:
            n=Path(tmp)/"trial.nnue"
            shutil.copyfile(MODEL,n)
            Path(str(n)+".pred").write_bytes(Path(str(LIVE)+".pred").read_bytes()+
                np.random.default_rng(473).normal(0,.02,(6,64)).astype("<f4").tobytes())
            verify(n)
    else:
        verify(NET)
