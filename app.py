import time
from mixer import Mixer
from PySide6.QtWidgets import QStackedWidget
from collections import deque
from radio import Radio
from PySide6.QtWidgets import QTabWidget,QDialog,QTableWidget,QTableWidgetItem,QHeaderView
from PySide6.QtGui import QShortcut,QKeySequence
import sys, os, math, json, winreg
from pathlib import Path
import numpy as np
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QSlider,QComboBox,
 QVBoxLayout,QHBoxLayout,QGridLayout,QCheckBox,QInputDialog,QMessageBox)
from PySide6.QtGui import QColor,QPainter,QIcon,QPixmap,QConicalGradient,QRadialGradient,QPen
from PySide6.QtCore import Qt,QTimer,QPointF,QRectF
from engine import MODES,PALETTE
from stream import Stream,sc,AIWA_MS,BLE_MS

legacy = Path(os.environ['LOCALAPPDATA'])/'Luma7Pro'
folder=legacy/'Pro5'
folder.mkdir(exist_ok=True,parents=True)
import shutil
for filename in ('studio.json','mixer.json'):
    if (legacy/filename).is_file() and not (folder/filename).exists():
        shutil.copyfile(legacy/filename,folder/filename)
config = folder/'studio.json'
runkey = r'Software\Microsoft\Windows\CurrentVersion\Run'
mint = '#68f3bc'
colors = ['#ff547e','#ff935e','#ffd462','#68f3bc','#49dcff','#8484ff','#dc75ff']
style = """
QTabWidget::pane {border:none;}
QTabBar::tab {background:#1b2231;padding:9px 16px;border-radius:6px;margin-right:4px;}
QTabBar::tab:selected {background:#354464;color:#80ffd3;}
QWidget {background:#0d1017;color:#e9edf7;font: 13px 'Segoe UI';}
QLabel#title {font: bold 26px 'Segoe UI';letter-spacing:2px;}
QLabel#hint {color:#98a6bf;font:bold 12px 'Segoe UI';letter-spacing:1px;}
QPushButton,QComboBox,QLineEdit {background:#1b2231;border:1px solid #293346;border-radius:9px;padding:5px;}
QPushButton:hover,QComboBox:hover {background:#2c394d;}
QPushButton:checked,QPushButton#go {background:#68f3bc;color:#0c1a21;font-weight:bold;}
QPushButton:disabled {background:#151b26;color:#66758c;}
QSlider::groove:horizontal {height:5px;background:#283244;border-radius:2px;}
QSlider::sub-page:horizontal {background:#68f3bc;}
QSlider::handle:horizontal {background:white;width:14px;margin:-5px 0;border-radius:7px;}
QComboBox QAbstractItemView {background:#243148;}
QCheckBox {spacing:7px;}
"""
from show import Home,DropDialog,STYLE
style+=STYLE
def label(text='',name=''):
    w=QLabel(text)
    w.setObjectName(name)
    return w

def button(text,fn):
    w=QPushButton(text)
    w.clicked.connect(lambda:fn())
    return w

def line(layout,*items):
    row=QHBoxLayout()
    layout.addLayout(row)
    for x in items:
        if x is None: row.addStretch()
        else: row.addWidget(x)
    return row

class Wheel(QWidget):
    def __init__(self,fn):
        super().__init__()
        self.setFixedSize(144,144)
        self.fn=fn
        self.col=QColor(colors[0])
        self.setCursor(Qt.CrossCursor)
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        grad=QConicalGradient(72,72,0)
        for i in range(13):
            grad.setColorAt(i/12,QColor.fromHsv(i*30%360,255,255))
        radial=QRadialGradient(72,72,67)
        radial.setColorAt(0,QColor('white'))
        radial.setColorAt(1,QColor(255,255,255,0))
        for g in (grad,radial):
            p.setBrush(g)
            p.drawEllipse(5,5,134,134)
        a=math.radians(self.col.hue())
        r=self.col.saturationF()*67
        p.setBrush(self.col)
        p.setPen(QPen(QColor('#101320'),2))
        p.drawEllipse(QPointF(72+r*math.cos(a),72-r*math.sin(a)),6,6)
    def mousePressEvent(self,e):
        x,y=e.position().x()-72,72-e.position().y()
        self.fn(QColor.fromHsvF(math.atan2(y,x)/math.tau%1,min(1,math.hypot(x,y)/67),1))
    mouseMoveEvent=mousePressEvent

