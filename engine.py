import colorsys
from collections import deque
MODES = ['AUTO','Удары','Частоты RGB','Бас','Палитра','Cyberpunk','Fire','Ocean','Party','Ambient','Rainbow','Static','Custom','Дуэль','Северное сияние','Эхо']
import numpy as np

RATE, N, BLOCK = 48000, 4096, 512
DT = BLOCK / RATE
EDGES = [35, 80, 180, 400, 1000, 2500, 6000, 12000]
BINS = np.searchsorted(np.fft.rfftfreq(N, 1/RATE), EDGES)
WINDOW = np.hanning(N)[:, None]
PALETTE = np.array([[255,35,78],[255,122,32],[255,220,45],[55,244,142],
                    [24,206,255],[102,86,255],[232,56,255]]) / 255

def packet(rgb):
    return ("%d,%d,%d\n" % tuple(rgb)).encode("ascii")

class Listener:
    """Online nearest-centroid classifier with anchored, adaptive profiles."""
    labels = [('Спокойно',9),('Бас',3),('Пульс',8),('Энергия',5),('Воздух',14),('Контраст',13)]
    # low-frequency share, treble, periodicity, attack density, tempo, dynamics
    seeds = np.array([[.35,.2,.08,.08,.22,.12],[.92,.1,.38,.38,.27,.39],
                      [.63,.24,.92,.6,.65,.42],[.79,.44,.55,.81,.82,.75],
                      [.18,.75,.22,.22,.41,.26],[.48,.54,.42,.53,.45,.62]])
    def __init__(self):
        self.centers=self.seeds.copy()
        self.history=deque(maxlen=150)
        self.scores=np.zeros(len(self.labels))
    def observe(self,e,energy):
        self.history.append([e.bass_share,np.linalg.norm(energy[5:])/(np.linalg.norm(energy)+1e-7),
                             e.confidence/100,e.punch,np.clip((e.bpm-65)/110,0,1),e.loud])
    def choose(self):
        if not self.history: return self.labels[0]
        a=np.array(self.history)
        v=a.mean(0)
        v[1]=min(1,v[1]*3)
        v[3]=min(1,v[3]*2.4)
        v[5]=min(1,a[:,5].std()/(v[5]+.0001))
        dist=((self.centers-v)**2) @ [1.5,1,1.3,1,.6,1]
        self.scores=.54*self.scores+.46*np.exp(-2*dist)
        i=int(self.scores.argmax())
        self.centers[i]=.93*self.centers[i]+.05*v+.02*self.seeds[i]
        return self.labels[i]

