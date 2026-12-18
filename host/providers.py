"""Read subscription quotas without submitting model requests. Never return credentials."""
import datetime as dt
import getpass
import hashlib
import unicodedata
import json
import math
import os
from pathlib import Path
import queue
import shlex
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

class UsageError(Exception):
    pass

def epoch(value):
    if isinstance(value, bool): return None
    if isinstance(value, (int, float)) and math.isfinite(value):
        return int(value / 1000 if value > 1e12 else value)
    if isinstance(value, str):
        try: return int(dt.datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp())
        except (ValueError, OverflowError): return None
    return None

def window(used, reset=None, minutes=None, label=None):
    if isinstance(used, bool) or not isinstance(used, (int, float)) or not math.isfinite(used):
        return None
    if not label:
        label = 'WOCHE' if minutes and minutes >= 10000 else '5 STUNDEN' if minutes == 300 else f'{minutes} MIN' if minutes else 'LIMIT'
    return dict(label=label[:24], used=round(max(0, min(100, used)), 1), resets=epoch(reset), minutes=minutes)

def find_codex():
    from settings import data_dir
    override = os.getenv('USB_DASHBOARD_CODEX')
    paths = [override,str(data_dir()/'bin'/('codex.exe' if os.name=='nt' else 'codex')), shutil.which('codex'), '/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex', '/Applications/Codex.app/Contents/Resources/codex']
    if os.name == 'nt':
        local = Path(os.getenv('LOCALAPPDATA', str(Path.home()/'AppData/Local')))
        paths += [str(p) for pattern in ['Programs/Codex/**/codex.exe', 'Programs/ChatGPT/**/codex.exe', 'Microsoft/WindowsApps/codex.exe'] for p in local.glob(pattern)]
    for p in paths:
        if p and Path(p).is_file(): return str(p)
    raise UsageError('Codex-Anmeldung fehlt. Codex CLI installieren und codex login ausfuehren.')

def codex_limits(account=None):
    # The installed Codex app-server handles its own login/refresh. Stdio only:
    # no listening socket, no model/thread/turn creation, no token extraction.
    from settings import account_environment
    env=account_environment(account) if account else None
    proc = subprocess.Popen([find_codex(), 'app-server'],env=env, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0) if os.name=='nt' else 0, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
    replies = queue.Queue()
    def read():
        for line in proc.stdout:
            try: replies.put(json.loads(line))
            except (ValueError, TypeError): pass
        replies.put(None)
    threading.Thread(target=read, daemon=True).start()
    def send(obj):
        proc.stdin.write(json.dumps(obj)+'\n'); proc.stdin.flush()
    try:
        send(dict(id=1, method='initialize', params={'clientInfo': {'name':'usb_usage_dashboard','version':'1.0'},'capabilities':{'experimentalApi':True}}))
        deadline = time.monotonic()+25
        while time.monotonic() < deadline:
            try: msg = replies.get(timeout=max(.1, deadline-time.monotonic()))
            except queue.Empty: break
            if msg is None: break
            if msg.get('id') == 1:
                if 'error' in msg: raise UsageError('Codex-Schnittstelle konnte nicht gestartet werden.')
                send({'method':'initialized','params':{}})
                send({'id':2,'method':'account/rateLimits/read','params':{}})
            if msg.get('id') == 2:
                if 'error' in msg: raise UsageError('Codex-Limits nicht verfuegbar. Codex-Anmeldung pruefen.')
                return parse_codex(msg['result'])
        raise UsageError('Codex-Abfrage hat nicht rechtzeitig geantwortet.')
    finally:
        proc.terminate()
        try: proc.wait(timeout=3)
        except subprocess.TimeoutExpired: proc.kill(); proc.wait()
        proc.stdin.close(); proc.stdout.close()

def parse_codex(result):
    limits = result.get('rateLimitsByLimitId', {}).get('codex') or result.get('rateLimits') or {}
    windows = []
    for key in ('primary','secondary'):
        w = limits.get(key)
        if isinstance(w, dict):
            value = window(w.get('usedPercent'), w.get('resetsAt'), w.get('windowDurationMins'))
            if value: windows.append(value)
    if not windows: raise UsageError('Codex liefert fuer dieses Konto kein Abo-Limit.')
    return dict(id='codex',name='Codex',status='ok',plan=str(limits.get('planType') or 'ABO')[:18],source='Konto-Abfrage',fetched=int(time.time()),windows=windows[:2])

def http_json(url, data=None, headers=None):
    raw = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=raw, headers=headers or {})
    req.add_header('User-Agent','claude-cli/2.1.205 (external, cli)')
    if raw is not None: req.add_header('Content-Type','application/json')
    try:
        with urllib.request.urlopen(req,timeout=20) as r: return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code in (401,403): raise UsageError('Claude-Anmeldung erneuern: Claude anmelden starten.') from None
        if e.code == 429: raise UsageError('Claude begrenzt die Abfrage. Neuer Versuch folgt.') from None
        raise UsageError('Claude-Abfrage fehlgeschlagen (HTTP %d).'%e.code) from None
    except (OSError,ValueError): raise UsageError('Claude momentan nicht erreichbar.') from None

