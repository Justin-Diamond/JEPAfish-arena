"""Inspect 10 named features per side on current positions. Run with --fen, --html or --verify."""
import argparse
from base64 import b64encode
from html import escape
import json
from pathlib import Path
import sys

import chess
import chess.svg
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"training"))
from prepare import encode

MODEL=ROOT/"models/named/named10.nnue"
DEFAULT_HTML=ROOT/"runs/single/Ten.html"
NAMES=("Material","Space","Activity","King safety","Doubled pawns","Isolated pawns",
       "Passed pawns","Exposed pieces","Bishop pair","Rook access")
SLOTS=[256,257,258,259,250,251,252,253,254,255]
SCALES=np.array([40,100,100,100,8,8,8,16,1,2])
RULES=("Pawns, knights, bishops, rooks and queens count as 1, 3, 3, 5 and 9 pawns.",
       "Share of the opposing half under attack, scaled to 100.",
       "Sum of attacked destinations outside friendly occupancy for knights, bishops, rooks and queens. Capped at 48 and scaled to 100.",
       "65 plus 11 per neighboring friendly pawn, minus 16 per attacked square on or around the king. Limited to 0–100.",
       "Extra pawns on each file beyond its first pawn.",
       "Pawns with no friendly pawn on either neighboring file.",
       "Pawns with no enemy pawn ahead on their file or either neighboring file.",
       "Pieces other than the king attacked by the opponent and undefended.",
       "One for two or more bishops, zero otherwise. The model value is a continuous estimate.",
       "Each rook scores 1 on an open file or ½ on a file with only enemy pawns. The sum is capped at 2.")


