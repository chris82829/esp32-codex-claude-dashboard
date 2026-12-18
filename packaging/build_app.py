#!/usr/bin/env python3
"""Build a native desktop app on macOS or Windows. Requires requirements-build.txt."""
import os
import importlib.metadata as metadata
from pathlib import Path
import plistlib
import shutil
import struct
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
NAME='ESP32 Codex Claude Dashboard'
FILE_PREFIX='ESP32-Codex-Claude-Dashboard'
def command(arguments):subprocess.run(arguments,cwd=ROOT,check=True)
def main():
    if sys.platform not in ('darwin','win32'):raise SystemExit('Build on macOS or Windows.')
    common=[sys.executable,'-m','PyInstaller','--noconfirm','--clean','--onedir','--paths',str(ROOT/'host'),'--paths',str(ROOT/'gui'),'--collect-data','certifi','--specpath',str(ROOT/'.build/specs')]
    if sys.platform=='darwin':
        command(common+['--console','--name','usb-ai-bridge','--distpath',str(ROOT/'.build/bridge-dist'),'--workpath',str(ROOT/'.build/bridge'),'bridge_entry.py'])
        extra=['--icon',str(ROOT/'gui/app.icns'),'--osx-bundle-identifier','local.usb-ai-dashboard.app']
    else:
        raw=(ROOT/'gui/app.icns').read_bytes();offset=8;png=None
        while offset<len(raw):
            kind=raw[offset:offset+4];size=struct.unpack_from('>I',raw,offset+4)[0]
            if kind==b'ic08':png=raw[offset+8:offset+size];break
            offset+=size
        icon=ROOT/'.build/app.ico';icon.parent.mkdir(exist_ok=True)
        if png:icon.write_bytes(struct.pack('<HHH',0,1,1)+struct.pack('<BBBBHHII',0,0,0,0,1,32,len(png),22)+png)
        extra=['--icon',str(icon)] if png else []
    command(common+['--windowed','--name',NAME,'--add-data',str(ROOT/'gui/chevron.png')+os.pathsep+'gui','--add-data',str(ROOT/'gui/assets')+os.pathsep+'gui/assets','--distpath',str(ROOT/'dist'),'--workpath',str(ROOT/'.build/gui')]+extra+['app.py'])
    appdir=ROOT/'dist'/(NAME+'.app' if sys.platform=='darwin' else NAME)
    notices=appdir/('Contents/Resources/ThirdPartyLicenses' if sys.platform=='darwin' else 'ThirdPartyLicenses')
    for package in ('PySide6-Essentials','shiboken6','pyserial','certifi'):
        dist=metadata.distribution(package)
        for file in dist.files or []:
            if any(word in str(file).lower() for word in ('license','copying','notice')):
                source=Path(dist.locate_file(file))
                if source.is_file():
                    dest=notices/package/str(file);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,dest)
    if sys.platform=='darwin':
        bundle=ROOT/'dist'/(NAME+'.app');target=bundle/'Contents/Resources/bridge'
        shutil.copytree(ROOT/'.build/bridge-dist/usb-ai-bridge',target,dirs_exist_ok=True,symlinks=True)
        path=bundle/'Contents/Info.plist';info=plistlib.loads(path.read_bytes());info.update(CFBundleShortVersionString='2.3.0',CFBundleVersion='6');path.write_bytes(plistlib.dumps(info))
        command(['codesign','--force','--deep','--sign','-',str(bundle)])
        command(['ditto','-c','-k','--sequesterRsrc','--keepParent',str(bundle),str(ROOT/'dist'/(FILE_PREFIX+'-macOS.zip'))])
    else:
        shutil.make_archive(str(ROOT/'dist'/(FILE_PREFIX+'-Windows')),'zip',ROOT/'dist',NAME)
    print('Built:',ROOT/'dist')
if __name__=='__main__':main()
