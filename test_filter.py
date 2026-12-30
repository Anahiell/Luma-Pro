from mixengine import *
from engine import Engine, BLOCK, PALETTE
import numpy as np
e=Engine()
d=MixerDSP()
a=track('A',[9,11])
a['cards'][0].update(low=100,high=200,solo=True,attack=1)
m=dict(tracks={'MAIN':track('MAIN',[]),'A':a},blackout=False)
def level(hz):
    for j in range(150):
        x=.25*np.sin(2*np.pi*hz*(np.arange(BLOCK)+j*BLOCK)/RATE)
        e.step(np.column_stack([x,x]),0,180,1,1,1,PALETTE)
        result=d.render(m,e,(0,0,0),180,1,e.time,0,tuple)
    return max(result['A'])
hi=level(150)
lo=level(3100)
print(hi,lo)
assert hi>50 and lo<10
a['cards'][0]['solo']=False
assert level(3100)>50
print('Filter + solo OK')
