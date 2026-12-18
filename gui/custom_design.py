"""Import private PNGs and preview independent three-state custom image sets."""
import copy,hashlib,os
from functools import lru_cache
from pathlib import Path
from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QImage,QImageReader,QPainter,QPixmap,QColor,QPen
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QTabWidget,
    QWidget,QFileDialog,QMessageBox,QDialogButtonBox)
from settings import load_config,save_config
from custom_assets import POSES,GROUPS,asset_folder,image_path,binary_path,complete
from vault_gauge import VaultGauge,pose_for

def import_png(path):
    path=Path(path)
    if path.stat().st_size>16*1024*1024:raise ValueError('PNG darf höchstens 16 MB groß sein.')
    reader=QImageReader(str(path));size=reader.size()
    if bytes(reader.format()).lower()!=b'png' or size.width()<1 or size.height()<1 or size.width()*size.height()>16_000_000:raise ValueError('Bitte ein gültiges PNG mit höchstens 16 Megapixeln auswählen.')
    image=reader.read()
    if image.isNull():raise ValueError('Dieses PNG konnte nicht geöffnet werden.')
    raw=path.read_bytes();key=hashlib.sha256(raw).hexdigest();folder=asset_folder();folder.mkdir(parents=True,exist_ok=True)
    if os.name!='nt':folder.chmod(0o700)
    # Keep an original private copy, so moving/deleting the selected file is safe.
    dest=image_path(key)
    if not dest.exists():dest.write_bytes(raw)
    for width,height in [(228,152),(126,84)]:
        target=binary_path(key,width,height)
        if target.exists():continue
        canvas=QImage(width,height,QImage.Format_ARGB32);canvas.fill(Qt.transparent)
        scaled=image.scaled(width,height,Qt.KeepAspectRatio,Qt.SmoothTransformation)
        p=QPainter(canvas);p.drawImage((width-scaled.width())//2,(height-scaled.height())//2,scaled);p.end();data=bytearray()
        for y in range(height):
            for x in range(width):
                c=canvas.pixelColor(x,y);rgb=((c.red()>>3)<<11)|((c.green()>>2)<<5)|(c.blue()>>3)
                data.extend((rgb&255,rgb>>8,c.alpha()))
        temp=target.with_suffix('.tmp');temp.write_bytes(data);temp.replace(target)
    user_pixmap.cache_clear();return key

@lru_cache(maxsize=24)
def user_pixmap(key):return QPixmap(str(image_path(key)))

class CustomGauge(VaultGauge):
    def __init__(self):super().__init__();self.images={}
    def setImages(self,images):
        if images!=self.images:self.images=copy.deepcopy(images);self.update()
    def drawCustom(self,p,rect,group,remaining):
        key=self.images.get(group,{}).get(pose_for(remaining))
        if not key and group=='claude_five':key=self.images.get('claude_week',{}).get(pose_for(remaining))
        image=user_pixmap(key) if key else QPixmap()
        if image.isNull():
            p.setPen(QPen(QColor('#b8ad83'),1,Qt.DashLine));p.setBrush(Qt.NoBrush);p.drawRoundedRect(rect.adjusted(2,2,-2,-2),10,10);return
        p.save()
        if remaining is None:p.setOpacity(.28)
        fitted=image.size().scaled(int(rect.width()),int(rect.height()),Qt.KeepAspectRatio)
        target=QRectF(rect.x()+(rect.width()-fitted.width())/2,rect.y()+(rect.height()-fitted.height())/2,fitted.width(),fitted.height())
        p.drawPixmap(target,image,QRectF(image.rect()));p.restore()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.SmoothPixmapTransform);p.setRenderHint(QPainter.Antialiasing)
        width=min(self.width(),self.height()*1.5);height=width*2/3
        self.drawCustom(p,QRectF(0,0,width,height),'codex' if self.provider=='codex' else 'claude_week',self.remaining)
        if self.provider=='claude':
            small=width*.4;y=max(height*.74,self.height()-small*2/3)
            self.drawCustom(p,QRectF(self.width()-small,y,small,small*2/3),'claude_five',self.five_remaining)
        elif self.reset_text:
            p.setPen(QColor('#756f5d'));font=p.font();font.setPixelSize(11);p.setFont(font);p.drawText(QRectF(width*.57,self.height()-22,self.width()-width*.57,20),Qt.AlignRight|Qt.AlignVCenter,self.reset_text)
        p.end()

