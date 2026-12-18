"""Minimal native desktop UI; the independently running bridge owns USB and polling."""
import datetime as dt
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

from PySide6.QtCore import Qt, QTimer, Signal, QObject, QEvent
from PySide6.QtGui import QIcon, QPainter, QColor, QPixmap, QFont, QPalette
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QLabel,QPushButton,QComboBox,
    QFrame,QVBoxLayout,QHBoxLayout,QDialog,QLineEdit,QFormLayout,QMessageBox,QProgressBar)
from PySide6.QtNetwork import QLocalServer,QLocalSocket
from settings import data_dir,load_config,save_config,read_json,new_account
from providers import UsageError,login_command

STYLE='''
QWidget { color:#17212b; font-size:13px; }
QMainWindow,QDialog { background:#f6f7f9; }
QFrame#card { background:white; border:1px solid #e3e7ec; border-radius:15px; }
QLabel { background:transparent; border:none; }
QLabel#title { font-size:20px; font-weight:650; }
QLabel#provider { font-size:18px; font-weight:650; }
QLabel#number { font-size:57px; font-weight:600; }
QLabel#muted { color:#78818d; font-size:12px; }
QLabel#plan { background:#f1f3f5; color:#66717e; border-radius:5px; padding:3px 7px; font-size:11px; }
QPushButton { background:white; border:1px solid #dfe4e9; border-radius:8px; padding:8px 13px; }
QPushButton:hover { background:#edf0f3; }
QPushButton:disabled { color:#aab1b9; background:#f6f7f9; }
QPushButton#primary { background:#172a2b; color:white; border:none; }
QPushButton#primary:hover { background:#244244; }
QComboBox,QLineEdit { background:white; border:1px solid #dfe4e9; border-radius:7px; padding:7px 10px; min-height:17px; }
QComboBox::drop-down { border:none; width:24px; }
QComboBox QAbstractItemView { background:white; color:#17212b; selection-background-color:#e4eeeb; selection-color:#17212b; }
QComboBox#account { background:#f8f9fa; border:1px solid #edf0f3; color:#66717e; font-size:12px; }
QProgressBar { background:#edf0f3; border:none; border-radius:4px; max-height:7px; min-height:7px; }
QProgressBar::chunk { border-radius:4px; }
'''

STYLE += '\nQComboBox::down-arrow { image: url(\"'+str((Path(sys._MEIPASS)/'gui/chevron.png') if getattr(sys,'frozen',False) else Path(__file__).with_name('chevron.png')).replace('\\','/')+'\"); width:12px; height:12px; }\n'

def icon():
    p=QPixmap(256,256);p.fill(Qt.transparent);q=QPainter(p);q.setRenderHint(QPainter.Antialiasing)
    q.setBrush(QColor('#172a2b'));q.setPen(Qt.NoPen);q.drawRoundedRect(6,6,244,244,50,50)
    q.setPen(QColor('#f5faf7'));q.setFont(QFont('Helvetica',82,QFont.Weight.Medium));q.drawText(p.rect(),Qt.AlignCenter,'AI')
    q.setBrush(QColor('#9ae4be'));q.setPen(Qt.NoPen);q.drawRoundedRect(51,210,154,10,5,5);q.end();return QIcon(p)

def label(text='',name=None):
    w=QLabel(text)
    if name:w.setObjectName(name)
    return w

def reset_text(value):
    if not value:return ''
    when=dt.datetime.fromtimestamp(value).astimezone();today=dt.datetime.now().astimezone()
    return ('Heute ' if when.date()==today.date() else ['Mo','Di','Mi','Do','Fr','Sa','So'][when.weekday()]+' ')+when.strftime('%H:%M')

class LoginSignals(QObject):
    finished=Signal(bool,str)

