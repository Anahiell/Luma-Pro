import math,time,copy
from types import SimpleNamespace
import numpy as np
from PySide6.QtCore import Qt,QPointF,QRectF,QTimer
from PySide6.QtGui import QPainter,QPainterPath,QPen,QColor,QLinearGradient,QRadialGradient,QFont
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QSlider,QFrame,QDialog,QCheckBox,QComboBox,QSizePolicy)
from mixengine import track,MixerDSP
from stream import corrected
from engine import Engine,DT
from mixer import row,text,button,slider

PRESETS=[
('Techno','#4bf2cf','#566aff',[5,2,4],24,145),
('Bass','#ff577a','#ff853f',[1,0,2],15,220),
('Ambient','#ae91ff','#4992ff',[9,8,7],310,1250),
('Party','#ff68d9','#51e4fd',[5,3,10],30,220),
('Rock','#ffbb57','#ff475c',[6,2,3],21,300)]
SHOWS=[
('Rebel Paris','Hotline Miami × Cyberpunk 2077',3,'#ff468b','#ffe941'),
('End of Line','Daft Punk · Slowed',2,'#21dfff','#2964ff'),
('Технокамикадзе','RAM feat. Suaalma',1,'#ff353e','#ed8b2c'),
('Gubq Te Bavno','Gergana · Gavrail’s Forbidden Mix',0,'#e68aff','#57ffd1')]
STYLE="""
QWidget {background:#0b0e16;color:#e8ecfa;font:13px 'Segoe UI';}
QWidget#panel,QFrame#panel {background:#141a28;border:1px solid #252e40;border-radius:15px;}
QLabel {background:transparent;}
QLabel#section {color:#a1aec8;font:bold 11px 'Segoe UI';letter-spacing:1px;}
QLabel#wordmark {font:bold 23px 'Segoe UI';letter-spacing:3px;color:#75f3d0;}
QPushButton {padding:7px 11px;border-radius:8px;font-weight:600;}
QPushButton#nav {padding:9px 16px;border:none;background:#171d2a;color:#aab8d2;}
QPushButton#nav:checked {background:#233e41;color:#74f6d2;}
QPushButton#nav:hover {background:#2b3849;}
QPushButton#drop:checked {color:#101829;background:#ecf4ff;}
QPushButton#go {background:#62f1c8;color:#071414;font-weight:bold;padding:9px 17px;}
QPushButton#go:disabled {background:#1c302f;color:#759995;}
QComboBox {padding:7px 12px;}
QComboBox QAbstractItemView {selection-background-color:#354962;}
QSlider {background:transparent;min-height:17px;}
QSlider::handle:horizontal {width:13px;border-radius:6px;margin:-4px 0;}
QScrollArea {border:0;}
QToolTip {color:#ffffff;background:#26344a;border:1px solid #50637e;padding:5px;}
"""
def caption(s):
    a=QLabel(s);a.setObjectName('section');return a
def panel():
    w=QFrame();w.setObjectName('panel')
    layout=QVBoxLayout(w);layout.setContentsMargins(18,14,18,14)
    return w,layout
def font(size,bold=False):
    f=QFont('Segoe UI');f.setPixelSize(size);f.setBold(bold);return f
def tint(color,a):
    c=QColor(color);c.setAlpha(a);return c

