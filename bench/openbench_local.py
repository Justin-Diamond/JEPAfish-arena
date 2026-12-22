"""Private loopback adapter for the pinned OpenBench server, using its own ORM and HTTP hooks."""
from __future__ import annotations

import bz2
import errno
import hashlib
import json
import os
import platform
import secrets
import sys
import time
from contextlib import chdir, contextmanager
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / ".openbench"
URL = "http://127.0.0.1:8007"


@contextmanager
def write_lock():
    """Serialize worker writes. OpenBench's SQLite transaction can deadlock on upgrade."""
    with (SERVER / "local-submissions.lock").open("a+b") as handle:
        if not handle.tell():
            handle.write(b"1")
            handle.flush()
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            # LK_LOCK polls only once a second and fails after ten misses.
            # Competing workers can each submit several short requests per
            # second. Wait here, before making any HTTP request, so a lock
            # collision cannot cause a duplicate submission.
            deadline = time.monotonic() + 90
            while True:
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as exc:
                    if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                        raise
                    if time.monotonic() >= deadline:
                        raise TimeoutError("OpenBench submission lock busy") from exc
                    time.sleep(0.01 + secrets.randbelow(10) * 0.001)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        yield


def digest(path):
    # Multiple workers verify the same large binaries concurrently.
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def startup():
    # Share the OpenBench process lock so only the server watches uploaded PGNs.
    import django
    sys.path.insert(0, str(SERVER))
    os.environ["DJANGO_SETTINGS_MODULE"] = "OpenSite.settings"
    with chdir(SERVER):
        django.setup()


def histogram(scores):
    # Each chess game contributes 0, 1 or 2 half-points for Dev.
    if len(scores) != 2 or not set(scores) <= {0, 1, 2}:
        raise ValueError("Expected a color-reversed pair")
    return {
        "trinomial": " ".join(str(scores.count(k)) for k in range(3)),
        "pentanomial": " ".join(str(int(sum(scores) == k)) for k in range(5)),
    }


