"""Measure the native and headless JEPAfish processes on this host, outside the Arena."""
from hashlib import sha256
from types import SimpleNamespace
import argparse
import json
import subprocess
import chess.engine
from memory import positions
from speed import ROOT, memory

WEB = ROOT / "public/engine"
OUT = ROOT / "runs/single/compact-memory.json"
EXE = ROOT / "engine/jepa-384.exe"
NET = ROOT / "models/dozen-million/dozen.nnue"
WASM = WEB / "JEPAfish-384.wasm"

def settings():
    paths = [EXE, NET, WASM, WEB / "worker.js", ROOT / "engine/headless.mjs"]
    assert NET.read_bytes() == (WEB / "JEPAfish-384.nnue").read_bytes()
    return dict(nodes=8000, hash_mib=16, os="Windows x64", model="384",
                sha256={p.name:sha256(p.read_bytes()).hexdigest() for p in paths},
                node=subprocess.check_output(["node", "--version"], text=True).strip())

def probe():
    info = settings()
    boards = positions()
    native = chess.engine.SimpleEngine.popen_uci(str(EXE), cwd=str(EXE.parent), timeout=30)
    results = []
    try:
        native.configure({"Model":str(NET),"Hash":16,"Mode":"tuned"})
        for board in boards:
            outcome = native.play(board, chess.engine.Limit(nodes=8000), game=object())
            assert outcome.move in board.legal_moves
            results.append({"fen":board.fen(), "native":outcome.move.uci()})
        pid = native.transport.get_pid()
        info.update(memory({1:SimpleNamespace(pid=pid)})[pid])
    finally:
        native.quit()
    script = """await import('./engine/headless.mjs');
        console.error(process.resourceUsage().maxRSS);"""
    for board,row in zip(boards,results):
        run = subprocess.run(["node","--input-type=module","-e",script,"--","--model","384",
                              "--nodes","8000","--fen",board.fen()],
                             cwd=ROOT,capture_output=True,text=True,check=True)
        data=json.loads(run.stdout)
        assert data["type"]=="bestmove" and board.parse_uci(data["move"]) in board.legal_moves
        row.update(wasm=data["move"],node_peak_kib=int(run.stderr.strip().splitlines()[-1]))
    info.update(results=results)
    OUT.parent.mkdir(parents=True,exist_ok=True)
    OUT.write_text(json.dumps(info,indent=2)+"\n", encoding="utf8")
    return info

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    results = json.loads(OUT.read_bytes()) if args.check else probe()
    assert all(results[k]==v for k,v in settings().items())
    assert [r["fen"] for r in results["results"]]==[b.fen() for b in positions()]
    print("Native peak MiB",round(results["peak_working_set_bytes"]/2**20,2))
    print("Headless Node + WASM peak MiB",round(max(r["node_peak_kib"] for r in results["results"])/1024,2))
