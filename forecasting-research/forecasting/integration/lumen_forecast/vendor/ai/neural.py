"""Compact LSTM and Transformer with a direct 672-step decoder."""
import copy
import numpy as np
import torch
from torch import nn

class Network(nn.Module):
    def __init__(self, family, config, stations):
        super().__init__()
        width=config['width']
        self.family=family
        self.embed=nn.Linear(20,width)
        self.station=nn.Embedding(stations,8)
        self.position=nn.Parameter(torch.zeros(1,config['context']//8,width))
        if family=='lstm':
            self.encoder=nn.LSTM(width,width,config['layers'],batch_first=True,
                                 dropout=config['dropout'] if config['layers']>1 else 0)
        else:
            layer=nn.TransformerEncoderLayer(width,4,2*width,config['dropout'],
                                             batch_first=True,norm_first=True)
            self.encoder=nn.TransformerEncoder(layer,config['layers'],enable_nested_tensor=False)
        self.level=nn.Linear(width+8,672)
        self.calendar=nn.Sequential(nn.Linear(11,16),nn.GELU(),nn.Linear(16,1))
        self.dropout=nn.Dropout(config['dropout'])
        self.register_buffer('lead',torch.linspace(1/672,1,672)[None,:,None])

    def forward(self, history, calendar, template, station):
        x=self.embed(history)+self.position
        x=self.encoder(x)
        if self.family=='lstm':
            x=x[0]
        context=self.dropout(torch.cat((x[:,-1],self.station(station)),dim=1))
        return template+self.level(context)+self.calendar(torch.cat((calendar,self.lead.expand(len(x),-1,-1)),dim=-1)).squeeze(-1)

def batch(f,o,s,context,device):
    return [torch.as_tensor(x,device=device) for x in (*f.neural(o,s,context),s.astype('int64'))]

def fit(f,family,config,training,validation,seed,device):
    torch.set_num_threads(2)
    torch.manual_seed(seed)
    rng=np.random.default_rng(seed)
    model=Network(family,config,f.raw.shape[1]).to(device)
    optimizer=torch.optim.AdamW(model.parameters(),lr=config['lr'],weight_decay=.001)
    best=float('inf')
    logs=[]
    patience=0
    def epoch(pairs,training_mode):
        o,s=pairs
        order=rng.permutation(len(o)) if training_mode else np.arange(len(o))
        model.train(training_mode)
        total=count=0
        for start in range(0,len(order),config['batch']):
            take=order[start:start+config['batch']]
            a,b=o[take],s[take]
            idx=a[:,None]+np.arange(1,673)
            good=torch.as_tensor(f.good[idx,b[:,None]],device=device)
            if not good.any():
                continue
            actual=torch.as_tensor(f.values[idx,b[:,None]],device=device)
            with torch.set_grad_enabled(training_mode):
                pred=model(*batch(f,a,b,config['context'],device))
                loss=(pred[good]-actual[good]).abs().mean()
                if training_mode:
                    optimizer.zero_grad()
                    loss.backward()
                    nn.utils.clip_grad_norm_(model.parameters(),1.)
                    optimizer.step()
            n=int(good.sum())
            count+=n
            total+=loss.item()*n
        if not count:
            raise ValueError('No observed neural training or validation targets')
        return total/count
    for _ in range(config['epochs']):
        train_loss=epoch(training,True)
        val_loss=epoch(validation,False) if validation is not None else None
        logs.append(dict(training_loss=train_loss,validation_loss=val_loss))
        if val_loss is None or val_loss<best-1e-5:
            best=val_loss if val_loss is not None else train_loss
            best_epoch=len(logs)
            state={k:v.detach().cpu().clone() for k,v in model.state_dict().items()}
            patience=0
        else:
            patience+=1
            if patience>=2:
                break
    model.load_state_dict(state)
    return model.eval(),logs,best_epoch

@torch.no_grad()
def predict(model,f,o,s,context,device):
    return np.concatenate([model(*batch(f,o[i:i+128],s[i:i+128],context,device)).cpu().numpy()
                           for i in range(0,len(o),128)])

