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
    QFrame,QVBoxLayout,QHBoxLayout,QDialog,QLineEdit,QFormLayout,QMessageBox,QProgressBar,QStackedWidget,QColorDialog)
from PySide6.QtNetwork import QLocalServer,QLocalSocket
from settings import data_dir,load_config,save_config,read_json,new_account
from providers import UsageError,login_command
from vault_gauge import VaultGauge,ClassicGauge
from custom_design import CustomGauge,CustomDesignDialog
from custom_assets import complete

STYLE='''
QWidget { color:#201f17; font-size:13px; }
QMainWindow,QDialog { background:#faf7ee; }
QFrame#card { background:white; border:2px solid #252418; border-radius:15px; }
QLabel { background:transparent; border:none; }
QLabel#title { font-size:20px; font-weight:650; }
QLabel#provider { font-size:18px; font-weight:650; }
QLabel#number { font-size:57px; font-weight:600; }
QLabel#muted { color:#756f5d; font-size:12px; }
QLabel#plan { background:#fff0ad; color:#635c38; border-radius:5px; padding:3px 7px; font-size:11px; }
QPushButton { background:white; border:1px solid #b8ad83; border-radius:8px; padding:8px 13px; }
QPushButton:hover { background:#fff0b5; }
QPushButton:disabled { color:#aab1b9; background:#faf7ee; }
QPushButton#primary { background:#294e83; color:white; border:none; }
QPushButton#primary:hover { background:#1f3f70; }
QComboBox,QLineEdit { background:white; border:1px solid #b8ad83; border-radius:7px; padding:7px 10px; min-height:17px; }
QComboBox::drop-down { border:none; width:24px; }
QComboBox QAbstractItemView { background:white; color:#201f17; selection-background-color:#ffe485; selection-color:#201f17; }
QComboBox#account { background:#fffdf5; border:1px solid #fff0b5; color:#635c38; font-size:12px; }
QProgressBar { background:#fff0b5; border:none; border-radius:4px; max-height:7px; min-height:7px; }
QProgressBar::chunk { border-radius:4px; }
'''

STYLE += '\nQComboBox::down-arrow { image: url(\"'+str((Path(sys._MEIPASS)/'gui/chevron.png') if getattr(sys,'frozen',False) else Path(__file__).with_name('chevron.png')).replace('\\','/')+'\"); width:12px; height:12px; }\n'

def icon():
    p=QPixmap(256,256);p.fill(Qt.transparent);q=QPainter(p);q.setRenderHint(QPainter.Antialiasing)
    q.setBrush(QColor('#294e83'));q.setPen(Qt.NoPen);q.drawRoundedRect(6,6,244,244,50,50)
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

def weekly_window(windows):
    return next((w for w in windows if (w.get('minutes') or 0)>=10000 or w.get('label','').upper()=='WOCHE'),None)

def five_hour_window(windows):
    return next((w for w in windows if w.get('minutes')==300 or w.get('label','').upper().replace(' ','') in ('5STUNDEN','5H')),None)

