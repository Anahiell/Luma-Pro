import asyncio,threading,time
from bleak import BleakClient,BleakScanner
from unit import UNIT
from bleak.backends.device import BLEDevice

SERVICE='707a75b2-0ae9-438b-8c7c-945c646c6a93'
CHAR='707a75b2-0ae9-438b-8c7c-945c646c6a94'
from unit import FIRST

class Radio(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.done=threading.Event()
        self.scan=threading.Event()
        self.selected=frozenset([FIRST])
        self.active=False
        self.latest=None
        self.names={FIRST:'Luma7'}
        self.states={}
        self.seen={}
        self.error=''
        self.scanning=False

    @property
    def status(self):
        count=sum(self.states.get(k)=='Подключено' for k in self.selected)
        return f'BLE   {count} / {len(self.selected)}' if self.selected else 'Выберите платы в разделе ESP'

    def run(self):
        asyncio.run(self.manage())

    async def push(self,key,device):
        try:
            self.states[key]='Подключение'
            async with BleakClient(device,timeout=8) as client:
                char=client.services.get_characteristic(CHAR)
                if not char or 'write-without-response' not in char.properties:
                    self.states[key]='Проверка GATT'
                    return
                last=0
                self.states[key]='Проверка'
                previous=None
                sent=0.
                count=0
                while client.is_connected and self.active and key in self.selected and not self.done.is_set():
                    item=self.latest
                    if item and item[0]>last and time.monotonic()-item[0]<.3:
                        last,rgb=item
                        if isinstance(rgb,dict): rgb=rgb.get(key,(0,0,0))
                        # Keep at most one unacknowledged frame ahead of the barrier.
                        # Refresh static colours before the firmware's offline timeout.
                        if rgb==previous and time.monotonic()-sent<.42:
                            await asyncio.sleep(.008)
                            continue
                        check='write' in char.properties and count%2==0
                        await asyncio.wait_for(client.write_gatt_char(char,UNIT+bytes(rgb),response=check),2)
                        previous=rgb
                        sent=time.monotonic()
                        count+=1
                        self.states[key]='Подключено'
                        if check:continue
                    await asyncio.sleep(.012 if 'write' in char.properties else .04)
        except Exception as exc:
            self.states[key]='Сбой • повтор'
            self.error=type(exc).__name__+' • повтор'
        finally:
            if self.states.get(key) in ('Подключено','Подключение','Проверка'):
                self.states[key]='Отключено'

    async def manage(self):
        devices,links,retry={},{},{}
        next_scan=0
        def found(device,ad):
            if SERVICE not in ad.service_uuids and not (ad.local_name or device.name or '').startswith('Luma7-'): return
            k=device.address.upper()
            devices[k]=device
            self.names[k]=ad.local_name or device.name or self.names.get(k,'Luma 7')
            self.seen[k]=time.monotonic()
        async def discover():
            self.scanning=True
            self.error=''
            try:
                async with BleakScanner(detection_callback=found):
                    await asyncio.sleep(4)
            except Exception as exc:
                self.error=str(exc)[:65]
            finally:
                self.scanning=False
        search=None
        try:
            while not self.done.is_set():
                now=time.monotonic()
                wanted=self.selected if self.active else frozenset()
                for k,task in list(links.items()):
                    if task.done():
                        links.pop(k)
                        next_scan=0
                        retry[k]=now+1

                missing=wanted-links.keys()
                if (self.scan.is_set() or (missing and now>=next_scan)) and (not search or search.done()):
                    self.scan.clear()
                    search=asyncio.create_task(discover())
                    next_scan=now+6
                for k in missing:
                    if now>=retry.get(k,0):
                        device=devices.get(k)
                        if device is None and len(k)==17 and k in self.names:
                            device=BLEDevice(k,self.names[k],None)
                        if device is not None:
                            links[k]=asyncio.create_task(self.push(k,device))
                await asyncio.sleep(.1)
        finally:
            tasks=list(links.values())+([search] if search else [])
            for task in tasks: task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)











