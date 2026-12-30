import json,copy,time
from pathlib import Path
from uuid import uuid4
from PySide6.QtCore import Qt,QMimeData,QTimer,QPoint,QEvent
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QDrag,QColor,QPainter
from PySide6.QtWidgets import (QWidget,QPushButton,QLabel,QHBoxLayout,QVBoxLayout,QScrollArea,QSlider,
    QSpinBox,QComboBox,QColorDialog,QInputDialog,QFrame,QMessageBox,QCheckBox,QSizePolicy)
from mixengine import FX,BLENDS,card,track
from radio import FIRST

MIME='application/x-luma-card'
def text(s,dim=False):
    a=QLabel(s)
    if dim:a.setStyleSheet('color:#94a6c4;font-size:12px')
    return a
def button(s,action):
    a=QPushButton(s)
    a.clicked.connect(lambda:action())
    a.setCursor(Qt.PointingHandCursor)
    return a
def row(layout,*items):
    box=QHBoxLayout()
    layout.addLayout(box)
    for x in items:
        if x is None:box.addStretch()
        else:box.addWidget(x)
    return box
def clear(layout):
    while layout.count():
        item=layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():clear(item.layout())
def slider(layout,title,value,lo,hi,unit,fn):
    val=text('')
    s=QSlider(Qt.Horizontal)
    s.setRange(lo,hi)
    s.setValue(value)
    def show(n):val.setText(str(n)+unit)
    show(value)
    s.valueChanged.connect(show)
    s.valueChanged.connect(fn)
    row(layout,text(title,True),None,val)
    layout.addWidget(s)
    return s
class Chip(QPushButton):
    def __init__(self,c,src,fn):
        super().__init__(FX[c['kind']] if not src else ('○  ' if c['mute'] else '')+FX[c['kind']]+'\n'+str(c['amount'])+' %')
        self.payload=[src,c['id'],c['kind']]
        self.setCursor(Qt.OpenHandCursor)
        self.setFixedHeight(56 if src else 29)
        if src:self.setMinimumWidth(94)
        color='#596278' if c['mute'] else c['color']
        self.setStyleSheet('QPushButton{background:#202a3d;border:1px solid #2c394f;border-left:4px solid '+color+';border-radius:6px;padding:4px;text-align:left} QPushButton:hover{background:#364761}')
        self.clicked.connect(lambda:fn())
    def mousePressEvent(self,e):
        self.origin=e.globalPosition().toPoint()
        self.moving=False
        super().mousePressEvent(e)
    def mouseMoveEvent(self,e):
        if not (e.buttons()&Qt.LeftButton):return
        pos=e.globalPosition().toPoint()
        if not self.moving and (pos-self.origin).manhattanLength()>=6:
            self.moving=True
            self.setDown(False)
            self.window().mixer.beginDrag(self)
        if self.moving:
            self.window().mixer.slide(pos)
        else:super().mouseMoveEvent(e)
    def mouseReleaseEvent(self,e):
        if getattr(self,'moving',False):
            self.moving=False
            self.setDown(False)
            self.window().mixer.finish(e.globalPosition().toPoint(),bool(e.modifiers()&Qt.ControlModifier))
        else:super().mouseReleaseEvent(e)

class Lane(QFrame):
    def __init__(self,m,key):
        super().__init__()
        self.m,self.key=m,key
        self.setObjectName('lane')

class LiveMeter(QWidget):
    def __init__(self):
        super().__init__()
        self.values=[0]*7
        self.setFixedHeight(38)
        self.setMinimumWidth(140)
    def paintEvent(self,event):
        p=QPainter(self)
        w=self.width()/7
        for i,col in enumerate(['#ff4972','#ff9052','#ffd455','#59e2a8','#45dbff','#9681ff','#eb83f9']):
            p.fillRect(int(i*w),0,int(w)-4,36,QColor('#1e293b'))
            for n in range(round(9*self.values[i])):
                p.fillRect(int(i*w),33-4*n,int(w)-4,3,QColor(col))

