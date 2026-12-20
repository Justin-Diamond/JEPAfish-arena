"""Evidence for the main engine, derived from the verified field."""


def compact_rank(data, fish):
    rows = data["rows"]
    small = [r for r in rows if 0 < r["parameters"] < 1_000_000]
    compact = [r for r in rows if 0 < r["mb"] < 2]
    assert len(small) == len(compact) == 12
    assert [r["name"] for r in small if r["elo"] > fish["elo"]] == ["Smallbrain 7"]
    assert max(compact, key=lambda r: r["elo"]) == fish
    assert fish["parameters"] == 197633 and fish["elo"] > 2400
    assert rows[fish["rank"] - 1]["name"] == fish["name"]
    return f"""<div class="key-results" aria-label="JEPAfish results">
    <div><b>{fish["elo"]:,}</b>Local Elo</div><div><b>{fish["parameters"]:,}</b>Parameters</div>
    <div><b>{fish["mb"]:.2f} MB</b>Engine file size</div><div><b>1 million</b>Training games</div>
    </div>"""
