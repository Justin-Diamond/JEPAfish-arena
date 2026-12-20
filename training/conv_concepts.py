"""JEPA and eight concept labels only. No game results or scalar evaluation targets."""
from copy import deepcopy
import hashlib
import json
import time
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F

from conv_pilot import DEVICE, OUT, SEED, BATCH, encoder, batches, board, save

NAMES = ["Material", "Space", "Activity", "King safety"]
# In pawns for a one-unit change in each normalized side difference.
# These fixed choices are not fitted to evaluations or to games won.
COEFS = [40.,1.,2.,1.]
EPOCHS = 4


def concepts(start,stop):
    xx, yy, ii = [], [], []
    offset=0
    for k in range(start,stop):
        with np.load(f"data/shard{k:03}.npz") as d:
            x, y, valid = d['x'], d['y'][:,1:10], d['valid']
        black = y[:,8].astype(bool)
        x[black]=np.where(x[black]==768,768,((x[black]+384)%768)^56)
        labels=y[:,:8].reshape(-1,4,2).copy()
        labels[black]=labels[black,:,::-1]
        xx.append(x[:,None])
        yy.append(labels)
        ii.append(valid+offset)
        offset+=len(x)
    return [torch.from_numpy(np.concatenate(x)).to(DEVICE) for x in (xx,yy,ii)]


def concept_loss(pred,y):
    # Emphasize material differences. All eight targets are computed by rules.
    d=pred.view(-1,4,2)-y
    m=d[:,0,:]
    return 12*m.square().mean()+48*(m[:,0]-m[:,1]).square().mean()+d[:,1:,:].square().mean()


@torch.no_grad()
def export(enc,step,head,valid,metrics):
    enc.eval()
    # The training kernels use reduced precision on CUDA. Compare the two
    # algebraically equivalent readouts at full precision before quantizing.
    torch.set_float32_matmul_precision('highest')
    step.double()
    head.double()
    x,y,ids=valid
    # The linear future transformation acts channel-wise at every square.
    # Fold it into the concept readouts exactly. The bundled heads preserve
    # every prediction before folding the fixed concept weights into one scalar.
    w=head.weight.view(8,16,64)
    b=head.bias
    wf=torch.einsum('ocs,ci->ois',w,step.weight[:,:,0,0])
    bf=b+torch.einsum('ocs,c->o',w,step.bias)
    scales=torch.tensor([40,100,100,100],device=DEVICE)
    gain=torch.tensor(COEFS,device=DEVICE,dtype=torch.float64)[:,None]*torch.tensor([1.,-1.],device=DEVICE)
    results=[]
    peak=0
    for i in ids.split(BATCH):
        z=enc(board(x[i])).double()
        p=head(z.flatten(1)).view(-1,4,2)
        f=head(step(z).flatten(1)).view(-1,4,2)
        folded=F.linear(z.flatten(1),wf.flatten(1),bf).view_as(f)
        peak=max(peak,(folded-f).abs().max().item())
        assert peak<1.e-8,peak
        results.append(torch.stack([(p-y[i]).abs(),(f-y[i+4]).abs(),(p-y[i+4]).abs()]))
    metrics["peak_fold_error"]=peak
    errors=torch.cat(results,dim=1).mean((1,3))*scales
    for key,a in zip(('current_mae','forecast_mae','persistence_mae'),errors):
        metrics[key]=dict(zip(NAMES,a.tolist()))
    for name,ww,bb in [('concept',w,b),('future',wf,bf)]:
        h=nn.Linear(1024,1).to(DEVICE)
        h.weight.copy_(gain.flatten() @ ww.flatten(1))
        h.bias.copy_(gain.flatten() @ bb)
        metrics[name+'_sha256']=save(name,enc,h)
    np.savez(OUT/'concept-heads.npz',now=w.cpu().numpy(),bias=b.cpu().numpy(),
             future=wf.cpu().numpy(),future_bias=bf.cpu().numpy(),coefficients=COEFS)
    metrics['heads_sha256']=hashlib.sha256((OUT/'concept-heads.npz').read_bytes()).hexdigest()
    (OUT/'concepts.json').write_text(json.dumps(metrics,indent=2)+'\n',encoding='utf8')
    print(metrics,flush=True)


def main():
    began=time.monotonic()
    OUT.mkdir(exist_ok=True,parents=True)
    torch.manual_seed(SEED)
    x,y,ids=concepts(4,100)
    valid=concepts(0,4)
    model=encoder()
    target=deepcopy(model).requires_grad_(False)
    step=nn.Conv2d(16,16,1).to(DEVICE)
    head=nn.Linear(1024,8).to(DEVICE)
    with torch.no_grad():
        step.weight.copy_(torch.eye(16,device=DEVICE).view(16,16,1,1))
        step.bias.zero_()
        head.weight.mul_(.01)
        head.bias.zero_()
    opt=torch.optim.AdamW([{'params':model.parameters()},{'params':step.parameters()},
                            {'params':head.parameters()}],weight_decay=.001)
    stats=dict(games=48000,positions=len(ids),epochs=EPOCHS,seed=SEED,horizon=4,
               normalized_weights_pawns=dict(zip(NAMES,COEFS)),validation_games=2000,
               validation_positions=len(valid[2]),labels=NAMES,history=[])
    print(stats,flush=True)
    for epoch in range(EPOCHS):
        total=torch.zeros(3,device=DEVICE)
        for group,base in zip(opt.param_groups,(.003,.001,.00045)):
            group["lr"]=base*(1,.6,.25,.08)[epoch]
        for i in batches(ids,epoch):
            z=model(board(x[i]))
            predicted=step(z)
            target_z=target(board(x[i+4]))
            now=concept_loss(head(z.flatten(1)),y[i])
            future=concept_loss(head(predicted.flatten(1)),y[i+4])
            temporal=F.mse_loss(predicted,target_z)
            loss=now+.25*future+.15*temporal
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            with torch.no_grad():
                for t,p in zip(target.parameters(),model.parameters()):
                    t.lerp_(p,.02)
                total+=len(i)*torch.stack((now,future,temporal))
        stats['history'].append((total/len(ids)).tolist())
        print("Epoch",epoch+1,stats['history'][-1],round(time.monotonic()-began,2),flush=True)
    torch.save((model.state_dict(),step.state_dict(),head.state_dict(),stats),
               'runs/conv-pilot/concept-checkpoint.pt')
    export(model,step,head,valid,stats)


if __name__=="__main__":
    main()
