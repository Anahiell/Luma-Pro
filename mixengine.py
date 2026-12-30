from collections import deque
from uuid import uuid4
import math,colorsys
from engine import DT, RATE, N

FX=['Бас','Саббас','Бочка','Малый','Тарелки','Ритм','Гитара','Вокал','Тональность','Громкость','Акцент','Цвет','Перелив','Строб','Режим Studio']
SWATCH=['#ff486c','#fa6041','#ffbc47','#b38aff','#71dfff','#6af5be','#ee75df','#9d88ff','#7aaaff','#63e3e3','#ffc54a','#ff965c','#60aaff','#ff7676','#72f0bc']
BLENDS=['Сложить','Максимум','Поверх','Экран','Умножить']
def card(kind):
    return dict(id=uuid4().hex,kind=kind,color=SWATCH[kind],end=SWATCH[(kind+2)%len(FX)],
                gradient=False,solo=False,low=35,high=12000,mute=False,gain=100,amount=80,attack=22,release=180,blend=0)
def track(name,kinds):
    return dict(name=name,cards=[card(i) for i in kinds],mute=False,solo=False,inherit=True,
                level=100,delay=0,trim=[100]*3)

class WhiteDrop:
    def __init__(self):
        self.last=-100.
        self.above=False
        self.test=0
    def step(self,e,settings,now):
        enabled,amount,duration,threshold,cooldown,test=settings
        force=self.test!=test
        self.test=test
        score=0.
        if e.slow>.001 and e.gate>.7 and e.quiet==0:
            rise=max(0.,e.loud/e.slow-1)
            score=min(1.,.55*rise+.25*e.punch+.2*e.drums[0])
        above=score>=threshold/100
        if enabled and (force or (above and not self.above and e.time>2)) and now-self.last>=cooldown:
            self.last=now
        self.above=above
        u=(now-self.last)*1000/duration
        if not enabled or not 0<=u<1:return 0.
        return amount/100*min(1.,u*9,(1-u)*1.6)

class MixerDSP:
    def __init__(self):
        self.env={}
        self.queue={}
        self.last={}
        self.chroma=0.
        self.peaks={}
        self.white=WhiteDrop()
    def render(self,model,e,base,limit,gamma,now,delay,correct):
        tracks=model['tracks']
        white=self.white.step(e,model.get('white',(False,80,240,74,6,0)),now)
        v=e.mix
        k,s,h=e.drums
        active=0 if e.quiet>.12 else 1
        power=e.volume
        if e.quiet==0:
            self.chroma+=( (e.note-self.chroma+.5)%1-.5)*.045
        pulse=math.exp(-7*(e.clock%1)) if e.bpm else e.flash
        signals=[v[1],v[0],k,s,h,pulse,.52*v[2]+.48*v[4],.6*v[3]+.4*v[4],
                 max(v[2:5]),power,max(e.drop,e.punch),1,1,float((e.time%0.6)<.09 and active),1]
        used=set()
        def layer(row,back):
            if row['mute']:return (0.,0.,0.)
            solos=any(c.get('solo') for c in row['cards'])
            for c in row['cards']:
                if c['mute'] or (solos and not c.get('solo')): continue
                i=c['kind']
                key=c['id']
                used.add(key)
                sig=signals[i]
                lo,hi=c.get('low',35),c.get('high',12000)
                if i<11 and (lo>35 or hi<12000) and hasattr(e,'spectral'):
                    left=max(1,math.ceil(lo*N/RATE))
                    right=max(left,math.floor(hi*N/RATE))
                    amp=math.sqrt(max(0.,e.spectral[right]-e.spectral[left-1]))
                    peak=max(.00025,amp,self.peaks.get(key,0.)*.994)
                    self.peaks[key]=peak
                    sig=amp/peak if i in (0,1,6,7,9) else sig*amp/peak
                target=min(1.,sig*c['gain']/100)
                if i<11:target*=e.gate
                if i<11 and e.quiet>.12:target=0.
                old=self.env.get(key,0.)
                tau=(c['attack'] if target>old else c['release'])*model.get('smooth',1.)
                env=old+(target-old)*(1-math.exp(-1000*DT/max(1,tau)))
                self.env[key]=env
                alpha=env*c['amount']/100
                shade=tuple(bytes.fromhex(c['color'][1:]))
                rgb=[x/255 for x in shade]
                if c['gradient']:
                    other=bytes.fromhex(c['end'][1:])
                    rgb=[a+(b/255-a)*env for a,b in zip(rgb,other)]
                if i in (8,12):
                    hsv=colorsys.rgb_to_hsv(*rgb)
                    rgb=colorsys.hsv_to_rgb((hsv[0]+(self.chroma if i==8 else e.phase/12))%1,hsv[1],hsv[2])
                if i==14:rgb=[(x/max(limit,1))**(1/gamma) for x in base]
                def blend(a,b):
                    val=b*alpha
                    return (min(1,a+val),max(a,val),a*(1-alpha)+val,1-(1-a)*(1-val),a*(1-alpha+val))[c['blend']]
                back=tuple(blend(x,y) for x,y in zip(back,rgb))
            return tuple(x*row['level']/100 for x in back)
        black=(0,0,0)
        main=layer(tracks['MAIN'],black)
        solo=any(r['solo'] for key,r in tracks.items() if key!='MAIN')
        output={}
        for key,row in tracks.items():
            raw=main if key=='MAIN' else layer(row,main if row['inherit'] else black)
            if white and key!='MAIN' and row.get('white',True):
                raw=tuple(x*(1-white)+white*row['level']/100 for x in raw)
            off=model['blackout'] or row['mute'] or (key!='MAIN' and solo and not row['solo'])
            rgb=tuple(min(limit,round(max(0,x)**gamma*limit*t/100)) for x,t in zip(raw,row['trim']))
            q=self.queue.setdefault(key,deque(maxlen=200))
            if off:
                q.clear()
                self.last[key]=black
            else:
                q.append((now,correct(rgb)))
                due=now-max(0,delay+row['delay'])/1000
                while q and q[0][0]<=due:
                    self.last[key]=q.popleft()[1]
            output[key]=self.last.get(key,black)
        self.peaks={k:x for k,x in self.peaks.items() if k in used}
        self.env={k:x for k,x in self.env.items() if k in used}
        for key in list(self.queue):
            if key not in tracks:
                self.queue.pop(key)
                self.last.pop(key,None)
        return output




