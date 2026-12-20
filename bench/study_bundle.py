"""Ship the editable research paper at the original source download URL."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import argparse

PUBLIC = Path(__file__).resolve().parents[1] / "public"
DEST = PUBLIC / "JEPAfish-source.zip"
LOCAL_LINKS = ("study384.css", "contact.css", "site-nav.css", "jepafish.png")
FILES = ("JEPAfish-Study.docx", "JEPAfish-Study.html", *LOCAL_LINKS,
         "site-nav-inter.woff2", "site-nav-inter-LICENSE.txt", "site-nav-lucide-LICENSE.txt",
         "jepafish-paper.png", "jepafish-white.png", "arena-study.png", "arena-neuron.png", "logos/README.md")
SITE = "https://jepafish.com/"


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
    yield "LICENSE", (PUBLIC.parent / "LICENSE").read_bytes()
    yield "README.txt", (
        "JEPAfish by Justin Diamond · " + SITE + "JEPAfish-Study.html\n"
        "Original paper, figures and analysis © 2026 Justin Diamond.\n"
        "Creative Commons Attribution 4.0 · https://creativecommons.org/licenses/by/4.0/\n"
        "Credit Justin Diamond when sharing, link to the study and license, and indicate changes.\n"
        "See LICENSE for the separate JEPAfish software terms. Commercial use of the engine\n"
        "requires a separate license from justindiamondhq@gmail.com. See logos/README.md\n"
        "for artwork credits. Third-party materials retain their own terms.\n\n"
        "Open JEPAfish-Study.docx for editing or JEPAfish-Study.html for reading.\n"
        "Navigation, replay, data and download links open the public Arena online.\n"
        "Paper generator and Arena at https://github.com/Justin-Diamond/JEPAfish-arena\n"
        "Engine code at https://github.com/Justin-Diamond/JEPAfish\n"
        "For engine sources and weights download https://github.com/Justin-Diamond/JEPAfish/releases/download/v0.1.0/JEPAfish-Engine-Source.zip\n"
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
