"""Acknowledged, resumable USB image transfer; quota polling keeps running."""
import base64,json,time
from custom_assets import manifest
class ImageSync:
    def __init__(self):self.desired={};self.reset()
    def configure(self,config):
        desired=manifest(config) if config['design']=='custom' else {}
        if {k:v['hash'] for k,v in desired.items()}!={k:v['hash'] for k,v in self.desired.items()}:self.desired=desired;self.reset()
    def reset(self):self.remote=None;self.current=None;self.offset=0;self.waiting=None;self.sent=0;self.retries=0;self.error='';self.failures=0;self.retry_at=0
    def status(self):
        ready=sum((self.remote or {}).get(slot)==item['hash'] for slot,item in self.desired.items())
        return {'ready':ready,'total':len(self.desired),'error':self.error}
    def write(self,serial,command,now):
        serial.write((json.dumps(command,separators=(',',':'))+'\n').encode());self.waiting=command;self.sent=now
    def pump(self,serial,now=None):
        now=time.monotonic() if now is None else now
        if not self.desired or self.failures>=3 or now<self.retry_at:return
        if self.waiting:
            if now-self.sent<3:return
            if self.retries>=3:self.error='Bilder konnten nicht übertragen werden. ESP-Firmware und USB prüfen.';return
            self.retries+=1;self.write(serial,self.waiting,now);return
        if self.remote is None:self.write(serial,{'cmd':'image_list'},now);return
        if self.current is None:
            missing=next((slot for slot,item in self.desired.items() if self.remote.get(slot)!=item['hash']),None)
            if missing is None:return
            self.current=missing;self.offset=0;item=self.desired[missing]
            self.write(serial,{'cmd':'image_begin','slot':missing,'hash':item['hash'],'width':item['width'],'height':item['height'],'bytes':len(item['data']),'crc':item['crc']},now);return
        item=self.desired[self.current]
        if self.offset<len(item['data']):
            chunk=item['data'][self.offset:self.offset+3072]
            self.write(serial,{'cmd':'image_chunk','slot':self.current,'offset':self.offset,'data':base64.b64encode(chunk).decode()},now)
        else:self.write(serial,{'cmd':'image_end','slot':self.current,'hash':item['hash']},now)
    def handle(self,event):
        kind=event.get('event')
        if kind=='images':
            self.remote={int(k):v for k,v in event.get('slots',{}).items() if str(k).isdigit()};self.waiting=None;self.retries=0;self.error='';return
        if kind not in ('image_ack','image_done','image_error') or event.get('slot')!=self.current or self.current is None:return
        if kind=='image_error':
            self.error='Bildübertragung fehlgeschlagen: '+str(event.get('reason','USB prüfen'))[:60];self.current=None;self.waiting=None;self.remote=None;self.failures+=1;self.retry_at=time.monotonic()+10;return
        if kind=='image_done':
            if event.get('hash')==self.desired[self.current]['hash']:
                self.remote[self.current]=event['hash'];self.current=None;self.offset=0;self.waiting=None;self.retries=0;self.error=''
        elif self.waiting and self.waiting.get('cmd') in ('image_begin','image_chunk'):
            offset=event.get('offset')
            if type(offset) is int and 0<=offset<=len(self.desired[self.current]['data']):self.offset=offset;self.waiting=None;self.retries=0
