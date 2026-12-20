"""Knight and queen labels. Each input contains the two relative board views."""
import torch
from extra_labels import _paths

RULES = {
    "knight_mobility": "Knight attacks outside friendly occupancy, summed over knights.",
    "knight_safe": "Knight mobility excluding squares attacked by enemy pawns.",
    "knight_center": "Sum of each knight's minimum distance to a board edge, 0 to 3.",
    "knight_outpost": "Knights on relative ranks 4 to 6 protected by a pawn with no enemy pawn ahead on either adjacent file.",
    "queen_mobility": "Queen attacks outside friendly occupancy, summed over queens.",
    "queen_safe": "Queen mobility excluding squares attacked by enemy pawns.",
    "queen_pressure": "Sum of queen attacks on the enemy king or its adjacent squares, including defended squares.",
    "queen_proximity": "Sum of 7 minus the king-move distance from each queen to the opposing king.",
}
SCALES=dict(zip(RULES, (16,16,6,2,27,27,9,6)))


def _block(x):
    ids = x.long().reshape(-1,32)
    sq = ids % 64
    board = torch.arange(64,device=x.device)
    bits = 1 << board
    occupied = ((1 << sq)*(ids < 768)).sum(1)
    friendly = ((1 << sq)*(ids < 384)).sum(1)
    attacked = (_paths(x.device)[ids] & occupied[:,None,None]) == 0
    pawn = (ids < 64)
    other = (ids >= 384) & (ids < 448)
    knight = (ids >= 64) & (ids < 128)
    queen = (ids >= 256) & (ids < 320)
    king = (sq*((ids>=704)&(ids<768))).sum(1)
    free = (friendly[:,None] & bits) == 0
    safe = free & ~(attacked & other[:,:,None]).any(1)
    ring = (_paths(x.device)[king+704] == 0) | (board==king[:,None])
    def count(mask, dest):
        return (attacked & mask[:,:,None] & dest[:,None,:]).sum((1,2))

    f,r = sq % 8, sq//8
    center = torch.minimum(torch.minimum(f,7-f),torch.minimum(r,7-r))
    support = (attacked & pawn[:,:,None]).any(1).gather(1,sq)
    challenge = (other[:,None,:] & ((f[:,:,None]-f[:,None,:]).abs()==1)
                 & (r[:,None,:]>r[:,:,None])).any(2)
    outpost = knight & support & ~challenge & (r>=3) & (r<=5)
    d = torch.maximum((king[:,None] % 8-f).abs(),(king[:,None]//8-r).abs())
    return torch.stack((count(knight,free),count(knight,safe),(center*knight).sum(1),outpost.sum(1),
                        count(queen,free),count(queen,safe),count(queen,ring),((7-d)*queen).sum(1)),1)


@torch.no_grad()
def candidates(x):
    """Normalized counts clipped at SCALES. Values shape (n,2), in supplied view order."""
    if x.ndim!=3 or tuple(x.shape[1:])!=(2,32):
        raise ValueError("Expected input of shape (n,2,32)")
    result=torch.empty((len(x),2,len(RULES)),device=x.device)
    scales=x.new_tensor(list(SCALES.values())).float()
    for batch,dest in zip(x.split(2048),result.split(2048)):
        dest.copy_((_block(batch).view(len(batch),2,-1)/scales).clamp_max(1))
    return dict(zip(RULES,result.unbind(2)))


def reference(b,color):
    """Independent raw counts for an absolute python-chess board."""
    import chess
    own=b.occupied_co[color]
    pawns=b.pieces(chess.PAWN,color)
    enemy=b.pieces(chess.PAWN,not color)
    unsafe=0
    for s in enemy: unsafe |= b.attacks_mask(s)
    knights=b.pieces(chess.KNIGHT,color)
    queens=b.pieces(chess.QUEEN,color)
    king=b.king(not color)
    ring=chess.BB_KING_ATTACKS[king] | chess.BB_SQUARES[king]
    def mobility(pieces, excluded):
        return sum((b.attacks_mask(s)&~excluded).bit_count() for s in pieces)
    def is_outpost(s):
        return 3<=(s//8 if color else 7-s//8)<=5 and any(s in b.attacks(t) for t in pawns) and not any(
            abs(s%8-t%8)==1 and (t//8-s//8)*(1 if color else -1)>0 for t in enemy)
    values=(mobility(knights,own),mobility(knights,own|unsafe),
            sum(min(s%8,7-s%8,s//8,7-s//8) for s in knights),sum(map(is_outpost,knights)),
            mobility(queens,own),mobility(queens,own|unsafe),
            sum((b.attacks_mask(s)&ring).bit_count() for s in queens),
            sum(7-chess.square_distance(s,king) for s in queens))
    return dict(zip(RULES,values))


def verify():
    import random
    import chess
    from train import DEVICE,relative_features
    from prepare import encode
    rng=random.Random(4187)
    samples=[chess.Board("4k3/8/3N4/2P5/8/8/1Q1Q4/3K4 b - - 0 1")]
    for _ in range(6):
        b=chess.Board()
        for _ in range(90):
            samples.append(b.copy(stack=False))
            if b.is_game_over(): break
            b.push(rng.choice(list(b.legal_moves)))
    x=torch.tensor([encode(b)[0] for b in samples],dtype=torch.int16)
    y=torch.zeros(len(x),10)
    y[:,9]=torch.tensor([int(not b.turn) for b in samples])
    x=relative_features(x,y,torch.arange(len(x)))[0]
    truth=[[reference(b,c) for c in (b.turn,not b.turn)] for b in samples]
    for device in sorted({"cpu",DEVICE}):
        for key, pred in candidates(x.to(device)).items():
            ref=torch.tensor([[r[key] for r in pair] for pair in truth])
            torch.testing.assert_close(pred.cpu(),(ref/SCALES[key]).clamp_max(1))
    return len(samples)


if __name__=="__main__":
    print("Verified",verify(),"positions")