class ClaudeCredentials:
    service = 'Claude Code-credentials'
    def __init__(self, config_dir=None):
        directory=config_dir or os.getenv('CLAUDE_CONFIG_DIR')
        self.path = Path(directory or str(Path.home()/'.claude'))/'.credentials.json'
        self.service='Claude Code-credentials'
        if directory:
            suffix=hashlib.sha256(unicodedata.normalize('NFC',str(directory)).encode()).hexdigest()[:8]
            self.service+='-'+suffix
        self.kind = 'file' if self.path.is_file() else 'keychain' if sys.platform == 'darwin' else 'missing'
    def read(self):
        try:
            if self.kind == 'file': data = json.loads(self.path.read_text())
            elif self.kind == 'keychain':
                p = subprocess.run(['/usr/bin/security','find-generic-password','-s',self.service,'-w'],capture_output=True,text=True,timeout=20)
                if p.returncode: raise UsageError('Claude einmal anmelden: Claude anmelden.command')
                data = json.loads(p.stdout)
            else: raise UsageError('Claude einmal anmelden: claude auth login')
            oauth = data.get('claudeAiOauth') or {}
            if not oauth.get('accessToken'): raise UsageError('Claude-Abo-Anmeldung fehlt: claude auth login')
            return data
        except (OSError,ValueError,subprocess.TimeoutExpired): raise UsageError('Claude-Zugangsdaten nicht lesbar. Anmeldung pruefen.') from None
    def write(self, data, old_refresh):
        # Preserve unrelated fields; do not overwrite a concurrent fresh login.
        current = self.read()
        if current['claudeAiOauth'].get('refreshToken') != old_refresh:
            raise UsageError('Claude-Anmeldung wurde gleichzeitig geaendert. Neuer Versuch folgt.')
        current['claudeAiOauth'] = data['claudeAiOauth']
        text = json.dumps(current)
        if self.kind == 'file':
            temp = self.path.with_name('.credentials-usb.tmp')
            fd=os.open(str(temp),os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
            with os.fdopen(fd,'w') as f: f.write(text);f.flush();os.fsync(f.fileno())
            os.replace(temp,self.path)
        else:
            # Sensitive values go through stdin, not command arguments or logs.
            cmd='add-generic-password -U -s '+shlex.quote(self.service)+' -a '+shlex.quote(getpass.getuser())+' -w '+shlex.quote(text)+'\n'
            p=subprocess.run(['/usr/bin/security','-i'],input=cmd,capture_output=True,text=True,timeout=20)
            if p.returncode or 'Error:' in p.stderr: raise UsageError('Erneuerte Claude-Anmeldung konnte nicht gespeichert werden.')
            verified=self.read()
            if verified['claudeAiOauth'].get('accessToken') != data['claudeAiOauth'].get('accessToken'):raise UsageError('Erneuerte Claude-Anmeldung wurde nicht korrekt gespeichert.')

def claude_limits(account=None):
    from settings import account_dir
    directory=str(account_dir(account)) if account and not account.get('default') else None
    store=ClaudeCredentials(directory);creds=store.read();auth=creds['claudeAiOauth']
    expires=epoch(auth.get('expiresAt'))
    if expires and expires < time.time()+60:
        old_refresh=auth.get('refreshToken')
        if not old_refresh: raise UsageError('Claude-Anmeldung abgelaufen. claude auth login ausfuehren.')
        token=http_json('https://claude.ai/v1/oauth/token',data={'grant_type':'refresh_token','refresh_token':old_refresh,'client_id':'9d1c250a-e61b-44d9-88ed-5944d1962f5e'})
        if not token.get('access_token'): raise UsageError('Claude-Anmeldung konnte nicht erneuert werden.')
        auth['accessToken']=token['access_token'];auth['refreshToken']=token.get('refresh_token',old_refresh);auth['expiresAt']=int(time.time()*1000)+int(token.get('expires_in',3600))*1000
        store.write(creds,old_refresh)
    usage=http_json('https://api.anthropic.com/api/oauth/usage',headers={'Authorization':'Bearer '+auth['accessToken'],'anthropic-beta':'oauth-2025-04-20'})
    return parse_claude(usage,auth.get('subscriptionType') or 'ABO')

def parse_claude(usage,plan='ABO'):
    windows=[]
    for names,label,mins in [(('five_hour','session','5h'),'5 STUNDEN',300),(('seven_day','weekly','7d','seven_day_oauth_apps'),'WOCHE',10080)]:
        for name in names:
            item=usage.get(name)
            if not isinstance(item,dict): continue
            w=window(item.get('utilization',item.get('used_percent',item.get('used'))),item.get('resets_at',item.get('reset_at')),mins,label)
            if w: windows.append(w);break
    if not windows:
        for item in usage.get('limits') or []:
            if not isinstance(item,dict):continue
            kind=item.get('kind','')
            if kind not in ('five_hour','session','weekly','seven_day'):continue
            w=window(item.get('percent'),item.get('resets_at'),300 if kind in ('five_hour','session') else 10080)
            if w:windows.append(w)
    if not windows:raise UsageError('Claude liefert derzeit kein lesbares Abo-Limit.')
    return dict(id='claude',name='Claude',status='ok',plan=str(plan)[:18],source='Konto-Abfrage',fetched=int(time.time()),windows=windows[:2])


def find_claude():
    from settings import data_dir
    for candidate in [str(data_dir()/'bin'/('claude.exe' if os.name=='nt' else 'claude')),os.getenv('USB_DASHBOARD_CLAUDE'),shutil.which('claude'),str(Path.home()/'.local/bin/claude'),str(Path.home()/'.local/bin/claude.exe')]:
        if candidate and Path(candidate).is_file():return candidate
    raise UsageError('Claude-Anmeldung benoetigt Claude Code. Installation: code.claude.com/docs/en/setup')

def login_command(account):
    from settings import account_environment
    command=[find_codex(),'login'] if account['provider']=='codex' else [find_claude(),'auth','login','--claudeai']
    return command,account_environment(account)
