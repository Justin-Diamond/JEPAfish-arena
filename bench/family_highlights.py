import chess,chess.pgn,io,re,gzip,json,csv
from pathlib import Path
out=[]
for speed in [False,True]:
 pre='family-speed' if speed else 'family'
 matches=json.load(open(f'public/arena384/{pre}-field.json'))['matches']
 for row in [r for r in csv.DictReader(open(f'public/study-data/{pre}-opponents.csv')) if int(r['wins'])][:8]:
  mid=int(row['game_list'].split('=')[-1]);opp=row['opponent'];m=next(x for x in matches if x['id']==mid)
  dev=m['dev']=='JEPAfish 384 (1M)'
  assert dev or m['base']=='JEPAfish 384 (1M)'
  pick=[]
  for i in range(10):
   for r in json.load(gzip.open(f'public/arena384/{mid}-{i}.bin')):
    pgn=r['pgn'];n=r['gameNumber'];white=dev==(n%2==1)
    if ('[Result "'+('1-0' if white else '0-1')+'"]') not in pgn:continue
    raw=re.sub(r'\{[^}]*\}','',pgn)
    g=chess.pgn.read_game(io.StringIO(raw))
    assert not g.errors and g.headers['White' if white else 'Black'] in ['JEPAfish 384 (1M)','Tiny JEPAfish'],g.headers
    board=g.end().board()
    if not board.is_checkmate(): continue
    l=len(board.move_stack)
    seq=[board.pop() for i in range(min(7,l))][::-1]
    line=board.variation_san(seq)
    bonus=10*('=Q' in line)+5*(seq[-1].from_square>=0 and 'N' in line.split()[-1])+line.count('+')*4+line.count('x')-l/18
    for j in range(0,len(seq)-2,2):
     if seq[j].to_square==seq[j+1].to_square:bonus+=13
    pick.append((bonus,dict(test=mid,game=n,ply=board.ply(),opponent=opp,color='White' if white else 'Black',fen=board.fen(),move=seq[0].uci(),line=line,record=[int(row[k]) for k in ['wins','draws','losses']],elo=round(float(row['estimated_elo'])))))
  assert len(pick)==int(row['wins']),(mid,len(pick),row)
  v=max(pick,key=lambda p:p[0])[1];out.append(v);print(opp,mid,v['game'],v['line'],flush=True)
captions=[
('Two queens, one corner','Against the strongest opponent it beat at this clock, Black replaces the queen on c1 by promoting on d1. The new queen mates on a1.'),
('A rook clears the way','White trades the last rooks on g8. The c-pawn promotes with mate against the matched NNUE.'),
('Give the queen for a file','Black gives up the queen for a rook on e5. The d-pawn recaptures, opening the d-file for the rook. A new queen finishes on g1.'),
('The d-pawn takes its turn','White trades rooks with check and brings the queen to g6. The passed pawn needs just two more moves.'),
('A second queen on c1','Black promotes with check and offers a rook on h2. The new queen captures on f4 before returning to h2 for mate.'),
('Three arrivals on a8','The pawn promotes, Black takes the queen, and White recaptures with the rook. A queen block buys a single move.'),
('Open the h-file','Black draws the h-pawn away with g4. The rook reaches h1 once both pawns leave the file.'),
('A chase through the center','White trades bishops with check, captures on d5 and catches the king on c7 with a queen on b7.'),
('A rook for the back rank','Black offers the rook on b1 with check. The knight takes it and the queen enters on d1.'),
('Bring the knight to g5','White starts with a queen check. After the knight joins the attack, a pawn exchange opens g7 for the bishop.'),
('Promote with a capture','Black captures the queen on f1. After the rook recaptures, the e-pawn checks and promotes by taking that rook.'),
('Queen and king work together','Black accepts the rook on f4. The king steps to g3 to protect the queen’s mating square on f2.'),
('From h8 to h2','White promotes the h-pawn. The new queen checks on h2 and follows the king to h6 for mate.'),
('A check before the attack','Black retreats to h8 after the bishop check, then the queen strikes on h2 and f2.'),
('A queen offered on h3','Black gives two pieces in succession. The bishop takes the queen on h3, and the rook lands on h2.'),
('Two lines to the king','White checks on a6 with the bishop. The rook takes over on the d-file and captures the blocking bishop on c8.')]
for v,(title,note) in zip(out,captions,strict=True):
 v.update(title=title,note=note)
for filename,games in [('best-games-long',out[:8]),('best-games',out[8:])]:
 Path(filename+'.json').write_text(json.dumps(games,ensure_ascii=False,indent=2)+'\n')
