import sys,unittest,time,tempfile,json
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'host'))
from providers import parse_codex,parse_claude,window,UsageError,ClaudeCredentials
from dashboard import display_payload
class UsageTests(unittest.TestCase):
 def test_weekly_primary_is_not_five_hour(self):
  p=parse_codex({'rateLimits':{'primary':{'usedPercent':48,'windowDurationMins':10080,'resetsAt':1800000000}}})
  self.assertEqual(p['windows'][0]['label'],'WOCHE');self.assertEqual(len(p['windows']),1)
 def test_missing_is_not_zero(self):
  for v in [None,True,'12',float('nan'),float('inf')]:self.assertIsNone(window(v))
  with self.assertRaises(UsageError):parse_claude({'five_hour':None})
 def test_claude_windows(self):
  p=parse_claude({'five_hour':{'utilization':5},'seven_day':{'utilization':50}})
  self.assertEqual([x['used'] for x in p['windows']],[5,50])
 def test_window_expiry_does_not_invent_full_quota(self):
  states={x:dict(id=x,name=x,status='ok',fetched=int(time.time()),windows=[{'used':73,'resets':1,'label':'WOCHE'}]) for x in ('codex','claude')}
  result=display_payload(states)['providers'][0]
  self.assertEqual(result['status'],'stale');self.assertEqual(result['windows'][0]['used'],73)
 def test_usb_does_not_include_credentials(self):
  states={x:dict(id=x,name=x,status='ok',fetched=int(time.time()),accessToken='secret',accountId='private',windows=[]) for x in ('codex','claude')}
  self.assertNotIn('secret',str(display_payload(states)));self.assertNotIn('private',str(display_payload(states)))
 def test_refresh_preserves_other_auth_fields(self):
  with tempfile.TemporaryDirectory() as folder,patch.dict('os.environ',{'CLAUDE_CONFIG_DIR':folder}):
   path=Path(folder)/'.credentials.json';path.write_text(json.dumps({'claudeAiOauth':{'accessToken':'old','refreshToken':'r1'},'mcpOAuth':{'keep':True}}))
   store=ClaudeCredentials();data=store.read();data['claudeAiOauth']={'accessToken':'new','refreshToken':'r2'};store.write(data,'r1')
   self.assertEqual(store.read()['mcpOAuth'],{'keep':True});self.assertEqual(store.read()['claudeAiOauth']['accessToken'],'new')
 def test_parallel_login_is_not_overwritten(self):
  with tempfile.TemporaryDirectory() as folder,patch.dict('os.environ',{'CLAUDE_CONFIG_DIR':folder}):
   path=Path(folder)/'.credentials.json';path.write_text(json.dumps({'claudeAiOauth':{'accessToken':'newLogin','refreshToken':'other'}}))
   store=ClaudeCredentials()
   with self.assertRaises(UsageError):store.write({'claudeAiOauth':{'accessToken':'stale','refreshToken':'r2'}},'r1')
   self.assertEqual(store.read()['claudeAiOauth']['accessToken'],'newLogin')
 def test_bounds(self):
  self.assertEqual(window(120)['used'],100);self.assertEqual(window(-3)['used'],0)
if __name__=='__main__':unittest.main()