def extra(b,c):
    own=b.pieces(chess.PAWN,c)
    enemy=b.pieces(chess.PAWN,not c)
    files=[chess.square_file(s) for s in own]
    opp=[chess.square_file(s) for s in enemy]
    isolated=sum(f-1 not in files and f+1 not in files for f in files)
    passed=sum(not any(abs((s%8)-(e%8))<=1 and ((e//8>s//8) if c else (e//8<s//8))
                       for e in enemy) for s in own)
    exposed=sum(b.is_attacked_by(not c,s) and not b.is_attacked_by(c,s)
                for s in chess.scan_forward(b.occupied_co[c]&~b.kings))
    access=sum(.5 if s%8 in opp else 1 for s in b.pieces(chess.ROOK,c) if s%8 not in files)
    return [len(files)-len(set(files)),isolated,passed,exposed,int(len(b.pieces(chess.BISHOP,c))>=2),min(2,access)]


def inspect(b):
    if not b.is_valid():
        raise ValueError(f"Invalid position ({b.status()})")
    w=np.fromfile(MODEL,dtype="<f4")
    assert w.size==204629 and np.isfinite(w).all()
    features,bias,head,offset=np.split(w,[768*260,769*260,769*260+9*520])
    ids,base=encode(b)
    white=np.array([i for i in ids if i<768])
    ids=np.stack([white,((white+384)%768)^56])
    z=np.clip(features.reshape(768,260)[ids].sum(axis=1,dtype=np.float64)+bias,0,1)
    predictions=z[:,SLOTS]*SCALES
    actual=np.column_stack([np.array(base).reshape(4,2).T*SCALES[:4],
                            np.array([extra(b,c) for c in (True,False)])])
    side=1 if b.turn else -1
    out=head.reshape(9,520)@z[::side].flatten()+offset
    np.testing.assert_allclose(out[1:].reshape(4,2).T[::side]*SCALES[:4],predictions[:,:4])
    return predictions,actual


def contribution(b):
    """Exact additive decomposition of just the neural score on the straight feature path."""
    w=np.fromfile(MODEL,dtype="<f4").astype(float)
    table,bias,head,offset=np.split(w,[768*260,769*260,769*260+9*520])
    white=np.array([i for i in encode(b)[0] if i<768])
    king=white//64%6==5
    assert king.sum()==2
    side=1 if b.turn else -1
    ids=np.stack([white,((white+384)%768)^56],axis=1)[:,::side]
    pieces=table.reshape(768,260)[ids].reshape(len(ids),520)
    # Hold both kings fixed while turning the other inputs on together.
    base=np.tile(bias,2)+pieces[king].sum(0)
    delta=pieces[~king].sum(0)
    lo=np.clip(base,0,1)
    hi=np.clip(base+delta,0,1)
    # Fraction of the integration path on which the clipped channel is active.
    gate=np.divide(hi-lo,delta,out=((base>0)&(base<1)).astype(float),where=delta!=0)
    row=side*100*head[:520]
    ref=float(lo@row+side*100*offset[0])
    full=float(np.clip(np.tile(bias,2)+pieces.sum(0),0,1)@row+side*100*offset[0])
    parts={int(s%64):float(v) for s,v in zip(white[~king],pieces[~king]@(row*gate))}
    assert abs(ref+sum(parts.values())-full)<1e-7
    return ref,parts,full


def piece_panel(b):
    ref,parts,full=contribution(b)
    limit=max([100]+[abs(v) for v in parts.values()])
    rows=[]
    for color in (True,False):
        entries=[]
        for s in sorted(parts,key=lambda s:(-b.piece_type_at(s),s)):
            if b.color_at(s)!=color:
                continue
            cp=parts[s]
            name=chess.piece_name(b.piece_type_at(s)).title()
            entries.append(f'<div class="part"><span>{name} <b>{chess.square_name(s)}</b></span>'
                f'<i><em style="width:{100*abs(cp)/limit:.2f}%;background:{"#a2deca" if cp>=0 else "#e9a389"}"></em></i>'
                f'<span>{cp:+.1f}</span></div>')
        rows.append('<div><h3>'+('White' if color else 'Black')+' pieces</h3>'+(''.join(entries) or 'King only')+'</div>')
    return f"""<div class="account"><strong>Neural evaluation {full:+.1f} cp</strong>
    <p>Kings and bias {ref:+.1f} &nbsp;·&nbsp; Remaining pieces {sum(parts.values()):+.1f}</p>
    <div class="columns">{''.join(rows)}</div>
    <p>Positive values favor White. Bars show absolute size. Individual numbers are rounded.</p></div>"""


def examples():
    yield "Initial position",chess.Board()
    b=chess.Board()
    for m in "e4 e5 Nf3 Nc6 Bb5 a6 Bxc6 dxc6 O-O f6 d4 exd4 Nxd4".split(): b.push_san(m)
    yield "Exchange variation",b
    yield "Opposite wings",chess.Board("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1")
    yield "Rook ending",chess.Board("8/4k3/1p6/2P5/5P2/7r/1R4K1/8 b - - 0 44")
    yield "Promotion threat",chess.Board("1r2k3/P7/8/8/8/8/8/4K3 w - - 0 1")


def verify():
    import torch
    from named10 import labels
    sys.path.insert(0,str(ROOT/"engine"))
    from test_policy import run
    from test_drift import boards
    sample=[b for _,b in examples()]+boards()
    ids=np.array([encode(b)[0] for b in sample])
    both=np.stack([ids,np.where(ids==768,768,((ids+384)%768)^56)],axis=1)
    reference=labels(torch.from_numpy(both)).numpy().reshape(-1,6,2).transpose(0,2,1)*SCALES[4:]
    for i,(b,_,r,_) in enumerate(run(MODEL,"tuned",sample,"go nodes 1200",ROOT/"engine/jepa-520.exe")):
        contribution(b)
        pred,actual=inspect(b)
        np.testing.assert_allclose(actual[:,4:],reference[i])
        np.testing.assert_allclose(pred[:,:4].T,r["current"],atol=.051)
    print(f"Verified all six extra labels and all four native outputs on {len(sample)} positions.")


def page(items,path):
    frames=[]
    for title,b in items:
        p,a=inspect(b)
        cells=[]
        for j,name in enumerate(NAMES):
            cells.append(f'<tr><th>{name}{" †" if j in (4,7) else ""}</th>'+''.join(
                f'<td>{p[i,j]:.2f}</td><td>{a[i,j]:.2f}</td><td>{p[i,j]-a[i,j]:+.2f}</td>'
                for i in (0,1))+'</tr>')
        svg=chess.svg.board(b,size=440,colors={"square light":"#f5dfbb","square dark":"#b38b60"})
        board=b64encode(svg.encode()).decode()
        frames.append(f"""<section hidden><aside><img src="data:image/svg+xml;base64,{board}" alt="{escape(title)}">
        <p>{'White' if b.turn else 'Black'} to move</p><code>{escape(b.fen())}</code></aside>
        <article><table class="concepts"><thead><tr><th>Position</th><th colspan="3">White</th><th colspan="3">Black</th></tr>
        <tr><th>Concept</th>{'<th>Model</th><th>Rule</th><th>Δ</th>'*2}</tr></thead>
        <tbody>{''.join(cells)}</tbody></table>{piece_panel(b)}</article></section>""")
    logo=b64encode((ROOT/"public/jepafish.png").read_bytes()).decode()
    options=''.join(f'<option>{escape(t)}</option>' for t,_ in items)
    rules=''.join(f'<p><strong>{n}</strong> · {r}</p>' for n,r in zip(NAMES,RULES))
    body="""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>JEPAfish Arena · Ten concepts</title>
    <style>
    *{box-sizing:border-box}body{font:15px/1.5 system-ui;background:#141311;color:#faf4e9;margin:24px auto;width:min(1140px,95vw);font-variant-numeric:tabular-nums}
    header{display:flex;align-items:center;gap:15px;flex-wrap:wrap}header img{width:64px}h1{font-size:26px;margin:0}
    header small,summary,strong{color:#f2c385}small{letter-spacing:.13em;font-weight:650}
    select{background:#29261f;color:#fff3d7;border:1px solid #8e724b;border-radius:8px;font:inherit;padding:10px;margin-left:auto}
    section:not([hidden]){display:grid;grid-template-columns:38% 1fr;gap:20px;margin:24px 0}
    aside img{display:block;width:100%;border-radius:8px}code{overflow-wrap:anywhere;font-size:12px;color:#bcb4ab}
    article{overflow-x:auto}table{width:100%;background:#201e1a;border-radius:10px;border-collapse:collapse}
    td,th{padding:10px 8px;text-align:right;border-bottom:1px solid #3b352f;white-space:nowrap}
    th:first-child{text-align:left}thead th{font-size:13px;color:#f2c385}thead tr:first-child th[colspan]{text-align:center}
    td:nth-child(3n+2){color:#97dfbf;font-weight:650}td:nth-child(3n+1){color:#b4ada4}
    td:nth-child(3n+2),thead tr:first-child th[colspan]{border-left:1px solid #4d453c}
    tbody tr:nth-child(5){border-top:2px solid #876c49}tbody tr:hover{background:#332d25}
    summary{cursor:pointer}p{color:#cec6b8}details{padding:14px 18px;background:#211f1b;border-radius:9px}
    button{font:inherit;font-weight:600;padding:8px 16px;background:none;color:#f2c385;border:1px solid #655239;cursor:pointer;border-radius:9px}
    button[aria-pressed=true]{background:#f2c385;color:#241b10}
    body:not(.piece) .account,body:not(.piece) .how,body.piece .concepts{display:none}
    .columns{display:grid;grid-template-columns:1fr 1fr;gap:20px}
    .part{display:grid;grid-template-columns:90px 1fr 60px;gap:4px;align-items:center;font-size:14px;padding:4px 0;border-bottom:1px solid #37332c}
    .part b{color:#eabb7b}.part i,.part em{display:block;height:5px;background:#39352e;border-radius:9px}.part span:last-child{text-align:right}
    .account{padding:14px;border-radius:10px;background:#201e1a}.account strong{font-size:20px}.account p{margin:5px 0 9px;font-size:14px}h3{margin:7px 0}
    @media(max-width:560px){.columns{grid-template-columns:1fr}}
    @media(max-width:910px){section:not([hidden]){grid-template-columns:1fr}aside{max-width:420px;margin:auto}select{margin-left:0}td,th{padding:7px;font-size:13px}}
    </style>"""
    body+=f"""<header><img src="data:image/png;base64,{logo}" alt=""><div><small>JEPAFISH ARENA · 520 ACTIVATIONS</small>
    <h1>Position inspector</h1></div><select aria-label="Position">{options}</select></header>
    <button aria-pressed="true">Ten concepts</button> <button aria-pressed="false">Piece contributions</button>
    <p class="concepts">Each named neuron estimates a feature of the current position. Δ shows the model estimate minus the deterministic rule.
    These numbers use each feature’s own scale. They are separate from the total evaluation in centipawns. † The doubled-pawn and exposed-piece neurons almost always return zero. Use their rule readings.</p>
    <p class="how">These are shares of the current neural score before rules and search. A piece’s share depends on the whole board. It is neither a trade price nor a forecast.</p>
    {''.join(frames)}<details class="how"><summary>How the pieces add up</summary><p>We keep the kings, the side to move and the biases fixed. We turn on all other piece inputs together from zero to full strength. Each input receives its contribution through each neuron for the fraction of that path in which the neuron is active. We then sum those contributions with the value weights. This shares nonlinear effects using one particular reference and path. The intermediate inputs are mathematical quantities, not playable positions. The method uses the trained weights directly without a separate piece-value model.</p></details><details class="concepts"><summary>How the ten rules work</summary>{rules}</details>"""
    body+="""<script>const buttons=document.querySelectorAll("button");buttons.forEach((b,j)=>b.onclick=()=>{document.body.classList.toggle("piece",j===1);buttons.forEach((t,i)=>t.setAttribute("aria-pressed",String(j===i)))});const s=document.querySelector('select');s.onchange=()=>document.querySelectorAll('section').forEach((e,i)=>e.hidden=i!==s.selectedIndex);s.onchange()</script></html>"""
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(body,encoding="utf8")
    print(path)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fen",help="A quoted FEN. Combined with --html this adds a custom board.")
    parser.add_argument("--html",type=Path,nargs="?",const=DEFAULT_HTML)
    parser.add_argument("--verify",action="store_true")
    args=parser.parse_args()
    if args.verify: verify()
    if args.fen or not (args.html or args.verify):
        board=chess.Board(args.fen or chess.STARTING_FEN)
        p,a=inspect(board)
        print("Concept                White      Rule      Black      Rule")
        for j,n in enumerate(NAMES):
            print(f"{n:<20} {p[0,j]:8.3f} {a[0,j]:9.3f} {p[1,j]:10.3f} {a[1,j]:9.3f}")
        ref,parts,full=contribution(board)
        print(f"White neural cp {full:+.2f} = kings and bias {ref:+.2f} plus the following pieces")
        for s,v in parts.items(): print(board.piece_at(s).symbol(),chess.square_name(s),f"{v:+.2f}")
    if args.html:
        page(([("Your position",board)] if args.fen else [])+list(examples()),args.html)