class CustomDesignDialog(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent);self.setWindowTitle('Eigenes Design');self.setMinimumWidth(650);self.images=copy.deepcopy(load_config()['custom_images']);self.previews={}
        box=QVBoxLayout(self);box.setContentsMargins(24,22,24,22);box.setSpacing(18)
        description=QLabel('Drei PNGs je Bildsatz. Transparenz bleibt erhalten.');box.addWidget(description)
        tabs=QTabWidget();box.addWidget(tabs)
        for group,title in zip(GROUPS,['Codex','Claude · Woche','Claude · 5 h (optional)']):
            page=QWidget();layout=QVBoxLayout(page);row=QHBoxLayout();layout.addLayout(row)
            for pose,title_text in zip(POSES,['Viel · 67–100 %','Mittel · 34–66 %','Wenig · unter 34 %']):
                column=QVBoxLayout();row.addLayout(column);column.addWidget(QLabel(title_text))
                preview=QLabel();preview.setFixedSize(180,120);preview.setAlignment(Qt.AlignCenter);preview.setStyleSheet('background:#f5f3ed;border:1px solid #d5cfbd;border-radius:8px;');column.addWidget(preview);self.previews[group,pose]=preview
                choose=QPushButton('PNG wählen …');choose.clicked.connect(lambda checked=False,g=group,p=pose:self.choose(g,p));column.addWidget(choose)
                remove=QPushButton('Entfernen');remove.clicked.connect(lambda checked=False,g=group,p=pose:self.remove(g,p));column.addWidget(remove)
            if group=='claude_five':
                note=QLabel('Ohne eigene Bilder wird der Claude-Wochensatz auch klein verwendet.');note.setWordWrap(True);layout.addWidget(note)
            tabs.addTab(page,title)
        self.hint=QLabel('Codex und Claude · Woche brauchen jeweils alle drei Bilder.');self.hint.setWordWrap(True);box.addWidget(self.hint)
        buttons=QHBoxLayout();cancel=QPushButton('Abbrechen');cancel.clicked.connect(self.reject);buttons.addWidget(cancel);buttons.addStretch();save=QPushButton('Speichern');save.clicked.connect(self.save);buttons.addWidget(save)
        self.activate=QPushButton('Speichern und verwenden');self.activate.setObjectName('primary');self.activate.clicked.connect(lambda:self.save(True));buttons.addWidget(self.activate);box.addLayout(buttons);self.update_previews()
    def choose(self,group,pose):
        filename,_=QFileDialog.getOpenFileName(self,'PNG auswählen','','PNG-Bilder (*.png)')
        if filename:
            try:self.images.setdefault(group,{})[pose]=import_png(filename)
            except (OSError,ValueError) as e:QMessageBox.warning(self,'Bild nicht übernommen',str(e));return
            self.update_previews()
    def remove(self,group,pose):self.images.get(group,{}).pop(pose,None);self.update_previews()
    def update_previews(self):
        for (group,pose),preview in self.previews.items():
            key=self.images.get(group,{}).get(pose);image=user_pixmap(key) if key else QPixmap()
            if image.isNull():preview.clear();preview.setText('Kein Bild')
            else:preview.setPixmap(image.scaled(176,116,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        self.activate.setEnabled(complete(self.images))
    def save(self,activate=False):
        config=load_config();config['custom_images']=self.images
        if activate and complete(self.images):config['design']='custom'
        elif config['design']=='custom' and not complete(self.images):config['design']='vaultboy'
        save_config(config);self.accept()
