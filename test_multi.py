import asyncio,time
from types import SimpleNamespace as NS
import radio
from collections import Counter
sent=Counter()
connections=Counter()
class Scanner:
    def __init__(self,detection_callback):self.callback=detection_callback
    async def __aenter__(self):
        async def repeat():
            while True:
                for k in ['A','B','C','D','D','X']:
                    self.callback(NS(address=k,name='same'),NS(local_name='same',service_uuids=[] if k=='X' else [radio.SERVICE]))
                await asyncio.sleep(.05)
        self.task=asyncio.create_task(repeat())
    async def __aexit__(self,*args):self.task.cancel()
class Client:
    def __init__(self,device,**kwargs):
        self.k=device.address
        self.services=self
        self.is_connected=True
    def get_characteristic(self,id):return NS(properties=['write-without-response','write'] if self.k!='C' else ['write-without-response'])
    async def __aenter__(self):
        connections[self.k]+=1
        self.writes=0
        return self
    async def __aexit__(self,*args):pass
    async def write_gatt_char(self,char,data,response):
        assert data[:-1]==radio.UNIT+bytes([ord(self.k),32])
        assert response==(self.k!='C' and self.writes%2==0)
        self.writes+=1
        sent[self.k]+=1
        if self.k=='B' and sent['B']==4:raise OSError('simulated disconnect')
radio.BleakScanner=Scanner
radio.BleakClient=Client
h=radio.Radio()
h.selected=frozenset('ABC')
h.active=True
h.start()
def pump(seconds):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        h.latest=(time.monotonic(),{k:(ord(k),32,33 if k=='C' else int(time.monotonic()*90)%256) for k in 'ABCD'})
        time.sleep(.015)
pump(2)
assert sent['B']>5 and connections['B']==2
assert 3<=sent['C']<=6
assert not sent['D'] and 'X' not in h.names
h.selected=frozenset('ACD')
pump(.4)
n=sent['B']
pump(.4)
assert n==sent['B'] and sent['D']>0 and connections['A']==connections['C']==1
h.done.set()
h.join(2)
assert not h.is_alive()
print('OK',sent,connections)


