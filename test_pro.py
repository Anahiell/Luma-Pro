import tempfile,os
with tempfile.TemporaryDirectory() as tmp:
    os.environ['LOCALAPPDATA']=tmp
    from app import *
    from mixengine import WhiteDrop
    from PySide6.QtTest import QTest
    a=QApplication([])
    a.setStyleSheet(style)
    w=Window()
    w.show()
    assert w.lock.isChecked() and not w.offset.isEnabled()
    for i in range(4):
        w.home.demo(i)
        w.home.previewStart-=5
        w.home.tick(None)
        assert any(max(rgb)>0 for n,rgb in w.home.scope.lamps)
        QTest.qWait(50)
        if i==0:w.grab().save(str(Path(__file__).with_name('Preview.png')))
    assert not w.worker and not w.hub.active
    def unlock():
        d=a.activeModalWidget()
        lock,fast=d.findChildren(QCheckBox)[::-1]
        lock.setChecked(False)
        fast.setChecked(True)
        d.accept()
    QTimer.singleShot(100,unlock)
    w.syncDialog()
    assert w.fast
    w.white.show();w.white.tryButton.click()
    w.offset.setValue(115)
    QMessageBox.question=lambda *a:QMessageBox.Yes
    w.defaults(QDialog())
    assert w.lock.isChecked() and not w.fast and w.offset.value()==0
    e=w.home.e
    e.slow=.1;e.loud=1;e.gate=1;e.quiet=0
    drop=WhiteDrop()
    f=lambda t:drop.step(e,(True,90,280,75,7,0),t)
    assert f(3)==0 and f(3.06)>.8 and f(3.4)==0
    e.loud=0;f(4);e.loud=1
    assert f(5)==f(5.06)==0
    w.close()
    print('Demo, lock, reset, White Drop OK')
