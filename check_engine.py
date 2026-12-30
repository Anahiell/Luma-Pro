from engine import *
zero = np.zeros((BLOCK,2))
for i,hz in enumerate([55,125,290,700,1600,4200,9000]):
    e = Engine()
    for j in range(60):
        x = .1*np.sin(2*np.pi*hz*(np.arange(BLOCK)+j*BLOCK)/RATE)
        rgb = e.step(np.column_stack((x,-x)),2,200,1,1.2,1.35,PALETTE)
        if j==0:
            assert max(rgb)<6
    assert e.peak.argmax()==i
    assert max(rgb)>50
    for j in range(130):
        old = rgb
        rgb = e.step(zero,2,200,1,1.2,1.35,PALETTE)
        assert all(a<=b for a,b in zip(rgb,old))
        if j==50:
            assert max(rgb)>0
    assert packet(rgb)==b"0,0,0\n"
for mode in [0,1,2,3,4,5,6,7,8,9,10,12,13,14,15]:
    e=Engine()
    hits=[]
    for j in range(240):
        t=np.arange(BLOCK)+j*BLOCK
        x=.1*np.sin(2*np.pi*90*t/RATE) if j%48<12 else t*0.
        rgb=e.step(np.column_stack((x,x)),mode,200,1,1.2,1.35,PALETTE)
        assert 0<=min(rgb)<=max(rgb)<=200
        if e.beat:
            hits.append(j)
    assert len(hits)==5,hits
    assert 115<=e.bpm<=120,e.bpm
assert packet((12,3,200))==b'12,3,200\n'
print("OK: 7 bands, fade, 15 dynamic modes, beats, serial")

e=Engine()
for _ in range(150):
    rgb=e.step(None,11,200,1,1.2,1.35,PALETTE)
assert rgb[0]==200
print('Static OK')

for mode in range(16):
    e=Engine()
    for j in range(140):
        x=.08*np.sin(2*np.pi*90*(np.arange(BLOCK)+j*BLOCK)/RATE)
        rgb=e.step(np.column_stack((x,x)),mode,160,1,1.2,1.35,PALETTE,[100,125,155,100,130,135,380]+[0]*7)
    if mode!=11:
        assert max(rgb)==0,(mode,rgb)
        assert e.bpm==135
print('Manual tempo and muted bands OK')
