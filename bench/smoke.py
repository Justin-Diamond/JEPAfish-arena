"""Round-trip a tiny test in a disposable OpenBench database and isolated HTTP server."""
from pathlib import Path
import bz2
import json
import os
import sys
from tempfile import TemporaryDirectory
import threading
from wsgiref.simple_server import make_server

import django
from django.core.management import call_command

import openbench_local as ob
import run


def main():
    args = run.options()
    args.games, args.no_feed = 2 * args.jobs, True
    args.max_plies = 18
    with TemporaryDirectory() as tmp:
        run.RUNS = Path(tmp)
        sys.path.insert(0, str(ob.SERVER))
        os.environ["DJANGO_SETTINGS_MODULE"] = "OpenSite.settings"
        from OpenSite import settings
        settings.DATABASES["default"]["NAME"] = str(run.RUNS / "db.sqlite3")
        settings.MEDIA_ROOT = str(run.RUNS / "media")
        # Match the command-line migration path. No watcher should be started.
        sys.argv[:] = ["manage.py", "migrate"]
        django.setup()
        call_command("migrate", interactive=False, verbosity=0)
        from OpenSite.wsgi import application
        from OpenBench.models import Test, PGN, Result
        from django.db import connections
        with make_server("127.0.0.1", 0, application) as server:
            ob.URL = "http://127.0.0.1:" + str(server.server_port)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                run.run(args)
                assert Test.objects.get().games == args.games
                assert Result.objects.get().games == args.games
                assert PGN.objects.count() == args.jobs
                for row in PGN.objects.all():
                    archive = Path(settings.MEDIA_ROOT) / row.filename()
                    assert bz2.decompress(archive.read_bytes()).count(b"[Event ") == 2
                for i in range(1, args.games + 1):
                    game = json.loads((run.RUNS / "replays" / f"1-{i}.json").read_text())
                    players = game["frames"][-1]["engines"]
                    for side, player in zip(("dev","base"), players[::1 if i % 2 else -1]):
                        if getattr(args, side + "_engine", None):
                            assert player["mode"] == "external"
                            assert "current" not in player and "forecast" not in player
                        else:
                            assert len(player["current"]) == 4
                for path in ["/", "/test/1/", "/machines/"]:
                    assert ob.requests.get(ob.URL + path, timeout=30).status_code == 200
                print("Disposable OpenBench match passed.")
            finally:
                server.shutdown()
                thread.join()
                connections.close_all()


if __name__ == "__main__":
    main()

