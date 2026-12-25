"""Four-arm comparison. Run from the directory containing data/shard*.npz.

The 48k pilot uses the original 2,000 validation games and the next 48,000
training games. --million requires all 20 original training block hashes.
"""
import argparse
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import torch
import million
from dozen_million import (ROOT, Corpus, Checkpoint, make, dataset, slots, fit,
    write, evaluate, save_bin, fingerprint, assess, DEVICE, BATCH, SEED)


def verify_validation(reference):
    for i,expected in enumerate(reference['validation_hashes']):
        raw=bytearray(Path(f'data/shard{i:03}.npz').read_bytes())
        # The original Windows NPZ marks the zip creator as DOS. A Linux
        # export differs in the OS field for each of the three array entries.
        offset=raw.rfind(b'PK\x05\x06')
        assert offset>0
        pos=int.from_bytes(raw[offset+16:offset+20],'little')
        for _ in range(3):
            assert raw[pos:pos+4]==b'PK\x01\x02'
            raw[pos+5]=0
            pos+=46+sum(int.from_bytes(raw[pos+j:pos+j+2],'little') for j in (28,30,32))
        assert hashlib.sha256(raw).hexdigest()==expected


class Pilot(Corpus):
    def __init__(self, folder):
        million.Blocks.__init__(self, Path.cwd(), stop=100, width=96)
        self.folder=folder
        folder.mkdir(parents=True,exist_ok=True)
        self.inputs=[fingerprint(x,y,i) for x,y,i,_ in self.groups]


class QuadraticReadout(torch.nn.Module):
    """One additional coefficient per pair, with no change to supervised targets."""
    def __init__(self,linear):
        super().__init__()
        self.linear=linear
        self.extra=torch.nn.Parameter(torch.zeros(256))

    @property
    def weight(self):
        # assess() extracts the linear coefficient for each labeled unit.
        return self.linear.weight

    def rows(self):
        return self.linear.rows()

    def forward(self,z):
        out=self.linear(z)
        own,other=z.split(256,dim=1)
        curve=(own.square()-other.square())@self.extra
        return torch.cat([out[:,:1]+curve[:,None],out[:,1:]],dim=1)


def train(folder,data,valid,width,predict,exact=False):
    folder.mkdir(parents=True,exist_ok=True)
    model,initial=make(width)
    if not predict:
        del model.predictor
    if exact:
        assert not predict and width==256
        model.head=QuadraticReadout(model.head)
    model.to(DEVICE)
    parameters=sum(p.numel() for p in model.parameters())
    assert parameters==771*width+1+(49600 if predict else 256 if exact else 0)
    data.totals={}
    data.fresh=data.reused=0
    data.active=None
    config=dict(size=width*2,epochs=10,batch=BATCH,seed=SEED,train_hashes=data.inputs,
                initial_sha256=initial,device=DEVICE,predict=predict,parameters=parameters,
                games=(data.description['end_exclusive']-4)*500,positions=data.count,
                validation_positions=len(valid[2]),labels_per_side=12)
    if exact:
        config['quadratic_pair_weights']=256
    path=folder/'config.json'
    if path.exists():
        assert json.loads(path.read_text())==config
    write(path,config)
    if (folder/'results.json').exists():
        return
    checkpoints=sorted(folder.glob('epoch-*.pt'))
    cp=Checkpoint(folder,data,config,checkpoints[-1] if checkpoints else None)
    args=SimpleNamespace(batch=BATCH,weight=4. if predict else 0.,best=True,match_jepa_rng=True,
                         extra_full=True,extra_targets=data,epoch_checkpoint=cp)
    mode='jepa' if predict else 'baseline'
    selected=fit(model,data,valid,mode,args,10)
    torch.set_float32_matmul_precision('highest')
    metrics=evaluate(model,valid,predict)
    terms=assess(model,valid,data.baseline(),slots(width))
    assert len(terms)==12
    if exact:
        for term in terms.values():
            own,other=term['indices']
            assert other==own+width
            c=float(model.head.extra[own].detach().double())*100
            term['linear_cp']=term.pop('cp_per_activation')
            term['quadratic_cp']=[c,-c]
    save_bin(folder/'eval.nnue', [*model.encoder.parameters(),*model.head.rows()])
    if exact:
        assert model.head.extra.count_nonzero()==256
        save_bin(folder/'eval.curve',[model.head.extra])
    if predict:
        save_bin(folder/'eval.predictor',model.predictor.parameters())
    write(folder/'results.json',dict(**config,epoch=selected['selected_epoch'],metrics=metrics,terms=terms))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--million',action='store_true')
    parser.add_argument('--only-exact',action='store_true')
    opts=parser.parse_args()
    million.ROOT=Path.cwd()
    reference=json.loads((ROOT/'models/dozen-million/config.json').read_bytes())
    verify_validation(reference)
    valid=dataset(0,4)
    assert len(valid[2])==106199
    dest=Path('runs')/('budget-million' if opts.million else 'budget-48k')
    data=Corpus(Path.cwd(),dest/'labels',False) if opts.million else Pilot(dest/'labels')
    if opts.million:
        assert data.inputs==reference['train_hashes']
    train(dest/'equal',data,valid,256,False,True)
    if opts.only_exact:
        raise SystemExit
    for width,predict in [(256,False),(192,True),(192,False)]:
        train(dest/('jepa' if predict else f'nnue{width}'),data,valid,width,predict)