def quota_summary(window):
    label=window.get('label','Kontingent').capitalize()
    if window.get('minutes')==300 or label.upper().replace(' ','') in ('5STUNDEN','5H'):label='5 Stunden'
    left=max(0,min(100,100-window['used']))
    reset=reset_text(window.get('resets')) or 'unbekannt'
    if label=='5 Stunden' and window.get('resets'):reset=dt.datetime.fromtimestamp(window['resets']).astimezone().strftime('%H:%M')
    return f"{label} Limit zu {left:g}% bis {reset}"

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
        head=QHBoxLayout();head.addWidget(label('Codex' if provider=='codex' else 'Claude','provider'));head.addStretch();self.status=label('●');self.status.setStyleSheet('font-size:18px;color:#c73838;');head.addWidget(self.status);box.addLayout(head)
        self.accounts=QComboBox();self.accounts.setObjectName('account');self.accounts.currentIndexChanged.connect(self.select_account);box.addWidget(self.accounts)
        box.addSpacing(9);self.window=label('Kontingent','muted');box.addWidget(self.window)
        self.gauges=[VaultGauge(),ClassicGauge(),CustomGauge()];self.stack=QStackedWidget()
        for gauge in self.gauges:self.stack.addWidget(gauge)
        self.bar=self.gauges[0];self.number=self.bar.number;self.free=self.bar.unit;box.addWidget(self.stack,1)
        details=QHBoxLayout();self.reset=label('','muted');details.addWidget(self.reset);box.addLayout(details)
        box.addSpacing(9);second=QHBoxLayout();self.second_label=label('','muted');self.second_value=label('');second.addWidget(self.second_label);second.addStretch();second.addWidget(self.second_value);box.addLayout(second)
        box.addStretch()
        bottom=QHBoxLayout();bottom.addStretch();self.login=QPushButton('Anmelden');self.login.clicked.connect(self.reauthenticate);self.login.hide();bottom.addWidget(self.login);box.addLayout(bottom)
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
        selected=config['selected'][self.provider];self.accounts.setCurrentIndex(ids.index(selected) if selected in ids else 0);self.accounts.blockSignals(False);self.accounts.setVisible(len(accounts)>1)
        index={'vaultboy':0,'classic':1,'custom':2}[config['design']];self.stack.setCurrentIndex(index);self.bar=self.gauges[index];self.number=self.bar.number;self.free=self.bar.unit
        entries={p.get('account'):p for p in state.get('accounts',[])};data=entries.get(selected)
        if data is None and selected==self.provider+'-default':data=next((p for p in state.get('providers',[]) if p.get('id')==self.provider),{})
        data=data or {};windows=data.get('windows',[])
        if windows:
            w=windows[0];left=max(0,min(100,100-w['used']));self.number.setText(str(round(left))+'%');self.bar.setValue(round(left*10));self.window.setText(w.get('label','Kontingent').capitalize() if index==1 else '');self.reset.setText(quota_summary(w) if self.provider=='claude' else 'Limit-Reset: '+(reset_text(w.get('resets')) or 'unbekannt'))
            if index!=1:
                art_window=weekly_window(windows)
                if art_window:self.bar.setValue(round((100-art_window['used'])*10))
                else:self.bar.clearValue()
                if self.provider=='codex':self.reset.setText('Limit-Reset: '+(reset_text((art_window or w).get('resets')) or 'unbekannt'))
                else:
                    five_hour=five_hour_window(windows);self.reset.setText(quota_summary(five_hour) if five_hour else '')
        else:self.number.setText('—');self.bar.clearValue();self.reset.clear()
        self.window.setVisible(index==1);self.reset.setVisible(index==1)
        art_window=weekly_window(windows);five_hour=five_hour_window(windows)
        for gauge in (self.gauges[0],self.gauges[2]):gauge.setDetails(self.provider,max(0,min(100,100-five_hour['used'])) if five_hour else None,'Reset '+reset_text(art_window.get('resets')) if art_window and art_window.get('resets') else '')
        self.gauges[2].setImages(config['custom_images'])
        self.second_label.setVisible(index==1);self.second_value.setVisible(index==1)
        self.second_label.setText(quota_summary(windows[1]) if len(windows)>1 else '')
        self.second_value.clear()
        self.second_value.setToolTip('Reset '+reset_text(windows[1].get('resets')) if len(windows)>1 else '')
        alive=time.time()-state.get('service',{}).get('written',0)<30
        current=bool(windows) and alive and not config['paused'] and data.get('status')=='ok' and time.time()-data.get('fetched',0)<=max(180,config['interval']*2) and not any(w.get('resets') and w['resets']<=time.time() for w in windows)
        self.status.setStyleSheet('font-size:18px;color:'+('#219653' if current else '#c73838')+';')
        self.status.setToolTip('Aktuell' if current else 'Pausiert' if config['paused'] else data.get('error') or 'Keine aktuellen Daten')
        self.login.setVisible(not windows and bool(data.get('error')))

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('ESP32 Codex Claude Dashboard');self.resize(810,620);self.setMinimumSize(740,590);self.setWindowIcon(icon())
        body=QWidget();self.setCentralWidget(body);box=QVBoxLayout(body);box.setContentsMargins(26,25,26,23);box.setSpacing(23)
        head=QHBoxLayout();head.addWidget(label('ESP32 Codex Claude Dashboard','title'));head.addStretch();self.usb=label('Display suchen …','muted');head.addWidget(self.usb);head.addSpacing(12);add=QPushButton('+ Konto');add.clicked.connect(lambda:LoginDialog(self).exec());head.addWidget(add);box.addLayout(head)
        row=QHBoxLayout();row.setSpacing(16);self.cards=[ProviderCard(p,self) for p in ('codex','claude')]
        for card in self.cards:row.addWidget(card,1)
        box.addLayout(row,1)
        controls=QHBoxLayout();self.pause=QPushButton('Pausieren');self.pause.clicked.connect(self.toggle_pause);controls.addWidget(self.pause);self.refresh=QPushButton('Aktualisieren');self.refresh.clicked.connect(self.manual_refresh);controls.addWidget(self.refresh);controls.addStretch();controls.addWidget(label('Update','muted'));self.interval=QComboBox()
        for seconds,text in [(60,'1 Minute'),(120,'2 Minuten'),(300,'5 Minuten'),(600,'10 Minuten'),(900,'15 Minuten')]:self.interval.addItem(text,seconds)
        self.interval.currentIndexChanged.connect(self.interval_changed);controls.addWidget(self.interval);box.addLayout(controls)
        appearance=QHBoxLayout();appearance.addWidget(label('Design','muted'));self.design=QComboBox();self.design.addItem('Vault Boy','vaultboy');self.design.addItem('Klassisch','classic');self.design.addItem('Eigenes Design','custom');self.design.currentIndexChanged.connect(self.design_changed);appearance.addWidget(self.design);self.edit_design=QPushButton('Bilder …');self.edit_design.clicked.connect(self.edit_custom_design);appearance.addWidget(self.edit_design);appearance.addStretch();appearance.addWidget(label('ESP-Hintergrund','muted'));self.background=QPushButton('Standard');self.background.clicked.connect(self.choose_background);appearance.addWidget(self.background);self.background_reset=QPushButton('↺');self.background_reset.setToolTip('Standardfarbe des Designs wiederherstellen');self.background_reset.clicked.connect(lambda:self.set_background('auto'));appearance.addWidget(self.background_reset);box.addLayout(appearance)
        self.timer=QTimer(self);self.timer.timeout.connect(self.update_state);self.timer.start(800);self.update_state()
    def edit_custom_design(self):
        CustomDesignDialog(self).exec();self.update_state()
    def set_background(self,color):
        config=load_config();config['esp_background']=color;save_config(config);self.update_state()
    def choose_background(self):
        config=load_config();color=config['esp_background']
        if color=='auto':color='#081018' if config['design']=='classic' else '#ffffff'
        chosen=QColorDialog.getColor(QColor(color),self,'ESP-Hintergrundfarbe')
        if chosen.isValid():self.set_background(chosen.name())
    def design_changed(self,index):
        if index<0:return
        config=load_config();config['design']=self.design.itemData(index);save_config(config);self.update_state()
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
        self.usb.setText('● Display verbunden' if alive and service.get('usb') else '● Kein Display' if alive else '● Startet …');self.usb.setStyleSheet('color:#087d6e;' if alive and service.get('usb') else 'color:#756f5d;')
        transfer=service.get('images',{})
        if config['design']=='custom' and alive and service.get('usb') and transfer.get('ready',0)<transfer.get('total',0):self.usb.setText(f"● Bilder {transfer.get('ready',0)}/{transfer['total']}")
        self.usb.setToolTip(transfer.get('error',''))
        if config['design']=='custom' and transfer.get('error'):self.usb.setText('● Bilder prüfen');self.usb.setStyleSheet('color:#c73838;')
        self.pause.setText('Fortsetzen' if config['paused'] else 'Pausieren');self.refresh.setEnabled(not config['paused']);self.interval.blockSignals(True);self.interval.setCurrentIndex(self.interval.findData(config['interval']));self.interval.blockSignals(False)
        color=config['esp_background'];self.background.setText('Standard' if color=='auto' else color.upper());self.background_reset.setEnabled(color!='auto')
        preview=('#081018' if config['design']=='classic' else '#ffffff') if color=='auto' else color
        ink='#ffffff' if QColor(preview).lightnessF()<.5 else '#201f17';self.background.setStyleSheet('background:'+preview+';color:'+ink+';');self.background.setToolTip('Hintergrundfarbe für das angeschlossene ESP-Display')
        self.design.model().item(2).setEnabled(complete(config['custom_images']))
        self.design.blockSignals(True);self.design.setCurrentIndex(self.design.findData(config['design']));self.design.blockSignals(False)
        for card in self.cards:card.update_state(config,state)
    def event(self,event):
        if event.type()==QEvent.Type.ApplicationActivate:self.showNormal();self.raise_()
        return super().event(event)

def main():
    app=QApplication(sys.argv);app.setApplicationName('ESP32 Codex Claude Dashboard');app.setOrganizationName('USB AI Dashboard');app.setStyle('Fusion');app.setStyleSheet(STYLE);app.setWindowIcon(icon())
    palette=app.palette()
    for role,color in [(QPalette.Window,'#faf7ee'),(QPalette.WindowText,'#201f17'),(QPalette.Base,'#ffffff'),(QPalette.Text,'#201f17'),(QPalette.Button,'#ffffff'),(QPalette.ButtonText,'#201f17')]:palette.setColor(role,QColor(color))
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
