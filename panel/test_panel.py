"""Headless interaction test: never dispatches real VM actions."""
import os, json
from pathlib import Path
os.environ.update(QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software')
from PyQt6.QtCore import QObject,QUrl,pyqtSignal,pyqtSlot,QPoint,Qt
from PyQt6.QtTest import QTest
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQuick import QQuickWindow
from PyQt6.QtQml import QQmlApplicationEngine

class Mock(QObject):
    hostUpdate=pyqtSignal(str)
    update=pyqtSignal(str)
    message=pyqtSignal(str)
    opened=pyqtSignal()
    calls=[]
    @pyqtSlot(str,str)
    def action(self,cmd,uid):self.calls.append((cmd,uid))
    @pyqtSlot(str)
    def select(self,key):pass
    @pyqtSlot(bool)
    def expand(self,v):pass

app=QGuiApplication([])
m=Mock()
e=QQmlApplicationEngine()
e.rootContext().setContextProperty('backend',m)
e.load(QUrl.fromLocalFile(str(Path(__file__).resolve().with_name('Panel.qml'))))
w=e.rootObjects()[0]
rows=[dict(name='First',active=True,state='Running',uid='one',pci=True,kubuntu=True),
      dict(name='Test passthrough',active=False,state='Off',uid='two',pci=True)]
m.update.emit(json.dumps(rows))
QTest.qWait(150)
def click(a,b):
    QTest.mouseClick(w,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,QPoint(a,b))
    QTest.qWait(75)

click(328,34)
assert not w.property('expanded')
click(16,40)
assert w.property('expanded')
assert w.property('hostView')
click(240,80)
assert not w.property('hostView')
click(295,238)
assert w.property('confirming') and not m.calls
click(80,305)
assert not w.property('confirming') and not m.calls
click(295,238)
click(250,305)
assert m.calls==[('stop','one')],m.calls
click(207,238)
assert w.property('confirming') and w.property('sleepChoice')
click(250,323)
assert m.calls.pop()==('sleep','one'),m.calls
click(150,175)
assert w.property('choosing')
click(150,188)
assert w.property('selected')=='two' and w.property('locked')
click(100,237)
assert len(m.calls)==1
rows[0].update(active=False,state='Off')
m.update.emit(json.dumps(rows))
QTest.qWait(75)
click(100,237)
assert m.calls[-1]==('start','two'),m.calls
rows[0]['state']='Sleeping'
rows[1].update(active=True,state='Running')
w.setProperty('selected','one')
m.update.emit(json.dumps(rows))
QTest.qWait(75)
assert w.property('locked')
click(100,237)
assert m.calls[-1]==('start','two')
rows[1].update(active=False,state='Off')
m.update.emit(json.dumps(rows))
QTest.qWait(75)
click(100,237)
assert m.calls[-1]==('start','one'),m.calls
rows[0].update(active=True,state='Suspended')
m.update.emit(json.dumps(rows))
QTest.qWait(75)
click(100,237)
assert m.calls[-1]==('wake','one'),m.calls
print('Passed: collapse, reopen, cancel, shutdown, sleep, selection, lockout, start, hibernation and RAM wake.')
