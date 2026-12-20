"""ArenaHeader links for static pages, including the printable whitepaper."""
from html import escape


# The same Lucide Swords icon as Play.jsx. See public/site-nav-lucide-LICENSE.txt.
SWORDS = """<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24"
fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"
class="lucide lucide-swords" aria-hidden="true">
<path d="m13 19 6-6"/><path d="M14.5 17.5 3.586 6.586A2 2 0 0 1 3 5.172V3h2.172a2 2 0 0 1 1.414.586L17.5 14.5"/>
<path d="m14.828 6.172 2.586-2.586A2 2 0 0 1 18.828 3H21v2.172a2 2 0 0 1-.586 1.414l-2.586 2.586"/>
<path d="m16 16 4 4"/><path d="m19 21 2-2"/><path d="m5 14 4 4"/><path d="m5 21-2-2"/><path d="M7.5 16.5 4 20"/>
</svg>"""


def navigation(*, report=True, final=True, base="./"):
    """Return the banner and any document downloads as siblings of main."""
    home = escape(base, quote=True)
    current = ' aria-current="page"' if report else ''
    downloads = ""
    if report and final:
        downloads = f"""
<div class="whitepaper-files" role="group" aria-label="Whitepaper downloads">
  <span>Download the whitepaper</span>
  <a href="{home}JEPAfish-Study.pdf" download>PDF</a>
  <a href="{home}JEPAfish-Study.docx" download>Word</a>
</div>"""
    return f"""<div class="site-nav-band">
<header class="arena-header">
  <strong><a class="arena-brand" href="{home}"><img src="{home}jepafish.png" width="38" height="38" alt=""><span class="arena-wordmark">JEPA<i>fish</i> Arena</span></a></strong>
  <nav class="arena-play-links" aria-label="Play and watch">
    <a class="dashboard-play" href="{home}?play=1">{SWORDS}Challenge JEPAfish</a>
    <a class="watch-link" href="{home}?watch=1">Watch</a>
  </nav>
  <nav class="arena-tabs" aria-label="Main">
    <a href="{home}?arena=1">Arena</a>
    <a href="{home}?games=">Games</a>
    <a href="{home}?leaderboard=1">Leaderboard</a>
    <a href="{home}?openbench=1">OpenBench</a>
  </nav>
  <a class="dashboard-report" href="{home}JEPAfish-Study.html"{current}>Read the Whitepaper</a>
</header>
</div>{downloads}"""
