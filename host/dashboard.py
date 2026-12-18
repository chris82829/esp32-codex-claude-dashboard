#!/usr/bin/env python3
"""Local account quotas -> USB serial. No HTTP listener and no third-party server."""
import argparse
import concurrent.futures
import datetime as dt
import json
import logging
import os
from pathlib import Path
import signal
import sys
import time
import serial
import serial.tools.list_ports
from providers import UsageError, codex_limits, claude_limits

from image_sync import ImageSync
from settings import data_dir, load_config, save_config, atomic_json, read_json

def port_name(explicit=None):
    if explicit:return explicit
    ports=[p.device for p in serial.tools.list_ports.comports() if p.vid==0x303a and p.pid in (0x1001,0x4001)]
    if len(ports)==1:return ports[0]
    return None

def open_serial(port):
    s=serial.Serial();s.port=port;s.baudrate=115200;s.timeout=.05;s.write_timeout=1;s.dtr=True;s.rts=False;s.open();return s

def reset_label(epoch):
    if not epoch:return 'Reset nicht gemeldet'
    when=dt.datetime.fromtimestamp(epoch).astimezone();now=dt.datetime.now().astimezone()
    if when.date()==now.date():return 'Heute '+when.strftime('%H:%M')
    weekdays=['Mo','Di','Mi','Do','Fr','Sa','So']
    return weekdays[when.weekday()]+' '+when.strftime('%H:%M')

def display_payload(states, paused=False, stale_after=180, design="vaultboy", esp_background="auto"):
    providers=[]
    now=int(time.time())
    for key in ('codex','claude'):
        raw=states[key]
        # Only this whitelist is sent to USB or stored. No account IDs/tokens.
        p={k:raw[k] for k in ('id','name','status','plan','source','fetched','error') if k in raw}
        p['windows']=[]
        for original in raw.get('windows',[])[:2]:
            w={k:original[k] for k in ('label','used','resets','minutes') if k in original}
            w['resetText']=reset_label(w.get('resets'));p['windows'].append(w)
        if p.get('windows') and (now-p.get('fetched',0)>stale_after or any(w.get('resets') and w['resets']<=now for w in p['windows'])):
            p['status']='stale'
        if paused:p['status']='paused'
        providers.append(p)
    return {'v':1,'now':now,'staleAfter':stale_after,'design':design,'background':esp_background,'providers':providers}