class Tile(QPushButton):
    def __init__(self,index,show=False):
        super().__init__()
        self.i,self.demo=index,show
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(125,69 if show else 100)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.setFixedHeight(72 if show else 107)
        self.setAccessibleName((SHOWS if show else PRESETS)[index][0])
        if show:self.setToolTip(SHOWS[index][1]+' • Световое демо без звука')
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        w,h=self.width(),self.height()
        i=self.i
        if self.demo:name,sub,_,c,d=SHOWS[i]
        else:name,c,d,*_=PRESETS[i]
        path=QPainterPath();path.addRoundedRect(QRectF(1,1,w-2,h-2),12,12)
        p.setClipPath(path)
        p.fillPath(path,QColor('#171e2e' if self.underMouse() else '#131927'))
        grad=QLinearGradient(0,h,w,0)
        grad.setColorAt(0,tint(c,42 if self.isChecked() else 9));grad.setColorAt(1,tint(d,71 if self.isChecked() else 28))
        p.fillPath(path,grad)
        if self.demo:
            p.setPen(QColor(c));p.setFont(font(11,True));p.drawText(12,18,'0'+str(i+1)+'   /   '+('ИГРАЕТ' if self.isChecked() else 'ДЕМО'))
            p.setFont(font(14,True));p.setPen(QColor('#f0f3ff'))
            p.drawText(12,39,p.fontMetrics().elidedText(name,Qt.ElideRight,w-22))
            p.setFont(font(11));p.setPen(QColor('#a9b5ce'))
            p.drawText(12,57,p.fontMetrics().elidedText(sub,Qt.ElideRight,w-21))
        else:
            g=QLinearGradient(0,0,w,0);g.setColorAt(0,QColor(c));g.setColorAt(1,QColor(d))
            p.setPen(QPen(g,2))
            for j in range(10):
                q=QPainterPath()
                for x in range(-2,w+4,2):
                    t=x/w
                    v=[math.sin(t*14+j*.24)*math.sin(t*4),math.sin(9*t+j*.1)*(.35+abs(math.cos(5*t))),
                       math.cos(5*t+j*.21),math.sin(22*t+j*.32)*math.cos(7*t),math.asin(math.sin(t*26+j*.4))*.8][i]
                    y=32+j*1.6+v*15
                    if x==-2:q.moveTo(x,y)
                    else:q.lineTo(x,y)
                p.setOpacity(.22+.07*j);p.drawPath(q)
            p.setOpacity(1)
            p.setFont(font(17,True));p.setPen(QColor('#f4f6ff'));p.drawText(14,h-15,name)
            if self.isChecked():
                p.setBrush(QColor(c));p.setPen(Qt.NoPen);p.drawEllipse(QPointF(w-20,h-21),4,4)
        p.setClipping(False);p.setBrush(Qt.NoBrush);p.setPen(QPen(QColor(c if self.isChecked() else '#334059'),2 if self.isChecked() else 1));p.drawPath(path)

