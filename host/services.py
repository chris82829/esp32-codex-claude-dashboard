"""Per-user background startup; closing the dashboard never closes the bridge."""
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import time
from settings import data_dir,read_json

LABEL='local.usb-ai-dashboard'
def bridge_command():
    if getattr(sys,'frozen',False):
        bundled=Path(sys.executable).parents[1]/'Resources/bridge/usb-ai-bridge'
        if sys.platform=='darwin' and bundled.is_file():return [str(bundled)]
        return [sys.executable,'--bridge']
    entry=Path(__file__).resolve().parents[1]/'app.py'
    executable=sys.executable
    if os.name=='nt':
        candidate=Path(executable).with_name('pythonw.exe')
        if candidate.exists():executable=str(candidate)
    return [executable,str(entry),'--bridge']

def ensure_bridge():
    if os.getenv('USB_DASHBOARD_NO_AUTOSTART')=='1':return
    base=data_dir();base.mkdir(parents=True,exist_ok=True);command=bridge_command()
    if sys.platform=='darwin':
        path=Path.home()/'Library/LaunchAgents'/f'{LABEL}.plist';path.parent.mkdir(parents=True,exist_ok=True)
        wanted={'Label':LABEL,'ProgramArguments':command,'RunAtLoad':True,'KeepAlive':True,'ThrottleInterval':30,'StandardOutPath':str(base/'service.log'),'StandardErrorPath':str(base/'service-error.log'),'EnvironmentVariables':{'PYTHONUNBUFFERED':'1'}}
        try:old=plistlib.loads(path.read_bytes())
        except (OSError,ValueError):old={}
        running=subprocess.run(['launchctl','print',f'gui/{os.getuid()}/{LABEL}'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
        if old!=wanted or not running:
            subprocess.run(['launchctl','bootout',f'gui/{os.getuid()}/{LABEL}'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            path.write_bytes(plistlib.dumps(wanted));path.chmod(0o600)
            subprocess.run(['launchctl','bootstrap',f'gui/{os.getuid()}',str(path)],check=True)
    elif os.name=='nt':
        import base64,json
        startup=Path(os.environ['APPDATA'])/'Microsoft/Windows/Start Menu/Programs/Startup'
        startup.mkdir(parents=True,exist_ok=True);path=startup/'USB AI Dashboard.lnk'
        values={'path':str(path),'target':command[0],'arguments':subprocess.list2cmdline(command[1:]),'cwd':str(Path(command[0]).parent)}
        data=base64.b64encode(json.dumps(values).encode()).decode()
        script="$c=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('"+data+"'))|ConvertFrom-Json;$s=(New-Object -ComObject WScript.Shell).CreateShortcut($c.path);$s.TargetPath=$c.target;$s.Arguments=$c.arguments;$s.WorkingDirectory=$c.cwd;$s.Save()"
        encoded=base64.b64encode(script.encode('utf-16le')).decode()
        subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-EncodedCommand',encoded],check=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=15,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        old=startup/'USB AI Dashboard.cmd'
        if old.exists():old.replace(startup/'USB AI Dashboard.cmd.disabled')
        service=read_json(base/'state.json',{}).get('service',{})
        if time.time()-service.get('written',0)>20:subprocess.Popen(command,creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        service=read_json(base/'state.json',{}).get('service',{})
        if time.time()-service.get('written',0)>20:subprocess.Popen(command,start_new_session=True)
