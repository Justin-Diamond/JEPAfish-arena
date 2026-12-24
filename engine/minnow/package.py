"""Package the Linux executables after running build.py from the repo root."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

with TemporaryDirectory() as folder:
    players = ["JEPAminnow", "NNUEminnow"]
    for player in players:
        dest = Path(folder) / player
        run(["strip", "--strip-all", "-o", dest, Path("runs/minnow") / player], check=True)
        dest.chmod(0o755)
        print(player, dest.stat().st_size, "bytes")
    for name, engines in [("JEPAminnow", players[:1]), ("Minnow", players)]:
        with ZipFile(f"public/minnow/{name}-Linux.zip", "w", ZIP_DEFLATED) as archive:
            for player in engines:
                archive.write(Path(folder) / player, player)
            for path in ["LICENSE", "engine/vendor/LICENSE", "engine/minnow/README.md"]:
                archive.write(path)
