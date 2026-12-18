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

@lru_cache(maxsize=3)
def artwork(pose):
    root=Path(sys._MEIPASS)/'gui/assets' if getattr(sys,'frozen',False) else Path(__file__).parent/'assets'
    image=QPixmap(str(root/f'vaultboy_{pose}.png'))
    if image.isNull():raise RuntimeError('Missing Vault Boy artwork: '+pose)
    return image.scaled(768,512,Qt.KeepAspectRatio,Qt.SmoothTransformation)

class VaultGauge(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent);self.remaining=None
        policy=QSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred);policy.setHeightForWidth(True);self.setSizePolicy(policy);self.setMinimumHeight(190)
        self.number=QLabel('—',self);self.number.setObjectName('number');self.number.setStyleSheet('font-size:34px;font-weight:700;color:#244b7c;')
        self.unit=QLabel('',self);self.unit.hide()
    def sizeHint(self):return QSize(300,205)
    def heightForWidth(self,width):return round(width*2/3)
    @property
    def pose(self):return pose_for(self.remaining)
    def setValue(self,value):
        remaining=max(0,min(100,float(value)/10))
        if remaining!=self.remaining:self.remaining=remaining;self.update()
    def clearValue(self):
        if self.remaining is not None:self.remaining=None;self.update()
    def resizeEvent(self,event):
        h=self.width()*2/3;x=round(self.width()*.69)
        top=min(round(h*.70),self.height()-64)
        self.number.setGeometry(x,top,self.width()-x,42)
        self.unit.setGeometry(x+2,top+40,self.width()-x,20)
        super().resizeEvent(event)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);p.setRenderHint(QPainter.SmoothPixmapTransform)
        width=self.width();height=width*2/3
        if self.remaining is None:p.setOpacity(.28)
        image=artwork(self.pose);p.drawPixmap(QRectF(0,0,width,height),image,QRectF(image.rect()))
        p.save();p.scale(width/1536,height/1024)
        p.setPen(QPen(INK,24));p.setBrush(CREAM);p.drawRoundedRect(QRectF(644,233,864,194),95,95)
        for i in range(6):
            cx=749+i*132;circle=QRectF(cx-55,270,110,110)
            p.setPen(Qt.NoPen);p.setBrush(CREAM);p.drawEllipse(circle)
            fraction=point_fill(self.remaining,i)
            if fraction:
                clip=QPainterPath();clip.addEllipse(circle);p.save();p.setClipPath(clip);p.setBrush(YELLOW);p.drawRect(QRectF(cx-55,270,110*fraction,110));p.restore()
            p.setPen(QPen(INK,12));p.setBrush(Qt.NoBrush);p.drawEllipse(circle)
        p.restore();p.end()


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
