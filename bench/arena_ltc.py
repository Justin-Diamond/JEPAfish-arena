"""Run the isolated 13-player long-clock round robin with a local OpenBench server."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime

from arena_ltc_worker import OUT, PAIRS, TC, ROOT, verify_core, options, run
from openbench_local import SERVER, URL
import requests


def log(*args):
    print(datetime.now().isoformat(timespec="seconds"), *args, flush=True)


def service():
    # Reconnect if the original interactive OpenBench server exits.
    with requests.Session() as s:
        s.trust_env = False
        for i in range(12):
            try:
                s.get(URL + "/clientVersionRef/", timeout=3).raise_for_status()
                return
            except requests.ConnectionError:
                if i == 1:
                    log("Starting OpenBench on loopback")
                    with (OUT / "server.log").open("ab") as stream:
                        subprocess.Popen([sys.executable, "-B", "-u", "manage.py", "runserver",
                                          "127.0.0.1:8007", "--noreload"], cwd=SERVER,
                                         stdout=stream, stderr=subprocess.STDOUT,
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                time.sleep(1)
    raise ConnectionError("OpenBench unavailable")


def refresh():
    if not (ROOT / "bench/ltc_standings.py").exists():
        return
    try:
        import ltc_standings
        if not hasattr(ltc_standings, "refresh"):
            del sys.modules["ltc_standings"]
            return
        ltc_standings.refresh()
    except Exception:
        traceback.print_exc()
        sys.modules.pop("ltc_standings", None)


def matches():
    seen = {}
    for path in OUT.glob("match-*.json"):
        m = json.loads(path.read_text(encoding="utf8"))
        c = m["config"]
        pair = c["dev_label"], c["base_label"]
        if pair not in PAIRS or pair in seen or c["tc"] != TC or c["games"] != 100:
            raise ValueError(f"Unexpected or duplicate pairing in {path}")
        seen[pair] = m
    return seen


def verify(pair):
    data = matches().get(pair, {})
    result = data.get("results", {})
    if result.get("error") or result.get("games") != 100 or len(data.get("pairs", [])) != 50:
        raise RuntimeError(f"Incomplete pairing {pair}, will not duplicate submissions")
    number = result["id"]
    marker = OUT / "verified" / f"{number}.txt"
    if marker.exists():
        return
    # Wait for OpenBench's archive watcher. Run checks separately to pick up updated validators.
    script = "import audit,arena_ltc_worker as w; audit.RUNS=w.OUT; audit.audit(%d)" % number
    for attempt in range(5):
        p = subprocess.run([sys.executable, "-B", "-c", script], cwd=ROOT / "bench",
                           capture_output=True, text=True, timeout=160)
        if p.returncode == 0:
            log(p.stdout.strip())
            marker.write_text(p.stdout, encoding="utf8")
            return
        if attempt != 4:
            time.sleep(8)
    raise ValueError(p.stderr[-1600:])


def wait_for_worker(done):
    last = 0
    while not done():
        try:
            service()
        except Exception:
            traceback.print_exc()
        if time.monotonic() - last >= 20:
            refresh()
            last = time.monotonic()
        time.sleep(5)


def main(adopt=None, legs=None):
    verify_core()
    service()
    selected = set(range(len(PAIRS))) if legs is None else set(legs)
    log(f"{len(selected)} local matches at {TC}. Schedule PID {os.getpid()}")
    (OUT / "verified").mkdir(exist_ok=True)
    if adopt is not None:
        if PAIRS[0] not in matches():
            raise RuntimeError("No opening match to follow")
        # A process handle remains unique even if Windows later reuses the PID.
        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = ctypes.c_void_p
        handle = kernel.OpenProcess(0x100000, False, adopt)
        if not handle:
            raise OSError("No active match worker")
        try:
            log("Following current match", adopt)
            wait_for_worker(lambda: kernel.WaitForSingleObject(ctypes.c_void_p(handle), 0) == 0)
        finally:
            kernel.CloseHandle(ctypes.c_void_p(handle))
    errors = []
    for i, pair in enumerate(PAIRS):
        if i not in selected:
            continue
        service()
        existing = matches()
        if pair not in existing:
            if shutil.disk_usage(OUT).free < 2 * 1024**3:
                raise OSError("Less than 2 GiB free")
            jobs = 5 if "Smallbrain 7" in pair else 8
            log(f"Match {i+1}/{len(PAIRS)}", *pair, f"({jobs} workers)")
            with (OUT / f"leg-{i:02}.log").open("ab") as out, (OUT / f"leg-{i:02}.err").open("ab") as err:
                p = subprocess.Popen([sys.executable, "-B", "-u", "bench/arena_ltc_worker.py",
                                      str(i), "--jobs", str(jobs)], cwd=ROOT, stdout=out, stderr=err)
                wait_for_worker(lambda: p.poll() is not None)
                log("Worker exit", p.wait())
        try:
            verify(pair)
        except Exception:
            traceback.print_exc()
            errors.append(pair)
        refresh()
    (OUT / "needs-review.json").write_text(json.dumps(errors), encoding="utf8")
    if errors:
        raise RuntimeError(f"{len(errors)} pairings need review. See schedule.err")
    log(f"Verified {100 * len(selected)} local games")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adopt", type=int, help="Follow an already-started first worker on Windows")
    parser.add_argument("--legs", type=int, nargs="+", choices=range(len(PAIRS)))
    config = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    os.chdir(ROOT)
    with (OUT / "schedule.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            # Hold only a temporary system wake request. Let the display turn off normally.
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        main(config.adopt, config.legs)
