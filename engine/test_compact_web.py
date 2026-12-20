"""Check both browser players against the UCI binaries and Searchless game archive."""
import gzip
from io import StringIO
from itertools import islice
import json

import chess
import chess.engine
import chess.pgn

import classical384
import searchless384
from build_compact_web import DEST, WEB, worker
from test_engine import CASES
from test_web384 import BUDGET, call, positions


def play(name, inputs):
    return call(inputs, "opponents/compact/worker.js?model="+name)


def parity(name, exe):
    greedy = name == 'searchless'
    boards = [chess.Board(fen) for fen in CASES] + list(islice(positions(), 64))
    replies = play(name, [
        dict(type=operation, fen=board.fen(), moves=[m.uci() for m in board.move_stack], nodes=BUDGET)
        for board in boards for operation in ('evaluate', 'go')
    ])
    engine = chess.engine.SimpleEngine.popen_uci(str(exe))
    try:
        if greedy:
            engine.configure({'Model':str(searchless384.MODEL), 'Mode':'greedy'})
        for i, board in enumerate(boards):
            static, reply = replies[2*i:2*i+2]
            assert static['type']=='evaluation' and not static['info']['terminal'], static
            assert reply['type']=='bestmove' and board.parse_uci(reply['move']) in board.legal_moves, reply
            web = reply['info']
            native = engine.play(board, chess.engine.Limit(nodes=BUDGET), game=object(), info=chess.engine.INFO_ALL)
            meta = json.loads(native.info['string'].removeprefix('jepa '))
            assert reply['move']==native.move.uci(), (i,board.fen(),reply,native)
            assert web['pv']==[move.uci() for move in native.info['pv']]
            if 'score' in native.info:
                score = native.info['score'].pov(board.turn)
                assert (web['score'],web['mate'])==(score.score(),score.mate())
            else:
                # Quiescence can consume the entire budget before depth one.
                assert not greedy and web['depth']==0 and web['score'] is web['mate'] is None
            assert all(web[k]==native.info[k] for k in ('nodes','depth','seldepth'))
            assert web['predictions']==0 and web['timeMs']>=0
            assert all(web[k]==v for k,v in meta.items()), (i,web,meta)
            assert all(web[k]==v for k,v in static['info'].items() if k!='terminal')
            if greedy:
                assert web['mode']=='greedy' and web['candidates']==board.legal_moves.count()
                assert web['nodes']==web['depth']==0 and web['pv']==[reply['move']]
                assert web['chosen']['move']==reply['move'] and 'forecast' not in web
            else:
                assert web['mode']=='classical' and web['windowCp']==40 and 0<web['nodes']<=BUDGET
                assert web['rulesCp']==classical384.score(board)
                assert not {'current','blendCp','forecast'} & web.keys()
    finally:
        engine.quit()
    bad = [dict(type='go', moves=['e2e5']), dict(type='go', fen='not a position'),
           dict(type='go', moves=['e2e4'], fen=chess.STARTING_FEN),
           dict(type='go', moves=['g1f3','g8f6','f3g1','f6g8']*2),
           dict(type='go', moves=['f2f3','e7e5','g2g4','d8h4'])]
    assert all(row['type']=='error' for row in play(name,bad))
    print(name,len(boards),'native selections, scores, PV and telemetry matched. Invalid and terminal positions rejected.')


def replay_searchless():
    # Unlike a clock-limited search, the greedy policy is deterministic and
    # must reproduce the actual decisions recorded in the whole direct match.
    probes = []
    for index in range(10):
        batch = WEB / 'arena384' / f'712-{index}.bin'
        for record in json.loads(gzip.decompress(batch.read_bytes())):
            game = chess.pgn.read_game(StringIO(record['pgn']))
            assert not game.errors
            side = chess.WHITE if game.headers['White']=='Searchless JEPAfish' else chess.BLACK
            assert game.headers['White' if side else 'Black']=='Searchless JEPAfish'
            board = game.board()
            for node in game.mainline():
                if board.turn==side and (getattr(node,'comments',()) or getattr(node,'comment','')):
                    probes.append((board.fen(),node.move.uci()))
                board.push(node.move)
    replies = play('searchless',[dict(type='go', fen=fen, ms=20) for fen,_ in probes])
    assert len(replies)==len(probes)>100
    for reply,(fen,move) in zip(replies,probes):
        assert reply['move']==move, (fen,move,reply)
    print(len(probes),'decisions reproduced across all 100 games of OpenBench test 712.')


if __name__=='__main__':
    assert (DEST/'worker.js').read_text(encoding='utf8') == worker()
    assert (WEB/'engine/JEPAfish-384.nnue').read_bytes()==searchless384.MODEL.read_bytes()
    parity('classical', classical384.EXE)
    parity('searchless', searchless384.EXE)
    replay_searchless()