class LoginDialog(QDialog):
    def __init__(self,parent,existing=None):
        super().__init__(parent);self.existing=existing;self.proc=None;self.busy=False;self.cancelled=False;self.setWindowTitle('Konto hinzufügen' if not existing else 'Anmelden');self.setMinimumWidth(360)
        self.signals=LoginSignals();self.signals.finished.connect(self.finished_login)
        box=QVBoxLayout(self);box.setContentsMargins(25,24,25,24);box.setSpacing(17)
        box.addWidget(label(self.windowTitle(),'provider'))
        form=QFormLayout();form.setVerticalSpacing(12)
        self.provider=QComboBox();self.provider.addItem('Codex','codex');self.provider.addItem('Claude','claude')
        self.name=QLineEdit();self.name.setPlaceholderText('Zum Beispiel Privat');self.name.setMaxLength(36)
        if existing:self.provider.setCurrentIndex(0 if existing['provider']=='codex' else 1);self.provider.setEnabled(False);self.name.setText(existing['label']);self.name.setEnabled(False)
        form.addRow('Anbieter',self.provider);form.addRow('Name',self.name);box.addLayout(form)
        self.status=label('Anmeldung im Browser.','muted');self.status.setWordWrap(True);box.addWidget(self.status)
        buttons=QHBoxLayout();cancel=QPushButton('Abbrechen');cancel.clicked.connect(self.reject);self.login=QPushButton('Anmelden');self.login.setObjectName('primary');self.login.clicked.connect(self.start_login)
        buttons.addWidget(cancel);buttons.addStretch();buttons.addWidget(self.login);box.addLayout(buttons)
    def start_login(self):
        if self.busy:return
        self.account=self.existing or new_account(self.provider.currentData(),self.name.text() or self.provider.currentText())
        self.cancelled=False;self.busy=True;self.login.setEnabled(False);self.provider.setEnabled(False);self.name.setEnabled(False);self.status.setText('Bitte im Browser anmelden …')
        def worker():
            try:
                from bootstrap_cli import ensure_cli
                ensure_cli(self.account['provider'])
                command,env=login_command(self.account)
                if self.cancelled:return
                flags={'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {}
                self.proc=subprocess.Popen(command,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**flags)
                code=self.proc.wait(timeout=300)
                if self.cancelled:return
                self.signals.finished.emit(code==0,'' if code==0 else 'Anmeldung nicht abgeschlossen. Erneut versuchen.')
            except subprocess.TimeoutExpired:
                if self.proc:self.proc.terminate()
                self.signals.finished.emit(False,'Zeit abgelaufen. Erneut anmelden.')
            except (OSError,UsageError,ValueError,KeyError,StopIteration) as e:self.signals.finished.emit(False,str(e) if isinstance(e,UsageError) else 'Anmeldung konnte nicht vorbereitet werden.')
        threading.Thread(target=worker,daemon=True).start()
    def finished_login(self,success,message):
        if self.cancelled:return
        self.busy=False
        if success:
            config=load_config()
            if not self.existing:self.account['ready']=True;config['accounts'].append(self.account)
            config['selected'][self.account['provider']]=self.account['id'];config['refresh']=time.time();save_config(config);self.accept()
        else:self.login.setEnabled(True);self.status.setText(message)
    def reject(self):
        self.cancelled=True
        if self.proc and self.proc.poll() is None:self.proc.terminate()
        super().reject()

class ProviderCard(QFrame):
    def __init__(self,provider,parent):
        super().__init__();self.setObjectName('card');self.provider=provider;self.main=parent;self.accent='#087d6e' if provider=='codex' else '#bb6b42';self.account_ids=[]
        box=QVBoxLayout(self);box.setContentsMargins(23,22,23,20);box.setSpacing(10)
        head=QHBoxLayout();head.addWidget(label('Codex' if provider=='codex' else 'Claude','provider'));head.addStretch();self.plan=label('','plan');head.addWidget(self.plan);box.addLayout(head)
        self.accounts=QComboBox();self.accounts.setObjectName('account');self.accounts.currentIndexChanged.connect(self.select_account);box.addWidget(self.accounts)
        box.addSpacing(9);self.window=label('Kontingent','muted');box.addWidget(self.window)
        hero=QHBoxLayout();hero.setSpacing(7);self.number=label('—','number');hero.addWidget(self.number);self.free=label('% übrig','muted');hero.addWidget(self.free,0,Qt.AlignBottom);hero.addStretch();box.addLayout(hero)
        self.bar=QProgressBar();self.bar.setRange(0,1000);self.bar.setTextVisible(False);self.bar.setStyleSheet('QProgressBar::chunk { background:'+self.accent+'; }');box.addWidget(self.bar)
        details=QHBoxLayout();self.used=label('','muted');self.reset=label('','muted');details.addWidget(self.used);details.addStretch();details.addWidget(self.reset);box.addLayout(details)
        box.addSpacing(9);second=QHBoxLayout();self.second_label=label('','muted');self.second_value=label('');second.addWidget(self.second_label);second.addStretch();second.addWidget(self.second_value);box.addLayout(second)
        self.second_reset=label('','muted');box.addWidget(self.second_reset,0,Qt.AlignRight);box.addStretch()
        bottom=QHBoxLayout();self.age=label('Wird geladen …','muted');bottom.addWidget(self.age);bottom.addStretch();self.login=QPushButton('Anmelden');self.login.clicked.connect(self.reauthenticate);self.login.hide();bottom.addWidget(self.login);box.addLayout(bottom)
    def select_account(self,index):
        if index<0 or index>=len(self.account_ids):return
        config=load_config();key=self.account_ids[index]
        if config['selected'][self.provider]!=key:config['selected'][self.provider]=key;save_config(config)
    def reauthenticate(self):
        config=load_config();key=config['selected'][self.provider];account=next(a for a in config['accounts'] if a['id']==key);LoginDialog(self.main,account).exec()
    def update_state(self,config,state):
        accounts=[a for a in config['accounts'] if a['ready'] and a['provider']==self.provider];ids=[a['id'] for a in accounts];labels=[a['label'] for a in accounts]
        self.accounts.blockSignals(True)
        if ids!=self.account_ids or [self.accounts.itemText(i) for i in range(self.accounts.count())]!=labels:
            self.accounts.clear();self.accounts.addItems(labels);self.account_ids=ids
        selected=config['selected'][self.provider];self.accounts.setCurrentIndex(ids.index(selected) if selected in ids else 0);self.accounts.blockSignals(False)
        entries={p.get('account'):p for p in state.get('accounts',[])};data=entries.get(selected)
        if data is None and selected==self.provider+'-default':data=next((p for p in state.get('providers',[]) if p.get('id')==self.provider),{})
        data=data or {};windows=data.get('windows',[]);self.plan.setText(str(data.get('plan','')).capitalize());self.plan.setVisible(bool(data.get('plan')))
        if windows:
            w=windows[0];left=max(0,min(100,100-w['used']));self.number.setText(str(round(left)));self.free.show();self.bar.setValue(round(left*10));self.window.setText(w.get('label','Kontingent').capitalize());self.used.setText(f"{w['used']:g} % verbraucht");self.reset.setText('Reset '+reset_text(w.get('resets')))
        else:self.number.setText('—');self.free.hide();self.bar.setValue(0);self.used.clear();self.reset.clear()
        self.second_label.setText(windows[1].get('label','').capitalize() if len(windows)>1 else '')
        self.second_value.setText(f"{100-windows[1]['used']:g} % übrig" if len(windows)>1 else '')
        self.second_reset.setText('Reset '+reset_text(windows[1].get('resets')) if len(windows)>1 else '')
        stale=data.get('status') not in ('ok','paused') or time.time()-data.get('fetched',0)>max(180,config['interval']*2)
        age=max(0,int(time.time()-data.get('fetched',time.time())))
        text='Pausiert' if config['paused'] else 'Anmeldung erforderlich' if not windows else 'Alter Stand' if stale else 'Gerade aktualisiert' if age<60 else f'Vor {age//60} Min. aktualisiert'
        self.age.setText(text);self.age.setToolTip(data.get('error',''));self.login.setVisible(not windows and bool(data.get('error')))

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('ESP32 Codex Claude Dashboard');self.resize(770,480);self.setMinimumSize(680,460);self.setWindowIcon(icon())
        body=QWidget();self.setCentralWidget(body);box=QVBoxLayout(body);box.setContentsMargins(26,25,26,23);box.setSpacing(23)
        head=QHBoxLayout();head.addWidget(label('ESP32 Codex Claude Dashboard','title'));head.addStretch();self.usb=label('Display suchen …','muted');head.addWidget(self.usb);head.addSpacing(12);add=QPushButton('+ Konto');add.clicked.connect(lambda:LoginDialog(self).exec());head.addWidget(add);box.addLayout(head)
        row=QHBoxLayout();row.setSpacing(16);self.cards=[ProviderCard(p,self) for p in ('codex','claude')]
        for card in self.cards:row.addWidget(card,1)
        box.addLayout(row,1)
        controls=QHBoxLayout();self.pause=QPushButton('Pausieren');self.pause.clicked.connect(self.toggle_pause);controls.addWidget(self.pause);self.refresh=QPushButton('Aktualisieren');self.refresh.clicked.connect(self.manual_refresh);controls.addWidget(self.refresh);controls.addStretch();controls.addWidget(label('Update','muted'));self.interval=QComboBox()
        for seconds,text in [(60,'1 Minute'),(120,'2 Minuten'),(300,'5 Minuten'),(600,'10 Minuten'),(900,'15 Minuten')]:self.interval.addItem(text,seconds)
        self.interval.currentIndexChanged.connect(self.interval_changed);controls.addWidget(self.interval);box.addLayout(controls)
        self.timer=QTimer(self);self.timer.timeout.connect(self.update_state);self.timer.start(800);self.update_state()
    def toggle_pause(self):
        config=load_config();config['paused']=not config['paused'];save_config(config);self.update_state()
    def manual_refresh(self):
        config=load_config();config['refresh']=time.time();save_config(config)
    def interval_changed(self,index):
        if index<0:return
        config=load_config();value=self.interval.itemData(index)
        if value!=config['interval']:config['interval']=value;save_config(config)
    def update_state(self):
        config=load_config();state=read_json(data_dir()/'state.json',{});service=state.get('service',{});alive=time.time()-service.get('written',0)<30
        self.usb.setText('● Display verbunden' if alive and service.get('usb') else '● Kein Display' if alive else '● Startet …');self.usb.setStyleSheet('color:#087d6e;' if alive and service.get('usb') else 'color:#78818d;')
        self.pause.setText('Fortsetzen' if config['paused'] else 'Pausieren');self.refresh.setEnabled(not config['paused']);self.interval.blockSignals(True);self.interval.setCurrentIndex(self.interval.findData(config['interval']));self.interval.blockSignals(False)
        for card in self.cards:card.update_state(config,state)
    def event(self,event):
        if event.type()==QEvent.Type.ApplicationActivate:self.showNormal();self.raise_()
        return super().event(event)

def main():
    app=QApplication(sys.argv);app.setApplicationName('ESP32 Codex Claude Dashboard');app.setOrganizationName('USB AI Dashboard');app.setStyle('Fusion');app.setStyleSheet(STYLE);app.setWindowIcon(icon())
    palette=app.palette()
    for role,color in [(QPalette.Window,'#f6f7f9'),(QPalette.WindowText,'#17212b'),(QPalette.Base,'#ffffff'),(QPalette.Text,'#17212b'),(QPalette.Button,'#ffffff'),(QPalette.ButtonText,'#17212b')]:palette.setColor(role,QColor(color))
    app.setPalette(palette)
    name='usb-ai-dashboard-'+hashlib.sha256(str(data_dir()).encode()).hexdigest()[:12]
    socket=QLocalSocket();socket.connectToServer(name)
    if socket.waitForConnected(250):socket.write(b'show');socket.waitForBytesWritten(200);return 0
    QLocalServer.removeServer(name);server=QLocalServer();server.listen(name);window=MainWindow()
    def show_existing():
        client=server.nextPendingConnection()
        if client:client.disconnectFromServer()
        window.showNormal();window.raise_();window.activateWindow()
    server.newConnection.connect(show_existing)
    from services import ensure_bridge
    try:ensure_bridge()
    except (OSError,subprocess.SubprocessError) as e:QMessageBox.warning(window,'Hintergrundprogramm','Der Hintergrunddienst konnte nicht gestartet werden. App erneut öffnen.')
    window.show();return app.exec()
