from mixengine import *
from engine import Engine
e=Engine()
d=MixerDSP()
model={'blackout':False,'tracks':{k:track(k,[11]) for k in ['MAIN','A','B']}}
main,a,b=model['tracks'].values()
for r,col in zip([main,a,b],['#002000','#ff0000','#0000ff']):
    r['cards'][0].update(color=col,amount=100,attack=1)
def render(t):
    return d.render(model,e,(0,0,0),200,1,t,0,tuple)
out=render(1)
assert out['A']==(200,25,0) and out['B']==(0,25,200)
a['mute']=True
assert render(2)['A']==(0,0,0)
a.update(mute=False,solo=True,inherit=False)
assert render(3)['B']==(0,0,0) and render(3)['A']==(200,0,0)
model['blackout']=True
assert not any(map(any,render(4).values()))
model['blackout']=False
a.update(solo=False,delay=150)
assert not any(render(5)['A']) and render(5.2)['A']==(200,0,0)
for k in range(len(FX)):
    a['cards']=[card(k)]
    for i in range(len(BLENDS)):
        a['cards'][0]['blend']=i
        assert all(0<=c<=200 for c in render(6+k+i*.01)['A'])
print('OK main, mute, solo, routing, delay, blackout, 15 cards, 5 blends')
