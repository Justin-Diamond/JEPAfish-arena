"""Ship the editable research paper at the original source download URL."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import argparse

PUBLIC = Path(__file__).resolve().parents[1] / "public"
DEST = PUBLIC / "JEPAfish-source.zip"
FILES = ("JEPAfish-Study.docx", "JEPAfish-Study.html", "study384.css",
         "jepafish-paper.png", "arena-study.png")
SITE = "https://justin-diamond.github.io/JEPAfish/"


def contents():
    for name in FILES:
        data = (PUBLIC / name).read_bytes()
        if name.endswith(".html"):
            # Keep the local images and stylesheet. Open games and downloads
            # on the live site when the reader opens a copy from disk.
            for quote in (b'"', b"'"):
                start = b"href=" + quote + b"./"
                data = data.replace(start, b"href=" + quote + SITE.encode())
                data = data.replace((SITE + "study384.css").encode(), b"./study384.css")
        yield name, data
    yield "README.txt", (
        "Open JEPAfish-Study.docx for editing or JEPAfish-Study.html for reading.\n"
        "Replay and data links open the public Arena online.\n"
        "Paper generator and engine code at https://github.com/Justin-Diamond/JEPAfish\n"
        "For engine sources and weights download " + SITE + "JEPAfish-Engine-Source.zip\n"
    ).encode()


def bundle(check):
    files = dict(contents())
    if not check:
        with ZipFile(DEST, "w") as z:
            for name, data in files.items():
                z.writestr(ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0)), data, ZIP_DEFLATED)
    with ZipFile(DEST) as z:
        if z.namelist() != list(files) or any(z.read(k) != v for k, v in files.items()):
            raise ValueError("Study archive and current report differ")
    print("Verified editable study archive", DEST.stat().st_size, "bytes")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    bundle(cli.parse_args().check)