class Engine:
    def __init__(self):
        self.note=self.volume=0.
        self.buf = np.zeros((N, 2))
        self.peak = np.full(7, .0002)
        self.level = np.zeros(7)
        self.prev = np.zeros(7)
        self.rgb = np.zeros(3)
        self.mean = self.dev = self.low = self.flash = self.gate = 0.
        self.age = 1.
        self.index = 0
        self.quiet = 0.

        self.time = self.bpm = self.drop = self.loud = self.slow = 0.
        self.hits = deque(maxlen=12)
        self.drums = np.zeros(3)
        self.stats = np.zeros(2)
        self.profile = 'Chill'
        self.review = 0
        self.last_drop = -10
        self.scene = 2
        self.mix = np.zeros(7)
        self.recent = deque(maxlen=750)
        self.activity = self.punch = self.phase = self.bass_share = 0.
        self.confidence = 0
        self.last_scene = -5
        self.profile = 'Анализ'
        self.pattern = 0
        self.clock = 0.
        self.listener=Listener()

    def step(self, audio, mode, limit, gain, fade, gamma, palette, knobs=None):
        speed,impact,release,threshold,hold,manual,attack,*eq = knobs if knobs is not None else [100,125,155,100,130,0,380]+[100]*7
        self.phase += DT*speed/100
        self.flash *= np.exp(-DT*1000/release)
        self.time += DT
        self.drums *= np.exp(-DT/.095)
        self.drop *= np.exp(-DT/.38)
        if mode == 11:
            self.rgb += (palette[0]**gamma*limit-self.rgb)*(1-np.exp(-3000*DT/attack))
            self.level *= .9
            self.bpm = 0
            return tuple(np.rint(self.rgb).astype(int))
        self.buf[:-BLOCK] = self.buf[BLOCK:]
        self.buf[-BLOCK:] = audio
        # Combine stereo power after FFT to retain out-of-phase bass.
        power = (abs(np.fft.rfft((self.buf-self.buf.mean(0))*WINDOW, axis=0))/N)**2
        self.spectral=np.cumsum(power.mean(1))
        energy = np.sqrt(np.add.reduceat(power.mean(1), BINS)[:-1])
        rms = np.sqrt(np.mean(audio**2))
        hz=(power[10:115].sum(1).argmax()+10)*RATE/N
        self.note=round(69+12*np.log2(hz/440))%12/12
        self.volume=min(1.,rms/max(.008,self.slow*1.35))
        self.quiet = self.quiet+DT if rms*gain*100/threshold < (.00024 if self.gate and self.quiet<.15 else .00065) else 0
        self.age += DT
        self.beat = False
        if self.quiet > 1.5:
            if self.listener.history: self.listener=Listener()
            self.hits.clear()
            self.recent.clear()
            self.confidence = self.activity = self.bass_share = self.punch = 0
            self.bpm = self.loud = self.slow = 0
        if self.quiet > 0 and self.quiet >= (hold/1000 + (.12 if rms>1e-5 else 0)):
            self.gate = max(0., self.gate-DT/fade)
            self.rgb *= max(0., self.gate/(self.gate+DT/fade))
            self.level *= .91
            self.prev.fill(0)
            if not self.gate:
                self.peak.fill(.0002)
                self.mean = self.dev = self.low = self.flash = 0.
        elif self.quiet == 0:
            self.gate = min(1., self.gate+DT*1000/attack)
            self.peak = np.maximum(.0002, np.maximum(energy,self.peak*np.exp(-DT/2.5)))
            self.loud += .16*(rms-self.loud)
            self.slow += .006*(rms-self.slow)
            dynamic = np.clip(self.loud/(self.slow+.0003),.15,1.3)**.32
            target = np.minimum(1, (energy/(self.peak+.00008))**.78*gain*dynamic)
            self.level += (target-self.level)*np.where(target>self.level,.42,.065)
            # Positive spectral flux with bass emphasis and adaptive deviation.
            flux = np.maximum(energy-self.prev,0)/(self.peak+.0003)
            onset = flux @ [.43,.33,.12,.05,.03,.02,.02]
            bass = np.linalg.norm(energy[:2])
            self.beat = (self.age>.18 and onset>max(.028/gain,self.mean+1.6*self.dev)
                         and bass>max(.00018/gain,self.low*1.12))
            self.dev += .025*(abs(onset-self.mean)-self.dev)
            self.mean += .025*(onset-self.mean)
            self.low += .023*(bass-self.low)
            self.prev = energy
            self.mix = np.clip(self.level*np.asarray(eq)/100,0,1)
            self.bass_share += .014*(bass/(np.linalg.norm(energy)+1e-8)-self.bass_share)
            self.punch = max(self.punch*np.exp(-DT/.11),min(1.,onset*6))
            self.activity += .025*(self.punch-self.activity)
            self.recent.append(float(onset))
            if len(self.recent)>260 and round(self.time/DT)%32==0:
                x = np.asarray(self.recent)
                x = x-x.mean()
                corr = np.correlate(x,x,'full')[len(x)-1:]
                corr /= max(1e-7,corr[0])
                lags = np.arange(30,87)
                scores = corr[lags]+.38*corr[2*lags]+.15*corr[3*lags]
                best = int(lags[np.argmax(scores)])
                self.confidence = int(np.clip(scores.max()*120,0,100))
                if self.confidence>=25:
                    self.bpm = round(60/(best*DT))
            if self.beat:
                self.pattern += 1
                self.index = (self.index+3)%7
                self.flash, self.age = 1., 0.
                self.drums[0] = 1
                if self.hits and self.time-self.hits[-1]>1.4:
                    self.hits.clear()
                    self.bpm = 0
                self.hits.append(self.time)
                if len(self.hits)>=4 and self.confidence<25:
                    gaps = np.diff(self.hits)
                    gaps = gaps[(gaps>.29)&(gaps<1.1)]
                    if len(gaps)>=3:
                        self.bpm = round(60/np.median(gaps))
                if (self.time>2 and self.time-self.last_drop>3 and
                    self.loud>1.85*self.slow and self.slow>.001):
                    self.drop = 1
                    self.last_drop = self.time
            if self.age>2 and self.confidence<25:
                self.bpm = 0
            for i,band in enumerate((flux[2:5],flux[5:]),1):
                strength = band.mean()
                self.stats[i-1] += .025*(strength-self.stats[i-1])
                if self.drums[i]<.36 and strength>max(.055/gain,3*self.stats[i-1]):
                    self.drums[i] = 1
            if manual: self.bpm = manual
            self.clock += DT*(self.bpm or 110)/60
            if self.beat and not manual:
                self.clock=round(self.clock)
            v = self.mix
            self.listener.observe(self,energy)
            if self.time>=self.review:
                self.review = self.time+.55
                profile,scene=self.listener.choose()
                if self.time-self.last_scene>2.6 and self.scene!=scene:
                    self.profile,self.scene,self.last_scene = profile,scene,self.time
            m = mode or self.scene
            if not mode and self.drop>.26: m=15
            t=self.phase
            bass,mid,high = [float(max(x)) for x in (v[:2],v[2:5],v[5:])]
            kick,snare,hat = self.drums
            p=min(1.,self.flash*impact/100)
            punch=min(1.,self.punch*impact/100)
            A=np.array
            def hue(h,sat=1):
                return A(colorsys.hsv_to_rgb(h%1,sat,1))
            if m==1:
                color=PALETTE[self.index]*(.045*mid+.955*p)
            elif m==2:
                channels=A([bass,mid,high])
                color=channels**2.2/max(.18,channels.max()**1.2)
            elif m==3:
                color=A([1,.012+.11*p,.045+.28*(1-p)])*max(bass**3,p*bass)
            elif m in (4,12):
                weights=v**5
                color=weights@(PALETTE if m==4 else palette)/max(.001,weights.sum())*v.max()
            elif m==5:
                color=A([.54,.005,1])*(.25+.58*mid)*(1-p)+A([1,.01,.16])*p+A([0,.8,1])*hat*.66
            elif m==6:
                heat=min(1,.13+.34*bass+.42*punch+.18*high+.08*np.sin(t*23))
                color=A([min(1,1.8*heat),heat**2.8,.12*heat**6])
            elif m==7:
                swell=.5+.5*np.sin(t*1.6+mid)
                color=A([.005,.12+.8*swell,.95-.38*swell])*(.25+.65*max(mid,bass)+.1*high)
            elif m==8:
                phase=self.clock%1
                color=hue(.17*int(self.clock)+.24*phase+.05*t)*(.18+.82*max(p*.55 if manual else p,(1-phase)**3))
                color+=A([.14,.36,.25])*snare
            elif m==9:
                color=hue(t/62,.52)*(.22+.34*mid+.16*bass)
            elif m==10:
                color=hue(t/7)*(.48+.42*v.max()+.1*p)
            elif m==13:
                a=(bass+.55*p)**3
                b=(high+.6*hat+.22*snare)**3
                color=(A([1,.035,.01])*a+A([.01,.57,1])*b)/max(.01,a+b)*max(bass,high,p)
            elif m==14:
                color=hue(.48+.15*np.sin(t*.92)+.14*high,.88)*(.23+.52*mid+.25*high)
            else:
                echo=np.exp(-abs(self.age-.29)*17)
                color=hue(self.index/7)*p+hue(self.index/7+.5)*.75*echo+.07*mid
            if m in (1,5,8,13,15):
                color=color*(1-.66*self.drop)+self.drop*A([1,.72,.44])
            # Apply the frequency mix to time-driven effects as well.
            if m not in (2,4,12):
                color *= min(1.2,np.linalg.norm(v)/max(.001,np.linalg.norm(self.level)))
            tau = {7:.23,9:.64,10:.09,14:.33,4:.08,12:.08}.get(m,.019 if p>.58 else .041)
            self.rgb += (np.clip(color,0,1)**gamma*limit*self.gate-self.rgb)*(1-np.exp(-DT/tau))
        return tuple(np.rint(self.rgb).astype(int))