def run(args):
    folder=data_dir();folder.mkdir(parents=True,exist_ok=True)
    if os.name!='nt':folder.chmod(0o700)
    lock=open(folder/'bridge.lock','a+b');lock.seek(0);lock.write(b'1');lock.flush();lock.seek(0)
    try:
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError:
        print('Dashboard laeuft bereits.');return 0
    (folder/'bridge.pid').write_text(str(os.getpid()))
    logging.basicConfig(filename=folder/'dashboard.log',level=logging.INFO,format='%(asctime)s %(message)s')
    config=load_config();images=ImageSync();images.configure(config)
    if not (folder/'settings.json').exists():save_config(config)
    saved=read_json(folder/'state.json',{})
    states={p['account']:p for p in saved.get('accounts',[]) if isinstance(p,dict) and p.get('account')}
    for p in saved.get('providers',[]):
        if p.get('id') in ('codex','claude') and p['id']+'-default' not in states:states[p['id']+'-default']=p
    stop=False
    def halt(*_):nonlocal stop;stop=True
    signal.signal(signal.SIGTERM,halt);signal.signal(signal.SIGINT,halt)
    pool=concurrent.futures.ThreadPoolExecutor(max_workers=2)
    futures={};due={};failures={};completed={};urgent=set();last_config=0;last_state=0;last_refresh=config['refresh']
    providers={'codex':codex_limits,'claude':claude_limits};s=None;last_sent=0;last_connect=0;started=time.monotonic();buffer=b'';ack=False;last_ack=0
    def selected_states():
        result={}
        for provider in providers:
            key=config['selected'][provider]
            result[provider]=states.get(key,dict(id=provider,name=provider.capitalize(),status='error',error='Kontodaten werden geladen',windows=[]))
        return result
    def write_state():
        nonlocal last_state
        payload=display_payload(selected_states(),config['paused'],max(180,config['interval']*2),config['design'],config['esp_background'])
        payload['accounts']=[dict(states.get(a['id'],dict(id=a['provider'],status='error',windows=[])),account=a['id'],label=a['label']) for a in config['accounts'] if a['ready']]
        payload['service']={'paused':config['paused'],'interval':config['interval'],'usb':bool(s and time.monotonic()-last_ack<30),'port':s.port if s else None,'written':int(time.time()),'images':images.status()}
        atomic_json(folder/'state.json',payload);last_state=time.monotonic()
        return payload
    try:
        while not stop:
            now=time.monotonic()
            if now-last_config>.5:
                fresh=load_config();last_config=now
                if fresh!=config:
                    old=config;config=fresh;last_sent=0;images.configure(config)
                    if fresh['interval']!=old['interval']:
                        for key in due:due[key]=completed.get(key,0)+fresh['interval']
                    if old['paused'] and not fresh['paused']:
                        urgent.update(a['id'] for a in config['accounts'] if a['ready'])
                        for key in due:due[key]=now
                    write_state()
            accounts={a['id']:a for a in config['accounts'] if a['ready']}
            paused=config['paused'] and not args.print_only
            if config['refresh']!=last_refresh:
                last_refresh=config['refresh']
                urgent.update(accounts)
                for key in due:due[key]=now
            if not paused:
                for key,future in list(futures.items()):
                    if not future.done():continue
                    del futures[key]
                    if key not in accounts:continue
                    try:
                        states[key]=future.result();failures[key]=0
                        logging.info('%s: Kontingent aktualisiert',accounts[key]['provider'])
                    except Exception as e:
                        failures[key]=failures.get(key,0)+1
                        states.setdefault(key,dict(id=accounts[key]['provider'],name=accounts[key]['provider'].capitalize(),windows=[]))
                        states[key]['status']='stale' if states[key].get('windows') else 'error'
                        states[key]['error']=str(e)[:160] if isinstance(e,UsageError) else 'Abfrage fehlgeschlagen. Anmeldung oder Verbindung pruefen.'
                        logging.info('%s: %s',accounts[key]['provider'],states[key]['error'])
                    completed[key]=now
                    due[key]=now+(min(900,max(120,config['interval'])*2**min(failures[key],3)) if failures[key] else config['interval'])
                    if key in urgent:due[key]=now
                    write_state();last_sent=0
                for key,account in accounts.items():
                    if key not in futures and (key in urgent or now>=due.get(key,0)):
                        urgent.discard(key);futures[key]=pool.submit(providers[account['provider']],account)
            if args.print_only:
                if all(key in due for key in accounts) and not futures:
                    print(json.dumps(write_state(),ensure_ascii=False,indent=2));return 0
            else:
                if s is None and now-last_connect>=2:
                    last_connect=now;port=port_name(args.port)
                    if port:
                        try:s=open_serial(port);last_sent=0;images.reset();logging.info('USB verbunden: %s',port)
                        except (serial.SerialException,OSError):pass
                if s:
                    try:
                        if now-last_sent>=10:
                            s.write((json.dumps(display_payload(selected_states(),paused,max(180,config['interval']*2),config['design'],config['esp_background']),ensure_ascii=True,separators=(',',':'))+'\n').encode());last_sent=now
                        images.pump(s,now)
                        chunk=s.read(min(s.in_waiting or 1,4096))
                        if chunk:buffer+=chunk
                        while b'\n' in buffer:
                            line,buffer=buffer.split(b'\n',1)
                            try:event=json.loads(line)
                            except ValueError:continue
                            images.handle(event)
                            if event.get('event')=='refresh' and not paused:
                                for key in due:due[key]=min(due[key],time.monotonic()+1)
                            if event.get('event')=='ready':last_sent=0;images.reset()
                            if event.get('event')=='applied':
                                ack=True;last_ack=now;atomic_json(folder/'device.json',event)
                            if event.get('event')=='bitmap':
                                length=int(event.get('bytes',0))
                                if not 54<=length<=200000:raise serial.SerialException('Invalid screenshot size')
                                raw=bytearray(buffer);buffer=b'';deadline=time.monotonic()+8
                                while len(raw)<length and time.monotonic()<deadline:raw.extend(s.read(min(length-len(raw),4096)))
                                if len(raw)<length:raise serial.SerialException('Screenshot interrupted')
                                (folder/'display.bmp').write_bytes(raw[:length]);buffer=bytes(raw[length:])
                        if len(buffer)>32768:buffer=b''
                        request=folder/'screenshot.request'
                        if request.exists():request.unlink();s.write(b'{"cmd":"screenshot"}\n')
                        if args.once and ack and all(key in due for key in accounts) and not futures:return 0
                    except (serial.SerialException,OSError):
                        s.close();s=None;buffer=b'';last_ack=0;logging.info('USB getrennt; warte auf Wiederanschluss')
            if now-last_state>=5:write_state()
            if args.once and now-started>50:raise UsageError('USB-Test nicht abgeschlossen; Display/Port pruefen.')
            time.sleep(.05)
    finally:
        if s:s.close()
        pool.shutdown(wait=False,cancel_futures=True)
        (folder/'bridge.pid').unlink(missing_ok=True);lock.close()
    return 0

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--port');parser.add_argument('--once',action='store_true');parser.add_argument('--print-only',action='store_true');parser.add_argument('--stop',action='store_true');parser.add_argument('--screenshot',action='store_true');args=parser.parse_args()
    if args.stop:
        try:os.kill(int((data_dir()/'bridge.pid').read_text()),signal.SIGTERM);print('Dashboard wird beendet.')
        except (OSError,ValueError):print('Dashboard laeuft nicht.')
        return 0
    if args.screenshot:
        data_dir().mkdir(parents=True,exist_ok=True);(data_dir()/'screenshot.request').touch();return 0
    try:return run(args)
    except UsageError as e:print(str(e));return 1
if __name__=='__main__':sys.exit(main())