class Scope(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(174)
        self.v=np.zeros(7);self.title='';self.colors=['#4bf2cf','#566aff'];self.mode='';self.bpm=0
        self.lamps=[]
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        w,h=self.width(),self.height()
        q=QPainterPath();q.addRoundedRect(QRectF(0,0,w,h),16,16);p.setClipPath(q)
        p.fillPath(q,QColor('#101827'))
        for i,col in enumerate(self.colors):
            radial=QRadialGradient(w*(.23+.55*i),h*.63,w*.54)
            radial.setColorAt(0,tint(col,36+int(35*self.v[i*4])));radial.setColorAt(1,tint(col,0));p.fillPath(q,radial)
        p.setPen(QColor('#99aec6'));p.setFont(font(11,True));p.drawText(20,23,self.mode)
        p.setFont(font(23,True));p.setPen(QColor('white'));p.drawText(20,52,self.title)
        p.setFont(font(15,True));p.drawText(QRectF(w-146,15,126,25),Qt.AlignRight|Qt.AlignVCenter,str(self.bpm or '—')+' BPM')
        g=QLinearGradient(0,0,w,0);g.setColorAt(0,QColor(self.colors[0]));g.setColorAt(1,QColor(self.colors[1]))
        levels=np.interp(np.linspace(0,6,77),np.arange(7),self.v)
        p.setPen(Qt.NoPen);p.setBrush(g)
        dx=(w-40)/77
        for j,y in enumerate(levels):
            size=3+(h-106)*float(y)*(.58+.42*abs(math.sin(j*5.31)))
            p.drawRoundedRect(QRectF(20+j*dx,(h+18-size)/2,dx*.64,size),2,2)
        lamps=self.lamps[:5]
        for j,(name,rgb) in enumerate(lamps):
            width=(w-38)/len(lamps)
            x=20+j*width
            p.setPen(Qt.NoPen);p.setBrush(QColor(*map(int,rgb)))
            p.drawRoundedRect(QRectF(x,h-30,39,16),5,5)
            p.setFont(font(12));p.setPen(QColor('#dce5fa'));p.drawText(int(x+46),h-17,p.fontMetrics().elidedText(name,Qt.ElideRight,int(width-50)))

class DropDialog(QDialog):
    def __init__(self,host):
        super().__init__(host)
        self.setWindowTitle('White Drop')
        self.setMinimumWidth(375)
        v=QVBoxLayout(self);v.setContentsMargins(21,19,21,19);v.setSpacing(9)
        v.addWidget(caption('WHITE DROP   /   ОБЩАЯ ВСПЫШКА'))
        desc=text('Краткая белая вспышка при резком росте энергии музыки. Не включайте при чувствительности к вспышкам.',True)
        desc.setWordWrap(True);v.addWidget(desc)
        self.active=QCheckBox('Включить White Drop')
        v.addWidget(self.active)
        self.sl=[]
        for title,lo,hi,val,unit in [('Интенсивность',5,100,75,' %'),('Длительность',90,1100,280,' мс'),('Порог',25,100,76,' %'),('Минимальная пауза',2,45,7,' с')]:
            self.sl.append(slider(v,title,val,lo,hi,unit,lambda n:None))
        self.test=0
        self.active.toggled.connect(lambda x:host.dropButton.setText('White Drop  •  '+('Вкл' if x else 'Выкл')))
        self.tryButton=button('Проба на главной',lambda:host.home.pulse())
        row(v,self.tryButton,button('Готово',self.accept))
    def showEvent(self,event):
        self.tryButton.setEnabled(not self.parent().worker or self.parent().pages.currentIndex()==2)
    def settings(self):
        return (self.active.isChecked(),*[s.value() for s in self.sl],self.test)



class Home(QWidget):
    def __init__(self,host):
        super().__init__()
        self.host=host
        self.index=0;self.showcase=None;self.showing=False;self.previewStart=0;self.flashAt=-100
        self.cache=None;self.data=None
        root=QVBoxLayout(self);root.setContentsMargins(0,8,0,6);root.setSpacing(12)
        row(root,caption('СТИЛЬ СВЕТА'),None,text('Выберите один из пяти пресетов',True))
        self.tiles=[Tile(i) for i in range(5)]
        for i,b in enumerate(self.tiles):b.clicked.connect(lambda _,i=i:self.choose(i))
        row(root,*self.tiles)
        center=QHBoxLayout();center.setSpacing(15);root.addLayout(center,1)
        self.scope=Scope()
        center.addWidget(self.scope,7)
        controls,v=panel();controls.setMinimumWidth(296)
        v.setSpacing(6)
        center.addWidget(controls,3)
        v.addWidget(caption('УПРАВЛЕНИЕ'))
        for i,desc in enumerate(['Яркость','Чувствительность']):
            src=host.sliders[i]
            w=slider(v,desc,src.value(),src.minimum(),src.maximum(),'' if i==0 else ' %',src.setValue)
            src.valueChanged.connect(w.setValue)
        self.smooth=slider(v,'Плавность',100,10,250,' %',lambda n:None)
        self.source=QComboBox()
        self.source.setMinimumContentsLength(12)
        self.source.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.source.activated.connect(host.device.setCurrentIndex)
        self.refresh()
        row(v,self.source,button('↻',self.reload)).setStretch(0,1)
        self.demoButtons=[Tile(i,True) for i in range(4)]
        for i,b in enumerate(self.demoButtons):b.clicked.connect(lambda _,i=i:self.demo(i))
        self.caption=text('Без звука • только экран',True)
        self.apply=button('Использовать со звуком Windows',self.live)
        self.apply.setEnabled(False)
        row(root,caption('СВЕТОВЫЕ ДЕМО'),self.caption,None,self.apply)
        row(root,*self.demoButtons)
        self.choose(0)
    def refresh(self):
        self.source.clear()
        for i in range(self.host.device.count()):self.source.addItem(self.host.device.itemText(i))
        self.source.setCurrentIndex(self.host.device.currentIndex())
    def reload(self):
        if not self.host.worker:self.host.devices();self.refresh()
    def choose(self,i):
        self.index=i;self.showcase=None;self.showing=False;self.cache=None
        self.caption.setText('Без звука • только экран')
        self.apply.setEnabled(False)
        for j,b in enumerate(self.tiles):b.setChecked(i==j)
        for b in self.demoButtons:b.setChecked(False)
    def demo(self,i):
        self.choose(SHOWS[i][2]);self.showcase=i
        self.demoButtons[i].setChecked(True)
        self.showing=True;self.previewStart=time.monotonic()
        self.dsp=MixerDSP();self.e=Engine();self.cache=None
        self.apply.setEnabled(True)
        self.caption.setText('Сценарий без аудио • 24 с')
    def live(self):
        self.showing=False
        self.apply.setEnabled(False)
        self.caption.setText('Палитра выбрана • запустите трек в Windows')
        if not self.host.worker:self.host.start(True)
    def pulse(self):
        self.host.white.accept()
        if self.host.worker and self.host.pages.currentIndex()!=2:return
        self.host.page(2)
        self.flashAt=time.monotonic()
    def model(self):
        m=self.host.mixer
        sig=(self.index,self.showcase,self.smooth.value(),id(m.model))
        if self.cache!=sig:
            self.cache=sig
            name,c,d,kinds,attack,release=PRESETS[self.index]
            if self.showcase is not None:c,d=SHOWS[self.showcase][3:]
            rows={'MAIN':track('MAIN',[])}
            for j,(key,source) in enumerate(m.model['tracks'].items()):
                if key=='MAIN':continue
                r=track(source['name'],kinds)
                for k in ('trim','delay','white','mute','solo'): 
                    if k in source:r[k]=source[k]
                for n,item in enumerate(r['cards']):
                    item.update(color=(c,d)[(n+j)%2],attack=attack,release=release,amount=[78,62,38][n])
                rows[key]=r
            self.data=dict(tracks=rows,blackout=m.model['blackout'],smooth=self.smooth.value()/100)
        return self.data
    def tick(self,w):
        now=time.monotonic()
        for b in self.demoButtons:b.setEnabled(not w)
        self.source.setEnabled(not w)
        if self.source.currentIndex()!=self.host.device.currentIndex():self.source.setCurrentIndex(self.host.device.currentIndex())
        scope=self.scope
        name,c,d=PRESETS[self.index][:3]
        if self.showcase is not None:
            name,_,_,c,d=SHOWS[self.showcase]
        scope.title=name
        scope.colors=[c,d]
        model=self.model()
        data={}
        scope.mode='ГОТОВО   /   ВЫБЕРИТЕ ИСТОЧНИК'
        scope.bpm=0
        scope.v=np.zeros(7)
        if self.showing:
            t=now-self.previewStart
            j=self.showcase
            e=self.e
            rate=[2.1,1.05,2.4,1.75][j]
            e.quiet=0;e.clock=t*rate;e.phase=t;e.time=t;e.gate=min(1.,t/.6,max(0.,24-t))
            e.punch=e.flash=math.exp(-6*(e.clock%1))
            e.drop=math.exp(-4*max(0,t-14)) if t>=14 else 0
            e.drums=np.array([e.flash,math.exp(-6*((e.clock+.5)%2)),math.exp(-5*((e.clock*2)%1))])
            power=.55+.3*math.sin(t*.8)**2 if t<12 else (.24 if t<14 else .96)
            e.mix=np.clip((.46+.33*np.sin(t*np.arange(1,8)*.8+j)+e.flash*.42)*power,0,1)
            e.volume=e.loud=power;e.slow=.5;e.note=(t/14)%1;e.bpm=round(60*rate)
            demo=dict(model)
            demo['white']=self.host.white.settings()
            for _ in range(3):
                data=self.dsp.render(demo,e,(0,0,0),self.host.sliders[0].value(),1.1,now,0,corrected)
            scope.v=e.mix
            scope.mode=f'ДЕМО   /   ТОЛЬКО ЭКРАН     {int(t):02d} / 24 с'
            if t>=24:
                self.showing=False
                self.caption.setText('Демо завершено • палитра выбрана')
        elif w and w.frame:
            scope.v=w.frame[1];scope.bpm=w.frame[2];data=w.outputs
            scope.mode='СИСТЕМНЫЙ ЗВУК   /   '+('ПРЕДПРОСМОТР' if w.preview else 'ПЕРЕДАЧА')
        scope.lamps=[(r['name'],data.get(k,(0,0,0))) for k,r in model['tracks'].items() if k!='MAIN']
        u=(now-self.flashAt)*1000/self.host.white.sl[1].value()
        if u<1:
            val=int(235*self.host.white.sl[0].value()/100*min(1,u*9,(1-u)*1.6))
            scope.lamps=[(n,(val,val,val)) for n,_ in scope.lamps]
            scope.colors=['#eeeeff','#ffffff']
            scope.mode='WHITE DROP   /   ПРОБА НА ЭКРАНЕ'
        scope.update()





