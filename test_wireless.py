"""Local verification without opening the real audio or BLE interfaces."""
import numpy as np
from engine import Listener, Engine, PALETTE, BLOCK
from stream import corrected
from types import SimpleNamespace
for i,seed in enumerate(Listener.seeds):
    model=Listener()
    model.history.extend([seed.copy() for _ in range(120)])
    for n,item in enumerate(model.history):
        item[1]/=3
        item[3]/=2.4
        item[5]=.1*(1+(-1)**n*seed[5])
    assert model.choose()==model.labels[i]
    assert np.isfinite(model.centers).all()
for m in range(16):
    e=Engine()
    for j in range(320):
        x=np.random.default_rng(j).normal(0,.01,(BLOCK,2))
        rgb=e.step(x,m,180,1,1.2,1.35,PALETTE)
        assert all(0<=c<=180 for c in corrected(rgb))
    assert m==11 or len(e.listener.history)==150
print("6 profiles, 16 modes, calibrated bounds: OK")
