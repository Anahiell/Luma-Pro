import ctypes, time, threading
from collections import deque
from radio import Radio,FIRST
from mixengine import MixerDSP
import serial
import soundcard as sc
import numpy as np
from engine import Engine, RATE, BLOCK, DT, packet

# Piecewise linear PWM curves measured after replacing the red MOSFET.
def curve(values):
    return np.rint(np.interp(np.arange(256),[0,50,110,180,200,255],values)).astype(int).tolist()

GREEN=curve([0,34,75,136,151,193])
BLUE=curve([0,30,56,92,102,130])

def corrected(rgb):
    r,g,b=rgb
    return int(r),GREEN[g],BLUE[b]

from pathlib import Path
import os,json

def link_delay(key='ble_ms',default=30,limit=250):
    try:
        saved=Path(os.environ['LOCALAPPDATA'])/'Luma7Pro'/'link.json'
        if (saved.parent/'Pro5'/'link.json').exists():
            saved=saved.parent/'Pro5'/'link.json'
        return max(0,min(limit,int(json.loads(saved.read_text('utf-8-sig'))[key])))
    except (OSError,ValueError,KeyError,TypeError):
        return default
BLE_MS=link_delay('ble_ms',75)
AIWA_MS=link_delay('aiwa_ms',338,1000)
def buffer_ms(latency,wireless,offset):
    return max(0,latency-60-(BLE_MS if wireless else 0)+offset)

def mask_green(rgb):
    return int(rgb[0]),0,int(rgb[2])

def rainbow_active(model,key,mode):
    if model is None:return mode==10
    row=model['tracks'][key]
    layers=[row]
    if row['inherit']:layers.append(model['tracks']['MAIN'])
    return any(not r['mute'] and any(not c['mute'] and (c['kind']==12 or (c['kind']==14 and mode==10)) for c in r['cards']) for r in layers)

class Stream(threading.Thread):
    def __init__(self, params, device, preview, wireless=False,hub=None):
        super().__init__(daemon=True)
        self.params, self.device, self.preview = params,device,preview
        self.wireless=wireless
        self.fast=False
        self.radio=hub if wireless and not preview else None
        self.offset=0
        self.delay=0
        self.stop = threading.Event()
        self.status = 'Подключение…'
        self.frame = None
        self.balance = True
        self.noGreen=frozenset()
        self.identify=None
        self.model=None
        self.outputs={}

    def run(self):
        hr = ctypes.windll.ole32.CoInitialize(None)
        if self.radio:
            self.radio.latest=None
            self.radio.active=True
        port = None
        rgb = (0,0,0)
        retry = ready = 0
        try:
            while not self.stop.is_set():
                static = self.params[0]==11 and self.model is None
                rec = None
                pending=deque(maxlen=150)
                latency=0
                engine = Engine()
                mixer = MixerDSP()
                engine.rgb = np.array(rgb,dtype=float)
                connected = False
                try:
                    if not static:
                        sp = sc.get_speaker(self.device) if self.device else sc.default_speaker()
                        latency=AIWA_MS if 'KBTUS700' in sp.name.upper() else 0
                        mic = sc.get_microphone(str(sp.id),include_loopback=True)
                        if not mic.isloopback:
                            raise RuntimeError('Нет системного звука')
                        rec = mic.recorder(samplerate=RATE,channels=2,blocksize=BLOCK)
                        rec.__enter__()
                        connected = True
                    while not self.stop.is_set() and static==(self.params[0]==11 and self.model is None):
                        audio = None if static else rec.record(numframes=BLOCK)
                        if static:
                            self.stop.wait(DT)
                        params=self.params
                        model=self.model
                        if static!=(params[0]==11 and model is None): break
                        if model and params[0]==11: params=(0,*params[1:])
                        rgb = engine.step(audio,*params)
                        base=rgb
                        if self.balance: rgb=corrected(rgb)
                        now=time.monotonic()
                        # Centre of 4096 point Hann window plus output smoothing.
                        self.delay=0 if static or self.fast else buffer_ms(latency,self.wireless,self.offset)
                        if model:
                            self.outputs=mixer.render(model,engine,base,params[1],params[4],now,self.delay,corrected if self.balance else tuple)
                            for key in self.noGreen:
                                if key in self.outputs and rainbow_active(model,key,params[0]):
                                    self.outputs[key]=mask_green(self.outputs[key])
                            ident=self.identify
                            if ident and now<ident[1] and not model['blackout']:
                                self.outputs={k:((min(90,params[1]),0,min(56,params[1])) if k==ident[0] else (0,0,0)) for k in self.outputs}
                            rgb=self.outputs.get(FIRST,self.outputs['MAIN'])
                            pending.clear()
                        else:
                            self.outputs={}
                        pending.append((now,(rgb,engine.mix.copy(),engine.bpm,engine.drums.copy(),engine.drop,engine.profile+' · '+str(engine.confidence)+'%')))
                        if not model and now-pending[0][0]<self.delay/1000: continue
                        while len(pending)>1 and now-pending[1][0]>=self.delay/1000:
                            pending.popleft()
                        _,self.frame=pending.popleft()
                        rgb=self.frame[0]
                        routed=self.outputs if model else rgb
                        if not model and params[0]==10 and self.noGreen:
                            if self.radio:
                                routed={k:mask_green(rgb) if k in self.noGreen else rgb for k in self.radio.selected}
                            if FIRST in self.noGreen:rgb=mask_green(rgb)
                        if self.radio:
                            self.radio.latest=(now,routed)
                            self.status=self.radio.status
                            continue
                        if self.preview:
                            self.status = 'Предпросмотр'
                            continue
                        try:
                            if port is None and now>=retry:
                                port = serial.Serial('COM9',115200,write_timeout=.25)
                                ready = now+2
                                self.status = 'Ожидание ESP32'
                            if port and now>=ready:
                                scale = min(1,(now-ready)/.45)
                                port.write(packet(tuple(int(c*scale) for c in rgb)))
                                self.status = 'COM9  •  Подключено'
                        except (serial.SerialException,OSError):
                            if port:
                                port.close()
                            port = None
                            retry = now+3
                            self.status = 'COM9 недоступен • повтор…'
                except Exception as err:
                    self.status = 'Аудио: '+str(err)[:55]
                    if port:
                        port.write(packet((0,0,0)))
                    self.stop.wait(1)
                finally:
                    if connected:
                        rec.__exit__(None,None,None)
        except Exception as err:
            self.status = str(err)[:65]
        finally:
            if self.radio:
                self.radio.active=False
                self.radio.latest=None
            if port:
                try:
                    for i in range(19,-1,-1):
                        port.write(packet(tuple(int(c*i/20) for c in rgb)))
                        time.sleep(.02)
                except OSError:
                    pass
                port.close()
            if hr>=0:
                ctypes.windll.ole32.CoUninitialize()


