class Spectrum(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(480,174)
        self.frame=((0,0,0),np.zeros(7),0,np.zeros(3),0,'')
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w,h=self.width(),self.height()
        rgb,v,bpm,drums,drop,profile=self.frame
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#171e2b'))
        p.drawRoundedRect(self.rect(),16,16)
        p.setBrush(QColor(*map(int,rgb)))
        p.drawRoundedRect(16,14,76,26,8,8)
        p.setPen(QColor('#ffffff'))
        p.drawText(103,32,'#%02X%02X%02X'%rgb)
        p.drawText(w-98,32,str(bpm or '—')+' BPM')
        for i,name in enumerate(['KICK','SNARE','HAT','DROP']):
            p.setPen(QColor(mint if [*drums,drop][i]>.22 else '#8998b4'))
            p.drawText(186+i*49,32,name)
        for i,name in enumerate(['35–80','80–180','180–400','400–1k','1–2.5k','2.5–6k','6–12k']):
            step=(w-24)/7
            x=12+i*step
            p.setPen(Qt.NoPen)
            for k in range(16):
                p.setBrush(QColor(colors[i] if k<v[i]*16 else '#242f42'))
                dy=(h-82)/16
                p.drawRoundedRect(QRectF(x+5,h-31-(k+1)*dy,step-10,dy-2),2,2)
            p.setPen(QColor('#b6c4df'))
            p.drawText(QRectF(x,h-28,step,20),Qt.AlignCenter,name)

class Ribbon(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(57)
        self.samples=deque([(0,0,0)]*150,maxlen=150)
        self.setToolTip('Слева — последние пять секунд, справа — текущий RGB')
    def paintEvent(self,event):
        p=QPainter(self)
        w,h=self.width(),self.height()
        dx=(w-126)/150
        for i,c in enumerate(self.samples):
            p.fillRect(QRectF(i*dx,0,dx+1,h),QColor(*map(int,c)))
        p.fillRect(w-118,0,118,h,QColor(*map(int,self.samples[-1])))
        p.setPen(QColor('white') if sum(self.samples[-1])<360 else QColor('black'))
        p.drawText(QRectF(w-118,0,118,h),Qt.AlignCenter,'#%02X%02X%02X'%self.samples[-1])

class Projection(QWidget):
    def __init__(self,parent):
        super().__init__(parent,Qt.Window)
        self.setWindowTitle('Luma 7  /  Экран')
        self.rgb=(0,0,0)
    def paintEvent(self,event):
        p=QPainter(self)
        g=QRadialGradient(self.rect().center(),self.width()*.72)
        c=QColor(*map(int,self.rgb))
        g.setColorAt(0,c)
        g.setColorAt(1,c.darker(350))
        p.fillRect(self.rect(),g)
    def mousePressEvent(self,e): self.hide()
    def keyPressEvent(self,e):
        if e.key() in (Qt.Key_Escape,Qt.Key_F11): self.hide()
        elif e.key() in (Qt.Key_Left,Qt.Key_Right):
            w=self.parent()
            w.select((w.mode+(1 if e.key()==Qt.Key_Right else -1))%16)

class Boards(QDialog):
    def __init__(self,parent,hub):
        super().__init__(parent)
        self.hub=hub
        self.aliases={}
        self.rows={}
        self.setWindowTitle('Luma 7   /   Контроллеры ESP32')
        self.resize(690,400)
        box=QVBoxLayout(self)
        self.summary=label()
        line(box,self.summary,None,button('Поиск BLE',hub.scan.set))
        self.table=QTableWidget(0,4)
        self.table.setHorizontalHeaderLabels(['Вкл.','Имя','BLE-адрес','Состояние'])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.Fixed)
        self.table.setColumnWidth(0,58)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        box.addWidget(self.table)
        self.note=label()
        self.note.setWordWrap(True)
        box.addWidget(self.note)
        line(box,button('Переименовать',self.rename),button('Снять выбор',self.none),None,button('Готово',self.close))
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(350)
    def showEvent(self,event):
        self.refresh()
        self.hub.scan.set()
    def rename(self):
        r=self.table.currentRow()
        if r<0:return
        key=self.table.item(r,2).text()
        text,ok=QInputDialog.getText(self,'Имя платы','Например, стол или полка',text=self.table.item(r,1).text())
        if ok:
            self.aliases[key]=text.strip()[:32]
            self.parent().persist()
            self.refresh()
    def none(self):
        for r in range(self.table.rowCount()):
            self.table.cellWidget(r,0).setChecked(False)
    def changed(self,*_):
        self.hub.selected=frozenset(k for k,r in self.rows.items() if self.table.cellWidget(r,0).isChecked())
        self.parent().persist()
    def refresh(self):
        if not self.isVisible() and self.rows:return
        h=self.hub
        self.summary.setText(h.status+('   •   Поиск…' if h.scanning else ''))
        self.note.setText(h.error or 'Отметьте свои платы, выберите Bluetooth LE и нажмите Старт в основном окне. Изменения во время работы применяются сразу.')
        for k,name in h.names.copy().items():
            if k not in self.rows:
                r=self.table.rowCount()
                self.rows[k]=r
                self.table.insertRow(r)
                cb=QCheckBox()
                cb.setChecked(k in h.selected)
                cb.toggled.connect(self.changed)
                self.table.setCellWidget(r,0,cb)
                for col,v in enumerate(['',k,''],1):self.table.setItem(r,col,QTableWidgetItem(v))
            r=self.rows[k]
            self.table.item(r,1).setText(self.aliases.get(k) or name)
            state=h.states.get(k,'')
            if state not in ('Подключено','Подключение','Проверка GATT','Проверка','Сбой • повтор'):
                state='В зоне связи' if time.monotonic()-h.seen.get(k,-100)<12 else ('Поиск…' if h.active and k in h.selected else 'Не в сети')
            self.table.item(r,3).setText(state)

class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Luma 7 Pro   •   Studio 5.1')
        self.worker=None
        self.hub=Radio()
        self.boards=Boards(self,self.hub)
        self.slot=0
        self.palette=colors.copy()
        self.exiting=False
        self.projector=Projection(self)
        self.next_change=0
        self.cycle=QComboBox()
        self.cycle.addItems(['Один режим','Смена • 15 с','Смена • 30 с','Смена • 60 с'])
        self.resize(1170,735)
        main=QVBoxLayout(self)
        main.setContentsMargins(25,18,25,20)
        main.setSpacing(8)
        self.status=label('Готово  ·  F11 на весь экран')
        self.status.setMaximumWidth(290)
        line(main,label('LUMA  /  5','wordmark'),None,self.status)
        body=QHBoxLayout()
        body.setSpacing(26)
        self.pages=QStackedWidget()
        classic=QWidget()
        classic.setLayout(body)
        self.pages.addWidget(classic)
        main.addWidget(self.pages,1)
        left,right=QVBoxLayout(),QVBoxLayout()
        left.setSpacing(6)
        right.setSpacing(5)
        body.addLayout(left,5)
        side=QVBoxLayout()
        body.addLayout(side,3)
        tabs=QTabWidget()
        self.tabs=tabs
        side.addWidget(tabs)
        for title,layout in [('Свет',right),('Ритм',QVBoxLayout()),('7 полос',QVBoxLayout())]:
            page=QWidget()
            page.setLayout(layout)
            tabs.addTab(page,title)
        rhythm=tabs.widget(1).layout()
        bands=tabs.widget(2).layout()
        page=QWidget()
        sync=QVBoxLayout(page)
        tabs.addTab(page,'Связь')
        sync.addWidget(label('СИНХРОНИЗАЦИЯ','hint'))
        self.timing=label('AIWA KBTUS700   ·   480 мс')
        sync.addWidget(self.timing)
        self.offset=QSlider(Qt.Horizontal)
        self.offset.setRange(-500,650)
        self.fine=label('Поправка   0 мс')
        self.offset.valueChanged.connect(lambda v:self.fine.setText(f'Поправка   {v:+d} мс'))
        sync.addWidget(self.fine)
        sync.addWidget(self.offset)
        arrows=line(sync,button('−10 мс',lambda:self.offset.setValue(self.offset.value()-10)),button('Сброс',lambda:self.offset.setValue(0)),button('+10 мс',lambda:self.offset.setValue(self.offset.value()+10)))
        self.offsetButtons=[arrows.itemAt(i).widget() for i in range(3)]
        for text in ['Если свет запаздывает, уменьшите поправку. Если опережает музыку, увеличьте.', 'Для AIWA задержка учитывается автоматически. Для остальных выходов задайте её вручную.', 'AUTO анализирует спектр, динамику и ритм. Профили уточняются во время прослушивания.', 'После остановки потока ESP32 переходит в режим гирлянды через 1,8 с.']:
            hint=label(text)
            hint.setWordWrap(True)
            sync.addWidget(hint)
        self.autoble=QCheckBox('Подключать BLE при открытии')
        self.autoble.setChecked(False)
        self.autoble.hide()
        sync.addStretch()
        self.taps=deque(maxlen=7)
        self.knobs=[]
        def control(layout,title,lo,hi,val,unit):
            v=label()
            s=QSlider(Qt.Horizontal)
            s.setRange(lo,hi)
            def display(n):
                v.setText('Авто' if lo==0 and unit==' BPM' and n<55 else str(n)+unit)
            s.valueChanged.connect(display)
            s.setValue(val)
            display(val)
            line(layout,label(title),None,v)
            layout.addWidget(s)
            self.knobs.append(s)
        for spec in [('Скорость переливов',20,300,100,' %'),('Сила удара',20,230,125,' %'),('Хвост импульса',45,550,155,' мс'),('Порог тишины',10,500,100,' %'),('Пауза до затухания',0,900,130,' мс'),('Темп вручную',0,200,0,' BPM'),('Время включения',50,2200,380,' мс')]:
            control(rhythm,*spec)
        line(rhythm,button('Отбить темп  ·  T',self.tap),button('Авто BPM',lambda:self.knobs[5].setValue(0)))
        rhythm.addStretch()
        rhythm.addWidget(button('Сброс ритма',lambda:self.adjust([100,125,155,100,130,0,380])))
        for title in ['Саб-бас   35–80 Гц','Бас   80–180 Гц','Низкая середина   180–400 Гц','Середина   400–1000 Гц','Вокал   1–2.5 кГц','Атака   2.5–6 кГц','Верх   6–12 кГц']:
            control(bands,title,0,200,100,' %')
        bands.addStretch()
        line(bands,*[button(title,lambda values=values:self.adjust(values,7)) for title,values in [('Бас',[160,135,75,60,55,50,45]),('Вокал',[35,55,85,125,150,95,60]),('Ровно',[100]*7)]])
        self.ribbon=Ribbon()
        left.addWidget(self.ribbon)
        self.profile=label()
        line(left,label('СПЕКТР   /   Гц','hint'),None,self.profile)
        self.screen=Spectrum()
        left.addWidget(self.screen,1)
        line(left,label('РЕЖИМ СВЕТА','hint'),None,self.cycle,button('На экран  ·  F11',self.full))
        grid=QGridLayout()
        left.addLayout(grid)
        self.modes=[]
        for i,name in enumerate(MODES):
            b=button(name,lambda i=i:self.select(i))
            b.setCheckable(True)
            grid.addWidget(b,i//4,i%4)
            self.modes.append(b)
        left.addWidget(label('ИСТОЧНИК ЗВУКА','hint'))
        self.device=QComboBox()
        self.device.setMinimumWidth(300)
        self.device.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.reload=button('Обновить',self.devices)
        line(left,self.device,self.reload).setStretch(0,1)
        self.devices()
        right.addWidget(label('НАСТРОЙКИ СВЕТА','hint'))
        self.sliders=[]
        for name,lo,hi,val,unit in [('Яркость',0,200,160,''),('Чувствительность',30,200,100,' %'),('Затухание',200,3000,1200,' мс'),('Гамма',80,240,135,'')]:
            value=label()
            s=QSlider(Qt.Horizontal)
            s.setRange(lo,hi)
            s.valueChanged.connect(lambda n,v=value,u=unit,g=lo==80:v.setText(f'{n/100:.2f}' if g else str(n)+u))
            s.setValue(val)
            line(right,label(name),None,value)
            right.addWidget(s)
            self.sliders.append(s)
        self.balance=QCheckBox('Калибровка RGB   •   после ремонта')
        self.balance.setChecked(True)
        right.addWidget(self.balance)
        right.addStretch()
        right.addWidget(label('ЦВЕТ   /   STATIC И CUSTOM','hint'))
        self.wheel=Wheel(self.change)
        self.hex=label()
        row=line(right,self.wheel,None)
        tools=QVBoxLayout()
        row.addLayout(tools)
        tools.addWidget(self.hex)
        tools.addWidget(button('На весь свет',self.solid))
        tools.addWidget(button('Сброс цветов',self.reset))
        self.swatches=[button('',lambda i=i:self.pick(i)) for i in range(7)]
        for b in self.swatches: b.setFixedSize(34,30)
        line(right,*self.swatches)
        self.pick(0)
        self.presets=QComboBox()
        self.presets.setPlaceholderText('Пресеты')
        self.presets.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.presets.setMinimumWidth(115)
        self.saved={}
        line(side,self.presets,button('Сохранить',self.savePreset),button('Удалить',self.remove)).setStretch(0,1)
        self.presets.activated.connect(lambda i:self.load(self.saved[self.presets.itemText(i)]))
        self.auto=QCheckBox('Запускать с Windows')
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,runkey) as k:
                self.auto.setChecked(bool(winreg.QueryValueEx(k,'LumaStudio5')[0]))
        except OSError: pass
        self.auto.clicked.connect(self.startup)
        self.transport=QComboBox()
        self.transport.addItems(['Bluetooth LE','USB • COM9'])
        self.go=button('▶   Старт',lambda:self.start(False))
        self.go.setObjectName('go')
        self.preview=button('Предпросмотр',lambda:self.start(True))
        self.end=button('Стоп',self.stop)
        line(main,self.transport,button('Платы ESP',self.boards.show),self.go,self.preview,self.end,None,self.auto)
        self.cycle.currentIndexChanged.connect(lambda _:self.select(self.mode))
        self.select(0)
        source=config if config.exists() else folder/'settings.json'
        if source.exists():
            try:
                data=json.loads(source.read_text('utf8'))
                self.hub.selected=frozenset(data.get('boards',self.hub.selected))
                self.boards.aliases=data.get('aliases',{})
                self.hub.names.update(data.get('known',{}))
                self.autoble.setChecked(data.get('autoble',True))
                self.offset.setValue(data.get('offset',0))
                self.transport.setCurrentIndex(data.get('transport',0))
                self.balance.setChecked(data.get('balance',True))
                self.saved=data['presets']
                self.presets.addItems(self.saved.keys())
                self.presets.setCurrentIndex(-1)
                self.load(data['last'])
            except (ValueError,KeyError,TypeError,IndexError): pass
        self.mixer=Mixer(self,folder/'mixer.json')
        self.pages.addWidget(self.mixer)
        self.dropButton=button('White Drop  •  Выкл',lambda:self.white.show())
        self.white=DropDialog(self)
        self.home=Home(self)
        self.pages.addWidget(self.home)
        self.nav={}
        top=main.itemAt(0).layout()
        for pos,(i,name) in enumerate([(2,'Главная'),(1,'Pro • Микшер'),(0,'Studio')]):
            b=button(name,lambda i=i:self.page(i))
            b.setObjectName('nav');b.setCheckable(True)
            top.insertWidget(pos+1,b);self.nav[i]=b
        top.insertWidget(4,self.dropButton)
        self.lock=QCheckBox('Зафиксировать')
        self.lock.toggled.connect(self.freeze)
        options=data if 'data' in locals() and isinstance(data,dict) else {}
        self.fast=options.get('fast',False)
        self.lock.setChecked(options.get('locked',True))
        self.home.smooth.setValue(options.get('smooth',100))
        self.freeze(self.lock.isChecked())
        self.home.choose(options.get('preset5',0))
        for x,n in zip(self.white.sl,options.get('drop5',[])):x.setValue(n)
        self.syncButton=button('Синхронизация',self.syncDialog)
        self.syncButton.setToolTip('Задержка, блокировка и сброс настроек')
        main.itemAt(main.count()-1).layout().insertWidget(5,self.syncButton)
        self.page(2)
        self.transport.currentIndexChanged.connect(self.refreshMixer)
        for key,fn in [('T',self.tap),('Right',lambda:self.select((self.mode+1)%16)),('Left',lambda:self.select((self.mode-1)%16)),('Escape',lambda:self.mixer.finish() if self.mixer.drag else self.stop()),('Ctrl+Z',self.mixer.undo),('F11',self.full)]:
            shortcut=QShortcut(QKeySequence(key),self)
            shortcut.activated.connect(fn)
        self.hub.start()
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.start(20)
        self.tick()
    def refreshMixer(self):
        self.mixer.previous=None
        self.mixer.sync()
    def freeze(self,on):
        self.offset.setEnabled(not on and not self.fast)
        self.mixer.syncLocked=on
        if hasattr(self.mixer,'shift'):self.mixer.shift.setEnabled(not on)
        for b in self.offsetButtons:b.setEnabled(not on and not self.fast)
    def syncDialog(self):
        from PySide6.QtWidgets import QDialog
        d=QDialog(self);d.setWindowTitle('Отклик света')
        v=QVBoxLayout(d);v.setSpacing(12);v.setContentsMargins(22,20,22,20)
        v.addWidget(label('Начните с нулевой поправки. Сдвиги лент настраиваются отдельно в Pro.'))
        v.addWidget(label('Свет спешит — добавьте 10 мс. Отстаёт — убавьте 10 мс.'))
        v.addWidget(label('При нулевом буфере ускорить свет можно короткой атакой в Pro.','hint'))
        v.addWidget(label(f'Профиль AIWA  {AIWA_MS} мс    /    Анализ  ~60 мс    /    BLE  ~{BLE_MS} мс','hint'))
        s=QSlider(Qt.Horizontal);s.setRange(-500,650)
        val=label()
        s.valueChanged.connect(self.offset.setValue)
        self.offset.valueChanged.connect(s.setValue)
        def update():
            val.setText(f'Поправка {s.value():+d} мс   •   '+(f'Буфер {self.worker.delay} мс' if self.worker else 'Буфер виден при запуске'))
        t=QTimer(d);t.timeout.connect(update);t.start(100)
        s.setValue(self.offset.value());update()
        v.addWidget(val);v.addWidget(s)
        a=button('−10 мс',lambda:s.setValue(s.value()-10))
        b=button('+10 мс',lambda:s.setValue(s.value()+10))
        lock=QCheckBox('Фиксировать общий и индивидуальные сдвиги')
        fast=QCheckBox('Быстрый • без общего буфера')
        fast.setChecked(self.fast)
        v.addWidget(fast)
        def freeze(on):
            self.lock.setChecked(on);self.freeze(on)
            fast.setEnabled(not on)
            for x in (a,b,s):x.setEnabled(not on and not fast.isChecked())
        fast.toggled.connect(lambda on:(setattr(self,'fast',on),freeze(lock.isChecked())))
        lock.toggled.connect(freeze);lock.setChecked(self.lock.isChecked())
        freeze(lock.isChecked())
        def resetTiming():
            fast.setChecked(False);s.setValue(0)
            for r in self.mixer.rows.values():r['delay']=0
            self.mixer.rebuild()
            lock.setChecked(True)
        line(v,a,button('Сброс сдвигов',resetTiming),b,lock)
        line(v,button('Вернуть стандартные настройки…',lambda:self.defaults(d)),None,button('Готово',d.accept))
        d.exec();d.deleteLater()
    def defaults(self,d):
        from PySide6.QtWidgets import QMessageBox
        if self.worker:
            QMessageBox.information(d,'Отклик','Сначала остановите передачу или предпросмотр.');return
        if QMessageBox.question(d,'Сброс','Сбросить свет, White Drop и задержки? Дорожки, карточки, калибровка и сохранённые пресеты останутся.')!=QMessageBox.Yes:return
        self.load([0,[160,100,1200,135],colors,self.device.currentData()])
        self.fast=False;self.offset.setValue(0);self.lock.setChecked(True)
        self.white.active.setChecked(False)
        for x,n in zip(self.white.sl,[75,280,76,7]):x.setValue(n)
        self.home.choose(0);self.home.smooth.setValue(100)
        for r in self.mixer.rows.values():r['delay']=0
        self.mixer.rebuild();self.mixer.changed()
        self.persist();d.accept()
    def page(self,i):
        self.pages.setCurrentIndex(i)
        for k,b in self.nav.items():b.setChecked(i==k)
        self.home.showing=False
        self.dropButton.setEnabled(i!=0)
    def outputModel(self):
        i=self.pages.currentIndex()
        if not i:return None
        return dict(self.home.model() if i==2 else self.mixer.model,white=self.white.settings())
    def full(self):
        self.projector.showFullScreen()
        self.projector.activateWindow()
    def adjust(self,values,start=0):
        for s,n in zip(self.knobs[start:],values): s.setValue(n)
    def tap(self):
        now=time.monotonic()
        if self.taps and now-self.taps[-1]>1.15: self.taps.clear()
        self.taps.append(now)
        if len(self.taps)>1:
            self.knobs[5].setValue(round(60/max(.3,np.median(np.diff(self.taps)))))
    def devices(self):
        old=self.device.currentData()
        self.device.clear()
        self.device.addItem('Выход Windows по умолчанию','')
        try:
            for sp in sc.all_speakers(): self.device.addItem(sp.name,str(sp.id))
        except Exception as e: self.status.setText(str(e)[:45])
        self.device.setCurrentIndex(max(0,self.device.findData(old)))
    def select(self,i):
        self.mode=i
        self.next_change=time.monotonic()
        if i in (11,12): self.tabs.setCurrentIndex(0)
        for j,b in enumerate(self.modes): b.setChecked(j==i)
        if i==11: self.pick(0)
    def pick(self,i):
        self.slot=i
        self.wheel.col=QColor(self.palette[i])
        self.wheel.update()
        self.hex.setText(f'{i+1}   {self.palette[i].upper()}')
        for j,b in enumerate(self.swatches):
            border='2px solid white' if i==j else 'none'
            b.setStyleSheet(f'background:{self.palette[j]};border:{border};')
    def change(self,c):
        self.palette[self.slot]=c.name()
        if self.mode!=12 and (self.mode!=11 or self.slot): self.select(12 if self.slot else 11)
        self.pick(self.slot)
    def solid(self):
        self.palette[0]=self.palette[self.slot]
        self.select(11)
    def reset(self):
        self.palette=colors.copy()
        self.pick(0)
    def values(self):
        return [self.mode,[s.value() for s in self.sliders],self.palette.copy(),self.device.currentData(),[s.value() for s in self.knobs]]
    def params(self):
        mode,(br,g,f,y),pal,_,options=self.values()
        if options[5]<55: options[5]=0
        return mode,br,g/100,f/1000,y/100,np.array([QColor(c).getRgb()[:3] for c in pal])/255,options
    def load(self,data):
        m,vals,pal,dev,*extra=data
        self.adjust(extra[0] if extra else [100,125,155,100,130,0,380]+[100]*7)
        self.palette=pal.copy()
        self.pick(0)
        self.select(m)
        for s,v in zip(self.sliders,vals): s.setValue(v)
        if not self.worker: self.device.setCurrentIndex(max(0,self.device.findData(dev)))
    def persist(self):
        tmp=config.with_suffix('.tmp')
        tmp.write_text(json.dumps(dict(fast=self.fast,locked=self.lock.isChecked(),smooth=self.home.smooth.value(),preset5=self.home.index,drop5=[s.value() for s in self.white.sl],autoble=self.autoble.isChecked(),boards=sorted(self.hub.selected),aliases=self.boards.aliases,known={k:v for k,v in self.hub.names.copy().items() if k in self.hub.selected or k in self.boards.aliases},transport=self.transport.currentIndex(),offset=self.offset.value(),last=self.values(),presets=self.saved,balance=self.balance.isChecked())),'utf8')
        try: tmp.replace(config)
        except PermissionError: config.write_bytes(tmp.read_bytes())
    def savePreset(self):
        name,ok=QInputDialog.getText(self,'Сохранить','Имя пресета')
        name=name.strip()
        if ok and name:
            if name not in self.saved: self.presets.addItem(name)
            self.saved[name]=self.values()
            self.presets.setCurrentText(name)
            self.persist()
    def remove(self):
        name=self.presets.currentText()
        if name in self.saved:
            del self.saved[name]
            self.presets.removeItem(self.presets.currentIndex())
            self.presets.setCurrentIndex(-1)
            self.persist()
    def startup(self,enabled):
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER,runkey) as k:
                if enabled: winreg.SetValueEx(k,'LumaStudio5',0,winreg.REG_SZ,f'"{sys.executable}" --connect')
                else: winreg.DeleteValue(k,'LumaStudio5')
        except OSError as e:
            self.auto.setChecked(not enabled)
            QMessageBox.warning(self,'Автозапуск',str(e))
    def start(self,preview):
        if self.worker: return
        self.home.showing=False
        self.home.apply.setEnabled(False)
        for b in self.home.demoButtons:b.setEnabled(False)
        self.worker=Stream(self.params(),self.device.currentData(),preview,self.transport.currentIndex()==0,self.hub)
        self.worker.fast=self.fast
        self.worker.offset=self.offset.value()
        self.worker.balance=self.balance.isChecked()
        self.worker.model=self.outputModel()
        self.worker.noGreen=frozenset(self.mixer.noGreen)
        self.worker.start()
    def stop(self):
        if self.home.showing:self.home.caption.setText('Демо остановлено')
        self.home.showing=False
        if self.worker: self.worker.stop.set()
    def tick(self):
        w=self.worker
        if self.pages.currentIndex()==1:self.mixer.updateFrame(w)
        else:
            self.mixer.sync()
            if w:w.identify=None
        if self.pages.currentIndex()==2:self.home.tick(w)
        self.syncButton.setText('Отклик  ·  '+(str(w.delay)+' мс' if w else ('Быстрый' if self.fast else 'Авто' if not self.offset.value() else f'{self.offset.value():+d} мс')))
        if w:
            w.model=self.outputModel()
            w.noGreen=frozenset(self.mixer.noGreen)
            w.params=self.params()
            w.fast=self.fast
            w.offset=self.offset.value()
            self.timing.setText(f'Буфер света   {w.delay} мс')
            w.balance=self.balance.isChecked()
            self.status.setText(w.status)
            if w.frame:
                self.screen.frame=w.frame
                self.profile.setToolTip('Процент показывает выраженность периодического ритма')
                self.profile.setText(('AUTO   /   '+w.frame[-1]) if not self.mode else MODES[self.mode])
            if not w.is_alive():
                self.worker=None
                self.status.setText('Остановлено' if w.stop.is_set() else w.status)
                self.screen.frame=((0,0,0),np.zeros(7),0,np.zeros(3),0,'')
                self.profile.clear()
                if self.exiting: self.close()
        interval=[0,15,30,60][self.cycle.currentIndex()]
        if not w: self.next_change=time.monotonic()
        if interval and time.monotonic()-self.next_change>=interval:
            sequence=[1,13,7,5,14,3,10,6,2,15,8,4,9]
            self.select(sequence[(sequence.index(self.mode)+1)%len(sequence)] if self.mode in sequence else 1)
        self.projector.rgb=self.screen.frame[0]
        self.projector.update()
        self.ribbon.samples.append(self.screen.frame[0])
        self.ribbon.update()
        self.screen.update()
        for b in (self.transport,self.reload,self.device,self.go,self.preview): b.setEnabled(not self.worker)
        self.end.setEnabled(bool(self.worker) or self.home.showing)
    def closeEvent(self,event):
        if self.worker:
            self.exiting=True
            self.stop()
            event.ignore()
        else:
            self.projector.hide()
            self.mixer.save()
            self.hub.done.set()
            self.hub.join(1.5)
            self.persist()
            event.accept()
            QApplication.quit()

if __name__=='__main__':
    app=QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setStyleSheet(style)
    app.setWindowIcon(QIcon(str(Path(__file__).with_name('luma.ico'))))
    win=Window()
    win.show()
    if '--pro' in sys.argv or ('--demo' not in sys.argv and '--check' not in sys.argv and (folder/'link.json').is_file()):win.page(1)
    if '--demo' in sys.argv:win.home.demo(0)
    elif '--connect' in sys.argv:
        win.start(False)
    if '--check' in sys.argv or '--check-ble' in sys.argv:
        ble='--check-ble' in sys.argv
        win.transport.setCurrentIndex(0)
        win.start(not ble)
        def check():
            (folder/'check.txt').write_text(str((win.worker.status,win.worker.frame is not None)),'utf8')
            win.mixer.select('MAIN',win.mixer.rows['MAIN']['cards'][0] if win.mixer.rows['MAIN']['cards'] else None)
            win.grab().save(str(folder/'check.png'))
            win.page(1);app.processEvents()
            win.grab().save(str(folder/'rhythm.png'))
            win.close()
        QTimer.singleShot(11500 if ble else 2400,check)
    sys.exit(app.exec())





























