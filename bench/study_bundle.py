"""Ship the editable research paper at the original source download URL."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import argparse

PUBLIC = Path(__file__).resolve().parents[1] / "public"
DEST = PUBLIC / "JEPAfish-source.zip"
LOCAL_LINKS = ("study384.css", "contact.css", "site-nav.css", "jepafish.png")
FILES = ("JEPAfish-Study.docx", "JEPAfish-Study.html", *LOCAL_LINKS,
         "site-nav-inter.woff2", "site-nav-inter-LICENSE.txt", "site-nav-lucide-LICENSE.txt",
         "jepafish-paper.png", "arena-study.png")
SITE = "https://justin-diamond.github.io/JEPAfish/"


def contents():
    for name in FILES:
        data = (PUBLIC / name).read_bytes()
        if name.endswith(".html"):
            # Navigation, games and downloads open on the live site. Keep
            # stylesheets and the favicon beside the HTML for offline reading.
            for quote in (b'"', b"'"):
                start = b"href=" + quote + b"./"
                data = data.replace(start, b"href=" + quote + SITE.encode())
            for asset in LOCAL_LINKS:
                data = data.replace((SITE + asset).encode(), ("./" + asset).encode())
        yield name, data
    yield "README.txt", (
        "Open JEPAfish-Study.docx for editing or JEPAfish-Study.html for reading.\n"
        "Navigation, replay, data and download links open the public Arena online.\n"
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
