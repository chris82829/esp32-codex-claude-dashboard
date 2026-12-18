"""Private local configuration and atomic IPC files shared by GUI and bridge."""
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
import uuid

INTERVALS=(60,120,300,600,900)
def data_dir():
    override=os.getenv('USB_DASHBOARD_DATA_DIR')
    if override:return Path(override)
    if sys.platform=='darwin':return Path.home()/'Library/Application Support/USB AI Dashboard'
    if os.name=='nt':return Path(os.getenv('LOCALAPPDATA',str(Path.home()/'AppData/Local')))/'USB AI Dashboard'
    return Path(os.getenv('XDG_STATE_HOME',str(Path.home()/'.local/state')))/'usb-ai-dashboard'

def defaults():
    return {'version':2,'design':'vaultboy','esp_background':'auto','custom_images':{},'paused':False,'interval':120,'refresh':0,'accounts':[
        {'id':'codex-default','provider':'codex','label':'Standard','default':True,'ready':True},
        {'id':'claude-default','provider':'claude','label':'Standard','default':True,'ready':True}],
        'selected':{'codex':'codex-default','claude':'claude-default'}}

def atomic_json(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if os.name!='nt':path.parent.chmod(0o700)
    temp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        fd=os.open(str(temp),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
        os.replace(temp,path)
    finally:temp.unlink(missing_ok=True)

def read_json(path,fallback=None):
    try:return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError,ValueError):return copy.deepcopy(fallback)

def validate(value):
    d=defaults()
    if not isinstance(value,dict):return d
    d['paused']=value.get('paused') is True
    if value.get('design') in ('vaultboy','classic','custom'):d['design']=value['design']
    color=value.get('esp_background')
    if color=='auto':d['esp_background']='auto'
    elif isinstance(color,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',color):d['esp_background']=color.lower()
    custom=value.get('custom_images',{})
    if isinstance(custom,dict):
        for group in ('codex','claude_week','claude_five'):
            images=custom.get(group,{})
            if isinstance(images,dict):d['custom_images'][group]={pose:key for pose,key in images.items() if pose in ('full','mid','empty') and isinstance(key,str) and re.fullmatch('[a-f0-9]{64}',key)}
    interval=value.get('interval')
    if type(interval) is int and interval in INTERVALS:d['interval']=interval
    refresh=value.get('refresh')
    if type(refresh) in (float,int):d['refresh']=refresh
    accounts=[];seen=set()
    for a in value.get('accounts',[]):
        if not isinstance(a,dict):continue
        key=a.get('id');provider=a.get('provider')
        if not isinstance(key,str) or not re.fullmatch('[a-z0-9-]{1,64}',key) or key in seen or provider not in ('codex','claude'):continue
        if a.get('default') and key!=provider+'-default':continue
        accounts.append({'id':key,'provider':provider,'label':str(a.get('label') or 'Konto')[:36],
                         'default':a.get('default') is True,'ready':a.get('ready') is True});seen.add(key)
    if accounts:
        for a in defaults()['accounts']:
            if a['id'] not in seen:accounts.insert(0,a)
        d['accounts']=accounts
    selected=value.get('selected',{})
    for provider in ('codex','claude'):
        requested=selected.get(provider) if isinstance(selected,dict) else None
        if any(a['id']==requested and a['provider']==provider and a['ready'] for a in d['accounts']):d['selected'][provider]=requested
    return d

def load_config():return validate(read_json(data_dir()/'settings.json',defaults()))
def save_config(value):
    config=validate(value);atomic_json(data_dir()/'settings.json',config);return config

def account_dir(account):
    # Config is validated before joining; never use labels or emails as paths.
    if not re.fullmatch('[a-z0-9-]{1,64}',account['id']):raise ValueError('Invalid account ID')
    return data_dir()/'accounts'/account['id']/account['provider']

def account_environment(account):
    env=os.environ.copy()
    if not account.get('default'):
        path=account_dir(account);path.mkdir(parents=True,exist_ok=True)
        if os.name!='nt':path.chmod(0o700)
        for secret in ('OPENAI_API_KEY','CODEX_API_KEY','CODEX_ACCESS_TOKEN','OPENAI_ACCESS_TOKEN','ANTHROPIC_API_KEY','CLAUDE_CODE_OAUTH_TOKEN'):
            env.pop(secret,None)
        env['CODEX_HOME' if account['provider']=='codex' else 'CLAUDE_CONFIG_DIR']=str(path)
        if account['provider']=='codex':
            config=path/'config.toml'
            if not config.exists():config.write_text('cli_auth_credentials_store = "file"\n',encoding='utf-8')
    return env

def new_account(provider,label):
    if provider not in ('codex','claude'):raise ValueError('Unknown provider')
    return {'id':uuid.uuid4().hex,'provider':provider,'label':label.strip()[:36] or 'Neues Konto','default':False,'ready':False}
