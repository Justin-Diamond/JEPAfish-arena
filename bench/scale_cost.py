"""Repeatable warm scalar-position timing of the native tuned evaluator."""
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import platform
import random
from statistics import median, quantiles
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
CPP = ROOT / "bench/scale_cost.cpp"
ZIG = ROOT / "engine/.compiler/ziglang/zig.exe"
FLAGS = ["-std=c++17", "-O3", "-DNDEBUG", "-march=haswell", "-ffp-contract=fast",
         "-fno-math-errno", "-fno-trapping-math", "-s"]
WIDTHS = {"small": (256, [], "jepa.exe"), "medium": (356, ["-DJEPA_WIDTH712"], "jepa-712.exe"),
          "large": (456, ["-DJEPA_LARGE"], "jepa-large.exe")}
OUT = ROOT / "runs/scale/eval-cost.json"
SEED, TRIALS, LOOPS = 7316, 25, 1800


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def stats(xs):
    q = quantiles(xs, n=10, method="inclusive")
    return dict(median=median(xs), p10=q[0], p90=q[-1])


def main():
    fens = [r["fen"] for r in json.loads((ROOT/"bench/move_quality.json").read_bytes())["boards"][:80]]
    assert len(set(fens)) == 80
    models, jobs = {}, {}
    with TemporaryDirectory(prefix="jepa-eval-") as folder, ExitStack() as stack:
        for key, (n, flags, engine) in WIDTHS.items():
            binary = Path(folder)/(key+".exe")
            subprocess.run([ZIG, "c++", *FLAGS, *flags, CPP, "-o", binary], cwd=folder, check=True)
            files = sorted((ROOT/"models/scale").glob(key+"-*.nnue"))
            assert len(files)>=2
            proc = stack.enter_context(subprocess.Popen([binary,*files],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True))
            stack.callback(proc.stdin.close)
            proc.stdin.write("\n".join(fens)+"\n")
            proc.stdin.flush()
            for ix,file in enumerate(files):
                values = list(map(int,proc.stdout.readline().split()))
                assert len(values)==80 and file.stat().st_size==(787*n+9)*4
                cmd = [f"setoption name Model value {file}","setoption name Mode value tuned"]
                for fen in fens:
                    cmd.extend(["position fen "+fen,"eval"])
                uci = subprocess.check_output([ROOT/"engine"/engine],input="\n".join(cmd+["quit",""]),text=True)
                assert values == [int(l[5:]) for l in uci.splitlines() if l.startswith("eval ")]
                models[file.stem] = dict(activations=2*n,sha256=digest(file),scores=values,ns_per_eval=[])
                jobs[file.stem] = (proc, ix, sum(values)*LOOPS)
            print(key,"verified",len(files),"models",flush=True)
        rng = random.Random(SEED)
        order = list(jobs)
        schedules = []
        for trial in range(TRIALS+2):
            rng.shuffle(order)
            if trial>=2:
                schedules.append(order.copy())
            for name in order:
                proc, ix, expected = jobs[name]
                proc.stdin.write(f"{ix} {LOOPS}\n")
                proc.stdin.flush()
                ns, checksum = map(int,proc.stdout.readline().split())
                assert checksum==expected and ns>0
                if trial>=2:
                    models[name]["ns_per_eval"].append(ns/(80*LOOPS))
    comparisons={}
    for name, m in models.items():
        series=m["ns_per_eval"]
        m["ns_summary"]=stats(series)
        baseline=models[name.split("-")[0]+"-baseline"]["ns_per_eval"]
        comparisons[name]=stats([x/y for x,y in zip(series,baseline)])
        print(name,m["ns_summary"],comparisons[name],flush=True)
    result=dict(models=models,paired_ns_ratio_to_baseline=comparisons,trial_order=schedules,
                flags=FLAGS,widths=WIDTHS,seed=SEED,loops=LOOPS,trials=TRIALS,warmup_rounds=2,
                cpu=platform.processor(),platform=platform.platform(),source="First 80 bench/move_quality.json boards",
                fens=fens,hashes={p.name:digest(p) for p in (CPP,Path(__file__),ROOT/"engine/nnue.hpp")},
                scope="Warm, single-thread native Acc::score plus precomputed piece-square blend, side to move. "
                      "No accumulator updates, forecasts, search, or IPC in timed region. Each model checked against UCI. "
                      "Shuffled, interleaved trials on a shared, unpinned host. P10 and p90 describe timing variation, not confidence bounds.")
    OUT.parent.mkdir(parents=True,exist_ok=True)
    OUT.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")


if __name__ == "__main__":
    main()