class Mixer(QWidget):
    def __init__(self,host,path):
        super().__init__()
        self.host,self.path=host,path
        self.setStyleSheet('QFrame#lane{background:#151e30;border-radius:12px} QFrame#lane QLabel,QFrame#lane QSlider{background:transparent} QScrollArea{border:0} QScrollBar:vertical{width:9px} QScrollBar:horizontal{height:9px}')
        self.rows={'MAIN':track('MAIN',[8,6]),FIRST:track('Лента 1',[0,2]),'v-2':track('Лента 2',[5,4])}
        self.rows['MAIN']['level']=42
        self.rows[FIRST]['cards'][1]['color']='#ffaf42'
        self.rows['v-2']['cards'][0]['color']='#40cbff'
        self.rows['v-2']['cards'][1]['color']='#8e68ff'
        self.scenes={}
        self.noGreen={FIRST}
        self.identify=None
        self.current=FIRST
        self.pick=None
        self.black=False
        self.previous=None
        self.drag=None
        self.lanes={}
        self.scrollTimer=QTimer(self)
        self.scrollTimer.timeout.connect(self.scrollEdge)
        self.undoStack=[]
        self.saveTimer=QTimer(self)
        self.saveTimer.setSingleShot(True)
        self.saveTimer.timeout.connect(self.save)
        if path.exists():
            obj=json.loads(path.read_text('utf8'))
            self.rows=obj['rows']
            self.scenes=obj['scenes']
            self.noGreen=set(obj.get('noGreen',[FIRST]))
        self.unique()
        root=QVBoxLayout(self)
        root.setContentsMargins(0,0,0,0)
        self.meter=text('— BPM')
        self.vu=LiveMeter()
        self.scene=QComboBox()
        self.scene.setMinimumWidth(135)
        self.scene.setPlaceholderText('Сцены')
        self.scene.addItems(list(self.scenes))
        self.scene.setCurrentIndex(-1)
        self.scene.activated.connect(self.load)
        self.cut=button('Blackout',self.blackout)
        self.cut.setCheckable(True)
        self.cut.setStyleSheet('QPushButton:checked{background:#ff537b;color:#190e17}')
        self.master=QSlider(Qt.Horizontal)
        self.master.setRange(0,200)
        self.master.setFixedWidth(96)
        self.master.setValue(host.sliders[0].value())
        self.master.valueChanged.connect(host.sliders[0].setValue)
        host.sliders[0].valueChanged.connect(self.master.setValue)
        row(root,self.meter,self.vu,None,text('Яркость',True),self.master,self.cut,self.scene,button('Сохранить',self.store),button('＋ Дорожка',self.virtual))
        body=QHBoxLayout()
        root.addLayout(body,1)
        lib=QWidget()
        lib.setFixedWidth(148)
        left=QVBoxLayout(lib)
        left.setContentsMargins(0,4,8,2)
        left.setSpacing(4)
        left.addWidget(text('ЭФФЕКТЫ',True))
        for i in range(len(FX)):
            left.addWidget(Chip(card(i),'',lambda i=i:self.drop(self.current,'','',i,999,False)))
        left.addStretch()
        body.addWidget(lib)
        middle=QVBoxLayout()
        body.addLayout(middle,1)
        self.help=text('Тяни — перенос   •   Ctrl — копия   •   Esc — отмена',True)
        row(middle,self.help,None,button('↶ Отменить',self.undo))
        sc=QScrollArea()
        self.sc=sc
        sc.setWidgetResizable(True)
        self.container=QWidget()
        self.stack=QVBoxLayout(self.container)
        self.stack.setContentsMargins(0,4,4,0)
        sc.setWidget(self.container)
        middle.addWidget(sc)
        self.side=QVBoxLayout()
        props=QWidget()
        props.setMinimumWidth(243)
        props.setLayout(self.side)
        self.side.setContentsMargins(10,4,0,0)
        self.side.setSpacing(6)
        inspector=QScrollArea();inspector.setWidgetResizable(True)
        inspector.setFixedWidth(278);inspector.setWidget(props)
        body.addWidget(inspector)
        self.sync()
    def unique(self):
        for r in self.rows.values():
            kinds=set()
            keep=[]
            for c in r['cards']:
                if c['kind'] not in kinds:
                    kinds.add(c['kind'])
                    keep.append(c)
            r['cards']=keep
    def mark(self):
        self.undoStack=(self.undoStack+[copy.deepcopy(self.rows)])[-30:]
    def undo(self):
        if not self.undoStack:return
        self.rows=self.undoStack.pop()
        self.previous=self.pick=None
        self.sync()
    def beginDrag(self,chip):
        self.drag=chip.payload
        self.ghost=QLabel(self)
        self.ghost.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.ghost.setPixmap(chip.grab())
        self.ghost.adjustSize()
        self.ghost.show()
        self.ghost.raise_()
        self.guide=QFrame(self)
        self.guide.setStyleSheet('background:#70ffcb;border-radius:2px')
        self.guide.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.point=chip.origin
        self.scrollTimer.start(35)
    def locate(self,pos):
        view=self.sc.viewport()
        p=view.mapFromGlobal(pos)
        if not view.rect().contains(p):return None
        for key,lane in self.lanes.items():
            local=lane.mapFromGlobal(pos)
            if not lane.rect().adjusted(-6,-4,6,4).contains(local):continue
            inner=lane.strip.widget()
            x=inner.mapFromGlobal(pos).x()
            chips=inner.findChildren(Chip)
            idx=sum(ch.geometry().center().x()<x for ch in chips)
            edge=chips[idx].x()-4 if idx<len(chips) else (chips[-1].geometry().right()+3 if chips else 3)
            return key,idx,inner.mapTo(self,QPoint(edge,4))
    def slide(self,pos):
        if not self.drag:return
        self.point=pos
        self.ghost.move(self.mapFromGlobal(pos)+QPoint(13,13))
        target=self.locate(pos)
        for k,l in self.lanes.items():
            active=target and target[0]==k
            l.setStyleSheet('QFrame#lane{border:2px solid #68f3bc;background:#193336}' if active else ('QFrame#lane{border:1px solid #60dbba}' if k==self.current else ''))
        self.guide.hide()
        if target:
            k,i,p=target
            self.guide.setGeometry(p.x(),p.y(),4,51)
            self.guide.show()
            self.guide.raise_()
            self.help.setText(FX[self.drag[2]]+'  →  '+self.rows[k]['name'][:18]+'   •   '+str(i+1))
        else:self.help.setText('Отпусти вне дорожки для отмены')
    def scrollEdge(self):
        if not self.drag:return
        def step(bar,x,w):
            if -12<=x<=w+12:
                bar.setValue(bar.value()+(-17 if x<24 else 17 if x>w-24 else 0))
        v=self.sc.viewport()
        pt=v.mapFromGlobal(self.point)
        if 0<=pt.x()<=v.width():step(self.sc.verticalScrollBar(),pt.y(),v.height())
        target=self.locate(self.point)
        if target:
            strip=self.lanes[target[0]].strip
            step(strip.horizontalScrollBar(),strip.mapFromGlobal(self.point).x(),strip.width())
        self.slide(self.point)
    def finish(self,pos=None,ctrl=False):
        if not self.drag:return
        target=self.locate(pos) if pos is not None else None
        source,uid,kind=self.drag
        self.drag=None
        self.scrollTimer.stop()
        for w in [self.guide,self.ghost]:w.hide();w.deleteLater()
        self.help.setText('Тяни — перенос   •   Ctrl — копия   •   Esc — отмена')
        if target:self.drop(target[0],source,uid,kind,target[1],ctrl)
        else:self.rebuild()
    def sync(self):
        if self.drag:return
        selected=self.host.hub.selected
        if self.previous==selected:return
        self.previous=selected
        for key in sorted(selected | ({FIRST} if self.host.transport.currentIndex()==1 else set())):
            if key not in self.rows:
                self.rows[key]=track(self.host.boards.aliases.get(key) or self.host.hub.names.get(key,key),[5,4])
        if self.current not in self.visible():self.current,self.pick='MAIN',None
        self.rebuild()
    def visible(self):
        return [k for k in self.rows if k=='MAIN' or k.startswith('v-') or k in self.host.hub.selected or (self.host.transport.currentIndex()==1 and k==FIRST)]
    def changed(self):
        self.model={'tracks':copy.deepcopy({k:self.rows[k] for k in self.visible()}),'blackout':self.black}
        self.saveTimer.start(450)
    def save(self):
        tmp=self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(dict(rows=self.rows,scenes=self.scenes,noGreen=sorted(self.noGreen))),'utf8')
        tmp.replace(self.path)
    def blackout(self):
        self.black=self.cut.isChecked()
        self.identify=None
        self.changed()
    def store(self):
        name,ok=QInputDialog.getText(self,'Сцена','Название')
        if ok and name.strip():
            name=name.strip()
            self.scenes[name]=copy.deepcopy(self.rows)
            if self.scene.findText(name)<0:self.scene.addItem(name)
            self.scene.setCurrentText(name)
            self.save()
    def load(self,i):
        self.mark()
        shifts={k:r['delay'] for k,r in self.rows.items()}
        self.rows=copy.deepcopy(self.scenes[self.scene.itemText(i)])
        if getattr(self,'syncLocked',True):
            for k,r in self.rows.items():r['delay']=shifts.get(k,0)
        self.unique()
        self.pick=None
        self.previous=None
        self.sync()
    def virtual(self):
        self.mark()
        key='v-'+uuid4().hex
        self.rows[key]=track('Виртуальная '+str(len(self.rows)),[])
        self.current,self.pick=key,None
        self.rebuild()
    def drop(self,key,src,uid,kind,index,duplicate):
        existing=next((x for x in self.rows[key]['cards'] if x['kind']==kind),None)
        if existing and (key!=src or duplicate):
            self.select(key,existing)
            self.help.setText(FX[kind]+' уже есть · выбрана текущая карточка')
            return
        self.mark()
        if src:
            source=self.rows[src]['cards']
            c=next(x for x in source if x['id']==uid)
            if duplicate:
                c=copy.deepcopy(c)
                c['id']=uuid4().hex
            else:
                if key==src and source.index(c)<index:index-=1
                source.remove(c)
        else:c=card(kind)
        self.rows[key]['cards'].insert(index,c)
        self.current,self.pick=key,c
        self.rebuild()
    def select(self,key,c=None):
        self.current,self.pick=key,c
        self.rebuild()
    def toggle(self,title,obj,key):
        b=QPushButton(title)
        b.setCheckable(True)
        b.setChecked(obj[key])
        b.toggled.connect(lambda on:self.setval(obj,key,on))
        return b
    def setval(self,obj,k,v):
        obj[k]=v
        self.changed()
    def rebuild(self):
        positions={k:l.strip.horizontalScrollBar().value() for k,l in self.lanes.items()}
        y=self.sc.verticalScrollBar().value()
        self.changed()
        clear(self.stack)
        self.lights={}
        self.lanes={}
        for i,key in enumerate(self.visible()):
            self.lane(key,i)
        self.stack.addStretch()
        self.inspect()
        def restore():
            self.sc.verticalScrollBar().setValue(y)
            for k,lane in self.lanes.items():lane.strip.horizontalScrollBar().setValue(positions.get(k,0))
            if self.pick and self.current in self.lanes:
                self.lanes[self.current].strip.ensureWidgetVisible(self.currentChip,12,0)
                self.sc.ensureWidgetVisible(self.lanes[self.current],0,6)
        QTimer.singleShot(0,restore)
    def lane(self,key,i):
        r=self.rows[key]
        frame=Lane(self,key)
        self.lanes[key]=frame
        if key==self.current:frame.setStyleSheet('QFrame#lane{border:1px solid #60dbba}')
        box=QVBoxLayout(frame)
        box.setContentsMargins(10,8,10,8)
        name=button(r['name'][:18],lambda:self.select(key))
        name.setToolTip('Открыть настройки дорожки')
        status=text('',True)
        status.setToolTip(key)
        status.setFixedWidth(94)
        color=text('')
        color.setFixedSize(74,25)
        self.lights[key]=(status,color)
        opts=[self.toggle('M',r,'mute')]
        opts[0].setToolTip('Mute · погасить')
        if key!='MAIN':
            opts.append(self.toggle('S',r,'solo'))
            opts[1].setToolTip('Solo · оставить выбранные')
            opts.append(self.toggle('MAIN',r,'inherit'))
        for b in opts[:2]:b.setFixedWidth(32);b.setStyleSheet('padding:0px')
        s=QSlider(Qt.Horizontal)
        s.setRange(0,100)
        s.setValue(r['level'])
        s.setFixedWidth(72)
        val=text(str(r['level'])+'%',True)
        val.setMinimumWidth(36)
        s.valueChanged.connect(lambda n:(self.setval(r,'level',n),val.setText(str(n)+'%')))
        row(box,name,status,None,*opts,s,val,color)
        strip=QScrollArea()
        frame.strip=strip
        strip.setWidgetResizable(True)
        strip.setFixedHeight(72)
        inner=QWidget()
        cards=QHBoxLayout(inner)
        cards.setContentsMargins(0,0,0,0)
        for c in r['cards']:
            chip=Chip(c,key,lambda c=c:self.select(key,c))
            chip.setToolTip('Настройки эффекта')
            cards.addWidget(chip)
            if self.pick is c:
                self.currentChip=chip
                chip.setStyleSheet(chip.styleSheet()+' QPushButton{background:#354966;}')
        if not r['cards']:cards.addWidget(text('＋ Перетащи карточку сюда',True))
        cards.addStretch()
        strip.setWidget(inner)
        box.addWidget(strip)
        self.stack.addWidget(frame)
    def locateStrip(self,key):
        if not self.host.worker or not self.host.worker.radio:
            QMessageBox.information(self,'Лента','Запустите Bluetooth LE кнопкой Старт.')
            return
        if self.host.hub.states.get(key)!='Подключено':
            QMessageBox.information(self,'Лента','Плата ещё не подключена.')
            return
        self.identify=(key,time.monotonic()+4)
    def greenMask(self,key,checked):
        if checked:self.noGreen.add(key)
        else:self.noGreen.discard(key)
        self.changed()
    def inspect(self):
        if hasattr(self,'shift'):del self.shift
        clear(self.side)
        layout=self.side
        key=self.current
        r=self.rows[key]
        c=self.pick
        layout.addWidget(text('ПАРАМЕТРЫ    /    '+r['name'][:15],True))
        if c is None:
            layout.addWidget(text('Общий фон' if key=='MAIN' else r['name'][:23]))
            if key!='MAIN':
                layout.addWidget(button('Переименовать',self.rename))
                r.setdefault('white',True)
                layout.addWidget(self.toggle('Участвует в White Drop',r,'white'))
                self.shift=slider(layout,'Сдвиг',r['delay'],-350,500,' мс',lambda n:self.setval(r,'delay',n))
                self.shift.setEnabled(not getattr(self,'syncLocked',True))
                self.shift.setToolTip('Отклик → снимите фиксацию сдвигов')
                for i,title in enumerate(['Красный','Зелёный','Синий']):
                    slider(layout,title,r['trim'][i],0,150,' %',lambda n,i=i:self.setval(r['trim'],i,n))
                if not key.startswith('v-'):
                    mask=QCheckBox('Радуга без зелёного')
                    mask.setChecked(key in self.noGreen)
                    mask.toggled.connect(lambda on:self.greenMask(key,on))
                    layout.addWidget(mask)
                    layout.addWidget(text('Rainbow и «Перелив»',True))
                    layout.addWidget(button('Найти ленту  ·  4 с',lambda:self.locateStrip(key)))
                if key.startswith('v-'):
                    layout.addWidget(button('Перенести на ESP…',self.transfer))
                    layout.addWidget(button('Удалить дорожку',self.removeRow))
            note=text('Нажми на карточку, чтобы изменить её цвет и отклик. M отключает дорожку, S оставляет её соло. MAIN добавляет общий фон.',True)
            note.setWordWrap(True)
            layout.addWidget(note)
            layout.addStretch()
            return
        i=c['kind']
        c.setdefault('solo',False)
        row(layout,text(FX[i]),None,self.toggle('Mute',c,'mute'),self.toggle('Solo',c,'solo'))
        if i<11:
            low,high=QSpinBox(),QSpinBox()
            for box,k,n in [(low,'low',35),(high,'high',12000)]:
                box.setRange(35,12000);box.setValue(c.setdefault(k,n));box.setSuffix(' Гц')
                box.valueChanged.connect(lambda val,k=k:self.setval(c,k,val))
            low.setMaximum(high.value()-1);high.setMinimum(low.value()+1)
            low.valueChanged.connect(lambda n:high.setMinimum(n+1))
            high.valueChanged.connect(lambda n:low.setMaximum(n-1))
            row(layout,low,text('—'),high)
        for k,title in [('color','Цвет'),('end','Второй цвет')]:
            b=button(title,lambda k=k:self.paint(k))
            b.setStyleSheet('border-radius:4px;border-left:16px solid '+c[k])
            layout.addWidget(b)
        layout.addWidget(self.toggle('Градиент по уровню',c,'gradient'))
        for title,k,lo,hi,u in [('Интенсивность','amount',0,100,' %'),('Чувствительность','gain',10,250,' %'),('Атака','attack',1,700,' мс'),('Затухание','release',10,2500,' мс')]:
            slider(layout,title,c[k],lo,hi,u,lambda n,k=k:self.setval(c,k,n))
        blend=QComboBox()
        blend.addItems(BLENDS)
        blend.setCurrentIndex(c['blend'])
        blend.currentIndexChanged.connect(lambda n:self.setval(c,'blend',n))
        row(layout,text('Смешивание',True),blend)
        row(layout,button('Копия…',self.duplicate),button('Удалить',self.removeCard))
        if i==14:
            note=text('Карточка использует цвет из режима Studio.',True)
            note.setWordWrap(True)
            layout.addWidget(note)
        if i in (6,7,8):
            note=text('Оценка по спектру, без разделения инструментов.' if i!=14 else 'Используется выбранный режим Studio.',True)
            note.setWordWrap(True)
            layout.addWidget(note)
        layout.addStretch()
    def transfer(self):
        keys=sorted(self.host.hub.selected)
        if not keys:
            self.host.boards.show()
            return
        options=[self.rows[k]['name']+' · '+k for k in keys]
        val,ok=QInputDialog.getItem(self,'Перенос','Заменить эффекты на плате',options,0,False)
        if ok:
            self.mark()
            dest=keys[options.index(val)]
            self.rows[dest]=self.rows.pop(self.current)
            self.select(dest)
    def removeRow(self):
        self.mark()
        self.rows.pop(self.current)
        self.select('MAIN')
    def removeCard(self):
        self.mark()
        self.rows[self.current]['cards'].remove(self.pick)
        self.select(self.current)
    def duplicate(self):
        keys=self.visible()
        options=[f'{i+1}   {self.rows[k]["name"]}' for i,k in enumerate(keys)]
        val,ok=QInputDialog.getItem(self,'Копия','Дорожка',options,0,False)
        if ok:self.drop(keys[options.index(val)],self.current,self.pick['id'],self.pick['kind'],999,True)
    def rename(self):
        r=self.rows[self.current]
        val,ok=QInputDialog.getText(self,'Имя дорожки','Название',text=r['name'])
        if ok and val.strip():
            r['name']=val.strip()[:24]
            self.rebuild()
    def paint(self,k):
        color=QColorDialog.getColor(QColor(self.pick[k]),self)
        if color.isValid():
            self.pick[k]=color.name()
            self.rebuild()
    def updateFrame(self,worker):
        self.sync()
        data=worker.outputs if worker else {}
        bpm=worker.frame[2] if worker and worker.frame else 0
        self.vu.values=worker.frame[1] if worker and worker.frame else [0]*7
        self.vu.update()
        self.meter.setText(f'{bpm or "—"} BPM    /    {len(self.lights)-1} кан.')
        for key,(status,lamp) in self.lights.items():
            state='Фон' if key=='MAIN' else 'Демо' if key.startswith('v-') else 'USB' if self.host.transport.currentIndex() else self.host.hub.states.get(key,'Поиск')
            status.setText('Поиск ленты' if self.identify and self.identify[0]==key else 'Просмотр' if worker and worker.preview and key!='MAIN' and not key.startswith('v-') else state[:12])
            if status.property('state')!=state:
                status.setProperty('state',state)
                status.setStyleSheet('font-size:12px;color:'+('#68f3bc' if state=='Подключено' else '#94a6c4'))
            rgb=data.get(key,(0,0,0))
            value='#%02X%02X%02X'%rgb
            if lamp.text()==value:continue
            lamp.setStyleSheet('border-radius:6px;background:'+value+';font-size:11px;color:'+('#101420' if sum(rgb)>360 else '#ffffff'))
            lamp.setText(value)
        if self.identify and self.identify[1]<=time.monotonic():self.identify=None
        if worker:worker.identify=self.identify
        if self.pick:
            self.currentChip.setText(('○  ' if self.pick['mute'] else '')+FX[self.pick['kind']]+'\n'+str(self.pick['amount'])+' %')















