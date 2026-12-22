"""Evidence for the main engine, derived from the verified field."""


def compact_rank(data, fish):
    main = data["standings"]["JEPAfish"]
    assert fish["parameters"] == 197633 and round(fish["mb"], 2) == 1.46
    assert data["games"]==17100 and data["clock"]["flags"]==0
    return f"""<div class="key-results" aria-label="JEPAfish results">
    <div><b>{main["estimate"]:,.0f}</b>Estimated Arena Elo</div><div><b>{fish["parameters"]:,}</b>Parameters</div>
    <div><b>{fish["mb"]:.2f} MB</b>Engine file size</div><div><b>1 million</b>Training games</div>
    </div>"""
