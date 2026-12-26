"""Package the native JEPAguppy binary from build_guppy.py."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parents[2]
with TemporaryDirectory() as folder:
    player = Path(folder) / "JEPAguppy"
    run(["strip", "--strip-all", "-o", player, root / "runs/minnow/JEPAguppy"], check=True)
    player.chmod(0o755)
    with ZipFile(root / "public/guppy/JEPAguppy-Linux.zip", "w", ZIP_DEFLATED) as archive:
        archive.write(player, player.name)
        archive.write(root / "engine/minnow/GUPPY.md", "README.md")
        for path in ["LICENSE", "engine/vendor/LICENSE"]:
            archive.write(root / path, path)
    print(player.name, player.stat().st_size, "bytes")
