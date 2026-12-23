#!/usr/bin/python3
import json, os, signal, sys, time
from pathlib import Path
from PyQt6.QtCore import QObject, pyqtSlot, pyqtSignal, QProcess, QTimer, QUrl
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQuick import QQuickWindow
from host import Monitor
from PyQt6.QtQml import QQmlApplicationEngine

HERE=Path(__file__).resolve().parent
class Panel(QObject):
    update=pyqtSignal(str)
    hostUpdate=pyqtSignal(str)
    message=pyqtSignal(str)
    opened=pyqtSignal()
    def __init__(self):
        super().__init__()
        self.previous={}
        self.lines={}
        self.selected=''
        self.busy={}
        self.expanded=True
        self.pending=None
        self.commands=set()
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(2000)
        self.host=Monitor()
        self.hostTimer=QTimer(self)
        self.hostTimer.timeout.connect(self.sampleHost)
        self.hostTimer.start(2000)

    def sampleHost(self):
        try:
            self.hostUpdate.emit(json.dumps(self.host.sample()))
        except (OSError, ValueError) as exc:
            self.message.emit('Host monitor: '+str(exc))

    def process(self,args,timeout,finished):
        p=QProcess(self)
        self.commands.add(p)
        alarm=QTimer(p)
        alarm.setSingleShot(True)
        alarm.timeout.connect(p.kill)
        def complete(code,status):
            alarm.stop()
            out=bytes(p.readAllStandardOutput()).decode(errors='replace')
            err=bytes(p.readAllStandardError()).decode(errors='replace')
            self.commands.discard(p)
            p.deleteLater()
            finished(code,out,err)
        p.finished.connect(complete)
        p.start(sys.executable,[str(HERE/'control.py'),*args])
        alarm.start(timeout)
        return p

    @pyqtSlot()
    def poll(self):
        if not self.pending:
            self.pending=self.process(['stats',self.selected,str(int(self.expanded))],7000,self.results)

    def results(self,code,out,err):
        self.pending=None
        try:
            rows=json.loads(out)
        except ValueError:
            self.message.emit('Cannot read libvirt. Check the system connection.')
            self.update.emit('[]')
            return
        now=time.monotonic()
        for r in rows:
            uid=r['uid']
            old=self.previous.get(uid,{})
            dt=r['ts']-old.get('ts',r['ts'])
            if r['active'] and old.get('active') and dt>0:
                for k in ['rx','tx','rd','wr','cpuTime']:
                    if k in old and k in r and r[k]>=old[k]:
                        speed=(r[k]-old[k])/dt
                        if k=='cpuTime':
                            r['cpu']=min(100,speed*100/r['cores'])
                        else:
                            r[k+'Rate']=speed
            if not r['active']:
                self.lines.pop(uid,None)
            points=self.lines.setdefault(uid,[])
            if 'load' in r and (not points or now-points[-1][0]>1):
                points.append((now,r['load']))
            points[:]=[pt for pt in points if pt[0]>=now-60]
            r['history']=[[now-t,v] for t,v in points]
            if uid in self.busy:
                verb,deadline=self.busy[uid]
                going_off=verb in ('Stopping','Saving')
                if (going_off and not r['active']) or (not going_off and r['state']=='Running'):
                    self.busy.pop(uid)
                elif now>deadline:
                    self.busy.pop(uid)
                    self.message.emit('Request timed out. Inspect the console before retrying.')
                else:
                    r['pending']=verb
        self.previous={r['uid']:r for r in rows}
        self.update.emit(json.dumps(rows))

    @pyqtSlot(str)
    def select(self,uid):
        self.selected=uid
        self.poll()

    @pyqtSlot(bool)
    def expand(self,on):
        self.expanded=on
        self.timer.start(2000 if on else 12000)
        self.hostTimer.start(2000 if on else 12000)
        if on:self.sampleHost()
        if on:self.poll()

    @pyqtSlot(str,str)
    def action(self,cmd,uid):
        verbs={'start':'Starting','stop':'Stopping','resume':'Resuming','sleep':'Saving','wake':'Waking'}
        timeout=180 if cmd=='sleep' else 90
        if cmd in verbs:
            if uid in self.busy:return
            self.busy[uid]=(verbs[cmd],time.monotonic()+timeout+10)
        def done(code,out,err):
            if code:
                if cmd in verbs:self.busy.pop(uid,None)
                self.message.emit((err or out or 'Command timed out. Check the VM console.').strip()[-280:])
            self.poll()
        self.process([cmd,uid],timeout*1000,done)

app=QGuiApplication(sys.argv)
app.setApplicationName('VM Panel')
app.setDesktopFileName('vm-panel')
app.setQuitOnLastWindowClosed(False)
backend=Panel()
engine=QQmlApplicationEngine()
engine.rootContext().setContextProperty('backend',backend)
engine.load(QUrl.fromLocalFile(str(HERE/'Panel.qml')))
if not engine.rootObjects():sys.exit(1)
window=engine.rootObjects()[0]
os.environ.pop('QT_WAYLAND_SHELL_INTEGRATION',None)
os.environ.pop('QT_QPA_PLATFORM',None)
signal.signal(signal.SIGUSR1,lambda *_: backend.opened.emit())
signal.signal(signal.SIGTERM,lambda *_: app.quit())
def shot(*_):
    path=Path(os.environ['XDG_RUNTIME_DIR'])/'vm-panel-preview.png'
    window.grabWindow().save(str(path))
signal.signal(signal.SIGUSR2,shot)
tick=QTimer()
tick.timeout.connect(lambda:None)
tick.start(300)
backend.poll()
backend.sampleHost()
if '--preview' in sys.argv:
    QTimer.singleShot(3500,shot)
    QTimer.singleShot(3800,app.quit)
result=app.exec()
for child in list(backend.commands):
    child.finished.disconnect()
    child.kill()
    child.waitForFinished(500)
sys.exit(result)
