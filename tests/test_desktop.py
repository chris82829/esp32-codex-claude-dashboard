import json,os,sys,tempfile,time,unittest,hashlib,unicodedata
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'host')]
from settings import defaults,save_config,load_config,new_account,account_environment,account_dir,validate,atomic_json
from providers import ClaudeCredentials,login_command
from dashboard import display_payload

class DesktopTests(unittest.TestCase):
 def setUp(self):
  self.folder=tempfile.TemporaryDirectory();self.env=patch.dict(os.environ,{'USB_DASHBOARD_DATA_DIR':self.folder.name});self.env.start()
 def tearDown(self):self.env.stop();self.folder.cleanup()
 def test_pause_and_interval_are_persistent(self):
  config=defaults();config.update(paused=True,interval=300);save_config(config)
  self.assertTrue(load_config()['paused']);self.assertEqual(load_config()['interval'],300)
 def test_unsupported_interval_is_rejected(self):
  self.assertEqual(validate({'interval':1})['interval'],120)
 def test_profiles_cannot_use_paths(self):
  self.assertNotIn('../other',[a['id'] for a in validate({'accounts':[{'id':'../other','provider':'codex','ready':True}]})['accounts']])
 def test_accounts_use_separate_credentials(self):
  a=new_account('codex','Privat');b=new_account('codex','Arbeit')
  with patch.dict(os.environ,{'OPENAI_API_KEY':'global-secret'}):
   ea=account_environment(a);eb=account_environment(b)
  self.assertNotEqual(ea['CODEX_HOME'],eb['CODEX_HOME']);self.assertNotIn('OPENAI_API_KEY',ea)
  self.assertIn('"file"',(account_dir(a)/'config.toml').read_text())
 def test_claude_keychain_is_profile_specific(self):
  a=new_account('claude','Privat');path=account_environment(a)['CLAUDE_CONFIG_DIR'];store=ClaudeCredentials(path)
  self.assertEqual(store.service,'Claude Code-credentials-'+hashlib.sha256(unicodedata.normalize('NFC',path).encode()).hexdigest()[:8])
 def test_can_select_only_ready_account_of_same_provider(self):
  config=defaults();a=new_account('claude','Neu');config['accounts'].append(a);config['selected']['claude']=a['id'];self.assertEqual(validate(config)['selected']['claude'],'claude-default')
  a['ready']=True;self.assertEqual(validate(config)['selected']['claude'],a['id'])
  config['selected']['codex']=a['id'];self.assertEqual(validate(config)['selected']['codex'],'codex-default')
 def test_design_survives_reload_and_unknown_design_uses_default(self):
  config=defaults();config['design']='classic';save_config(config);self.assertEqual(load_config()['design'],'classic')
  self.assertEqual(validate({'design':'unknown'})['design'],'vaultboy')
 def test_selected_design_is_transmitted_to_device(self):
  states={p:{'id':p,'status':'ok','windows':[]} for p in ('codex','claude')}
  self.assertEqual(display_payload(states,design='classic')['design'],'classic')
 def test_background_is_validated_persisted_and_transmitted(self):
  config=defaults();config['esp_background']='#AABBCC';save_config(config);self.assertEqual(load_config()['esp_background'],'#aabbcc')
  for invalid in ['red','#fff','#1234567','../private',12,None]:self.assertEqual(validate({'esp_background':invalid})['esp_background'],'auto')
  states={p:{'id':p,'status':'ok','windows':[]} for p in ('codex','claude')}
  self.assertEqual(display_payload(states,esp_background=load_config()['esp_background'])['background'],'#aabbcc')
 def test_pause_marks_data_without_overwriting_values(self):
  states={p:{'id':p,'status':'ok','fetched':int(time.time()),'windows':[{'label':'WOCHE','used':49}]} for p in ('codex','claude')}
  result=display_payload(states,paused=True)['providers'][0]
  self.assertEqual(result['status'],'paused');self.assertEqual(result['windows'][0]['used'],49);self.assertEqual(states['codex']['status'],'ok')
 def test_long_interval_does_not_incorrectly_mark_old_data(self):
  states={p:{'id':p,'status':'ok','fetched':int(time.time())-200,'windows':[{'used':49}]} for p in ('codex','claude')}
  self.assertEqual(display_payload(states,stale_after=600)['providers'][0]['status'],'ok')
if __name__=='__main__':unittest.main()
