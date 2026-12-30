import tempfile,os
from pathlib import Path
tempdir=tempfile.TemporaryDirectory()
os.environ['LOCALAPPDATA']=tempdir.name
from app import *
from mixer import *
from PySide6.QtTest import QTest
from stream import rainbow_active,mask_green
a=QApplication([])
a.setStyle('Fusion')
a.setStyleSheet(style)
w=Window()
w.show();w.page(1)
m=w.mixer
def wait():
    a.processEvents()
    QTest.qWait(70)
wait()
def drag(ch,key,x,y,ctrl=False):
    target=m.lanes[key]
    p=ch.mapFromGlobal(target.mapToGlobal(QPoint(x,y)))
    mod=Qt.ControlModifier if ctrl else Qt.NoModifier
    QTest.mousePress(ch,Qt.LeftButton,mod,ch.rect().center())
    QTest.mouseMove(ch,p,10)
    QTest.mouseRelease(ch,Qt.LeftButton,mod,p)
    wait()
def lib(i):
    return next(ch for ch in m.findChildren(Chip) if ch.payload[0]=='' and ch.payload[2]==i)
def kinds(k):return [c['kind'] for c in m.rows[k]['cards']]
def chip(key,i):return m.lanes[key].findChildren(Chip)[i]
drag(lib(0),FIRST,60,74)
assert kinds(FIRST)==[0,2],kinds(FIRST)
drag(lib(3),FIRST,13,70)
assert kinds(FIRST)==[3,0,2],kinds(FIRST)
drag(chip(FIRST,1),'v-2',120,16,True)
assert 0 in kinds('v-2') and 0 in kinds(FIRST)
drag(chip(FIRST,0),'v-2',460,77)
assert kinds('v-2')[-1]==3 and 3 not in kinds(FIRST)
drag(chip(FIRST,0),FIRST,460,77)
assert kinds(FIRST)==[2,0]
m.undo()
wait()
assert kinds(FIRST)==[0,2]
for i in range(len(FX)):m.drop(FIRST,'','',i,999,False);wait()
assert len(kinds(FIRST))==len(FX)
assert m.noGreen=={FIRST} and rainbow_active(m.model,FIRST,10)
assert mask_green((20,90,80))==(20,0,80)
drag(chip(FIRST,14),'MAIN',25,71)
assert kinds('MAIN')[0]==14
w.close()
print('Dragging, duplicate suppression, undo, mask OK')




