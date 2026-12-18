"""Render supplied artwork unchanged; draw the six-point quota gauge at runtime."""
from functools import lru_cache
from pathlib import Path
import math
import sys
from PySide6.QtCore import Qt,QRectF,QPointF,QSize
from PySide6.QtGui import QPainter,QPainterPath,QPixmap,QColor,QPen
from PySide6.QtWidgets import QWidget,QLabel,QSizePolicy,QVBoxLayout,QProgressBar
INK=QColor('#14120a');CREAM=QColor('#fff2ce');YELLOW=QColor('#ffd43f')

def pose_for(remaining):
    if remaining is None:return 'mid'
    if not math.isfinite(remaining):raise ValueError('Invalid quota')
    return 'full' if remaining>=67 else 'mid' if remaining>=34 else 'empty'

def point_fill(remaining,index):
    if remaining is None:return 0.0
    return max(0.0,min(1.0,remaining*6/100-index))

@lru_cache(maxsize=6)
def artwork(pose,kind="week"):
    root=Path(sys._MEIPASS)/'gui/assets' if getattr(sys,'frozen',False) else Path(__file__).parent/'assets'
    image=QPixmap(str(root/f'vaultboy_{kind}_{pose}.png'))
    if image.isNull():raise RuntimeError('Missing Vault Boy artwork: '+pose)
    return image.scaled(768,512,Qt.KeepAspectRatio,Qt.SmoothTransformation)

class VaultGauge(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent);self.remaining=None;self.five_remaining=None;self.provider="codex";self.reset_text=""
        policy=QSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred);policy.setHeightForWidth(True);self.setSizePolicy(policy);self.setMinimumHeight(240)
        self.number=QLabel('—',self);self.number.setObjectName('number');self.number.hide()
        self.unit=QLabel('',self);self.unit.hide()
    def sizeHint(self):return QSize(300,240)
    def heightForWidth(self,width):return round(width*.8)
    @property
    def pose(self):return pose_for(self.remaining)
    def setValue(self,value):
        remaining=max(0,min(100,float(value)/10))
        if remaining!=self.remaining:self.remaining=remaining;self.update()
    def clearValue(self):
        if self.remaining is not None:self.remaining=None;self.update()
    def setDetails(self,provider,five_remaining=None,reset_text=''):
        value=(provider,five_remaining,reset_text)
        if value!=(self.provider,self.five_remaining,self.reset_text):
            self.provider,self.five_remaining,self.reset_text=value;self.update()
    def drawArtwork(self,p,rect,remaining,kind):
        p.save()
        if remaining is None:p.setOpacity(.28)
        image=artwork(pose_for(remaining),kind);p.drawPixmap(rect,image,QRectF(image.rect()))
        p.translate(rect.x(),rect.y());p.scale(rect.width()/1536,rect.height()/1024)
        p.setPen(QPen(INK,24));p.setBrush(CREAM);p.drawRoundedRect(QRectF(644,233,864,194),95,95)
        for i in range(6):
            cx=749+i*132;circle=QRectF(cx-55,270,110,110)
            p.setPen(Qt.NoPen);p.setBrush(CREAM);p.drawEllipse(circle)
            fraction=point_fill(remaining,i)
            if fraction:
                clip=QPainterPath();clip.addEllipse(circle);p.save();p.setClipPath(clip);p.setBrush(YELLOW);p.drawRect(QRectF(cx-55,270,110*fraction,110));p.restore()
            p.setPen(QPen(INK,12));p.setBrush(Qt.NoBrush);p.drawEllipse(circle)
        p.restore()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);p.setRenderHint(QPainter.SmoothPixmapTransform)
        width=min(self.width(),self.height()*1.5);height=width*2/3
        self.drawArtwork(p,QRectF(0,0,width,height),self.remaining,'week')
        if self.provider=='claude':
            small=width*.4;y=max(height*.74,self.height()-small*2/3)
            self.drawArtwork(p,QRectF(self.width()-small,y,small,small*2/3),self.five_remaining,'five')
        elif self.reset_text:
            p.setPen(QColor('#756f5d'));font=p.font();font.setPixelSize(11);p.setFont(font)
            p.drawText(QRectF(width*.57,self.height()-22,self.width()-width*.57,20),Qt.AlignRight|Qt.AlignVCenter,self.reset_text)
        p.end()


class ClassicGauge(QWidget):
    """Quiet alternative with a large percentage and a conventional bar."""
    def __init__(self,parent=None):
        super().__init__(parent)
        box=QVBoxLayout(self);box.setContentsMargins(0,0,0,0);box.addStretch()
        self.number=QLabel('—');self.number.setStyleSheet('font-size:64px;font-weight:650;color:#244b7c;');self.number.setAlignment(Qt.AlignCenter)
        self.unit=QLabel('');self.unit.hide();box.addWidget(self.number)
        self.progress=QProgressBar();self.progress.setRange(0,1000);self.progress.setTextVisible(False);self.progress.setStyleSheet('QProgressBar::chunk { background:#294e83; }');box.addWidget(self.progress);box.addStretch()
    def setValue(self,value):self.progress.setValue(value)
    def clearValue(self):self.progress.setValue(0)