class LocalTest:
    def __init__(self, args):
        self.http = requests.Session()
        self.http.trust_env = False
        self.http.get(URL + "/clientVersionRef/", timeout=30).raise_for_status()
        startup()
        from django.contrib.auth.models import User
        from django.db import transaction
        from OpenBench.config import OPENBENCH_CONFIG
        from OpenBench.models import Engine, Machine, Profile, Result, ServerState, Test

        info = {
            "machine_name": "Local UCI worker", "concurrency": args.jobs, "supported": ["JEPAChess"],
            "python_ver": platform.python_version(), "os_name": platform.system(),
            "cpu_name": platform.processor(), "cpu_flags": [], "compilers": {}, "tokens": {},
            "client_ver": OPENBENCH_CONFIG["client_version"],
            "OPENBENCH_CONFIG_CHECKSUM": ServerState.checksum(),
        }

        with write_lock(), transaction.atomic():
            # A disabled, non-interactive owner. Never reuse an existing login.
            owner, created = User.objects.get_or_create(
                username="local-jepa-worker", defaults={"is_active": False}
            )
            if created:
                owner.set_unusable_password()
                owner.save()
            elif owner.is_active or owner.has_usable_password():
                raise RuntimeError("The local-jepa-worker username is already in use")
            profile, _ = Profile.objects.get_or_create(user=owner)
            profile.tests += 1
            profile.save()

            fields = {}
            for prefix in ["dev", "base"]:
                label = getattr(args, prefix + "_label")
                mode = getattr(args, prefix + "_mode")
                model = getattr(args, prefix + "_model")
                external = getattr(args, prefix + "_engine", None)
                if external:
                    engine_name = getattr(args, prefix + "_uci").get("name", external.stem)[:64]
                    fields[prefix], _ = Engine.objects.get_or_create(
                        name=label, source="local/engine/" + external.name, sha=digest(external)
                    )
                    # OpenBench uses Threads to classify tests, including engines
                    # which are single-threaded and expose no Threads option.
                    settings = {"Threads": 1, **getattr(args, prefix + "_config")}
                    # The pinned test detail page requires a numeric dev Hash.
                    # A policy without this UCI option gets no hash allocation.
                    # This is display metadata only, never a UCI command.
                    if prefix == "dev":
                        settings.setdefault("Hash", 0)
                    fields[prefix + "_engine"] = engine_name
                    fields[prefix + "_options"] = " ".join(
                        f"{k}={str(v).lower() if isinstance(v, bool) else v}" for k, v in settings.items()
                    )
                    fields[prefix + "_network"] = fields[prefix + "_netname"] = ""
                    fields[prefix + "_time_control"] = args.tc
                    info["supported"].append(engine_name)
                    continue
                native = getattr(args,"dev_native",args.engine) if prefix=="dev" else args.engine
                fields[prefix], _ = Engine.objects.get_or_create(
                    name=label, source="local/engine/" + native.name, sha=digest(native)
                )
                fields[prefix + "_engine"] = "JEPAChess"
                fields[prefix + "_options"] = f"Threads=1 Hash={args.hash} Mode={mode} Model={model.name}"
                fields[prefix + "_network"] = digest(model)[:8]
                fields[prefix + "_netname"] = label
                fields[prefix + "_time_control"] = args.base_tc if prefix == "base" else args.tc

            self.test = Test.objects.create(
                **fields, author=owner.username, test_mode="GAMES", approved=True, throughput=1,
                max_games=args.games, upload_pgns="VERBOSE", book_name=args.book.name[:32],
                win_adj="None" if args.no_adjudication else "movecount=4 score=900", draw_adj="None",
                info=f"Local UCI worker. Opening seed {args.seed}. Draw after {args.max_plies} plies.",
            )
            self.id = self.test.id
            self.machine = Machine.objects.create(
                user=owner, workload=self.id, info=info, secret=secrets.token_hex(32)
            )
            result = Result.objects.create(test=self.test, machine=self.machine)
            self.auth = {"machine_id": self.machine.id, "secret": self.machine.secret,
                         "test_id": self.id, "result_id": result.id}
        print(f"OpenBench {URL}/test/{self.id}/  {self.test}  {args.games} games", flush=True)

    def post(self, path, files=None, **data):
        with write_lock():
            for attempt in range(6):
                response = self.http.post(URL + "/" + path + "/", data={**self.auth, **data},
                                          files=files, timeout=20, allow_redirects=False)
                # The server's PGN watcher can also contend with atomic updates.
                # Retry only a known SQLite rollback, never an ambiguous timeout.
                if response.status_code != 500 or b"database is locked" not in response.content:
                    break
                if path == "clientSubmitResults":
                    expected = self.test.games
                    self.test.refresh_from_db()
                    if self.test.games != expected:
                        raise RuntimeError("Ambiguous result submission; refusing duplicate")
                time.sleep(.05 * 2**attempt)
        response.raise_for_status()
        payload = response.json()
        if "error" in payload:
            raise RuntimeError(payload["error"])
        return payload

    def submit(self, number, scores, pgns, stats):
        flags = stats.get("dev_flags", 0) + stats.get("base_flags", 0)
        self.post("clientSubmitResults", **histogram(scores), crashes=0, timelosses=flags, illegals=0)
        self.test.refresh_from_db()
        if self.test.games != number:
            raise RuntimeError("Server count mismatch, check if test was stopped")
        compressed = bz2.compress(("\n\n".join(pgns) + "\n\n").encode())
        self.post("clientSubmitPGN", files={"file": ("games.pgn.bz2", compressed)},
                  book_index=number // 2)
        self.post("clientSubmitNPSStats",
                  dev_nodes=stats["dev_nodes"], base_nodes=stats["base_nodes"],
                  dev_time=stats["dev_time"], base_time=stats["base_time"],
                  dev_time_scaled=stats["dev_time"], base_time_scaled=stats["base_time"])
        nps = [round(stats[side + "_nodes"] * 1000 / max(1, stats[side + "_time"]))
               for side in ("dev", "base")]
        self.post("clientSubmitNPS", nps=sum(nps) // 2, dev_nps=nps[0], base_nps=nps[1])

    def close(self, failed):
        from OpenBench.models import Test
        from OpenBench.stats import Elo
        with write_lock():
            if failed:
                Test.objects.filter(pk=self.id).update(error=True, finished=True)
            self.machine.workload = 0
            self.machine.secret = secrets.token_hex(32)
            self.machine.save(update_fields=["workload", "secret"])
        self.http.close()
        self.test.refresh_from_db()
        t = self.test
        report = {"id": self.id, "games": t.games, "dev": t.dev.name, "base": t.base.name,
                  "wins": t.wins, "draws": t.draws, "losses": t.losses, "error": t.error,
                  "penta": t.as_penta(), "tc": t.dev_time_control}
        if t.base_time_control != t.dev_time_control:
            report["base_tc"] = t.base_time_control
        # Student-t error bars degenerate when every opening pair has the same score.
        if sum(v > 0 for v in t.as_penta()) > 1:
            report["openbench_elo_lower_point_upper"] = [round(v, 2) for v in Elo(t.as_penta())]
        print(json.dumps(report), flush=True)
        return report


