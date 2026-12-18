"""Install a missing vendor sign-in helper on demand, from official sources only."""
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import tarfile
import urllib.request
import zipfile
from settings import data_dir
from providers import UsageError,find_codex,find_claude

def download(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'USB-AI-Dashboard/2.0'}),timeout=120) as r:return r.read()

def ensure_cli(provider):
    finder=find_codex if provider=='codex' else find_claude
    try:return finder()
    except UsageError:pass
    folder=data_dir()/'bin';folder.mkdir(parents=True,exist_ok=True)
    if provider=='codex':
        target='x86_64-pc-windows-msvc.exe.zip' if os.name=='nt' else ('aarch64' if platform.machine()=='arm64' else 'x86_64')+'-apple-darwin.tar.gz'
        release=json.loads(download('https://api.github.com/repos/openai/codex/releases/latest'))
        asset=next((a for a in release['assets'] if a['name']=='codex-'+target),None)
        if not asset:raise UsageError('Codex-Anmeldung konnte nicht vorbereitet werden.')
        raw=download(asset['browser_download_url'])
        if target.endswith('.zip'):
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                member=next(n for n in z.namelist() if Path(n).name.lower().startswith('codex') and n.endswith('.exe'));binary=z.read(member)
        else:
            with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as t:
                member=next(m for m in t if m.isfile() and Path(m.name).name.startswith('codex'));binary=t.extractfile(member).read()
        dest=folder/('codex.exe' if os.name=='nt' else 'codex')
    elif os.name=='nt':
        base='https://downloads.claude.ai/claude-code-releases';version=download(base+'/stable').decode().strip()
        if not re.fullmatch(r'\d+\.\d+\.\d+(?:-[a-zA-Z0-9.]+)?',version):raise UsageError('Claude-Version nicht lesbar.')
        manifest=json.loads(download(base+'/'+version+'/manifest.json'));expected=manifest['platforms']['win32-x64']['checksum']
        binary=download(base+'/'+version+'/win32-x64/claude.exe')
        if hashlib.sha256(binary).hexdigest()!=expected:raise UsageError('Claude-Download konnte nicht geprüft werden.')
        dest=folder/'claude.exe'
    else:
        installer=folder/'claude-install.sh';installer.write_bytes(download('https://claude.ai/install.sh'))
        result=subprocess.run(['/bin/bash',str(installer),'stable'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=240)
        if result.returncode:raise UsageError('Claude-Anmeldung konnte nicht vorbereitet werden.')
        return find_claude()
    temp=dest.with_suffix('.download');temp.write_bytes(binary)
    if os.name!='nt':temp.chmod(0o700)
    os.replace(temp,dest);return str(dest)
