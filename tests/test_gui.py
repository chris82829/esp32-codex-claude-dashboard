import json,os,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'host'),str(Path(__file__).resolve().parents[1]/'gui')]
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from settings import defaults,save_config,load_config,data_dir,atomic_json,new_account
from app_gui import MainWindow,LoginDialog,STYLE,quota_summary,reset_text

class GuiTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.app=QApplication.instance() or QApplication([]);cls.app.setStyleSheet(STYLE)
 def setUp(self):
  self.folder=tempfile.TemporaryDirectory();self.env=patch.dict(os.environ,{'USB_DASHBOARD_DATA_DIR':self.folder.name});self.env.start();self.config=defaults();save_config(self.config)
  self.state={'providers':[],'accounts':[{'id':p,'account':p+'-default','status':'ok','plan':'pro','fetched':int(time.time()),'windows':[{'label':'WOCHE','used':48 if p=='codex' else 5}]} for p in ('codex','claude')],'service':{'usb':True,'written':time.time()}}
  atomic_json(data_dir()/'state.json',self.state);self.window=MainWindow();self.window.show();self.app.processEvents()
 def tearDown(self):self.window.close();self.window.deleteLater();self.app.processEvents();self.env.stop();self.folder.cleanup()
 def test_pause_resume_and_refresh_button(self):
  QTest.mouseClick(self.window.pause,Qt.LeftButton);self.assertTrue(load_config()['paused']);self.assertFalse(self.window.refresh.isEnabled());self.assertEqual(self.window.cards[0].number.text(),'52%')
  QTest.mouseClick(self.window.pause,Qt.LeftButton);self.assertFalse(load_config()['paused']);self.assertTrue(self.window.refresh.isEnabled())
 def test_mouse_can_open_interval_popup(self):
  QTest.mouseClick(self.window.interval,Qt.LeftButton);self.app.processEvents();self.assertTrue(self.window.interval.view().isVisible());self.window.interval.hidePopup()
 def test_interval_dropdown_updates_config(self):
  self.window.interval.setCurrentIndex(self.window.interval.findData(300));self.assertEqual(load_config()['interval'],300)
 def test_switch_account_does_not_reuse_another_accounts_quota(self):
  account=new_account('codex','Arbeit');account['ready']=True;self.config['accounts'].append(account);save_config(self.config)
  self.state['accounts'].append({'id':'codex','account':account['id'],'status':'ok','fetched':int(time.time()),'windows':[{'label':'WOCHE','used':12}]});atomic_json(data_dir()/'state.json',self.state)
  self.window.update_state();card=self.window.cards[0];self.assertFalse(card.accounts.isHidden());card.accounts.setCurrentIndex(card.account_ids.index(account['id']));self.window.update_state();self.assertEqual(card.number.text(),'88%');self.assertEqual(load_config()['selected']['codex'],account['id'])
 def test_design_selection_is_saved_and_updates_both_cards(self):
  self.window.design.setCurrentIndex(self.window.design.findData('classic'))
  self.assertEqual(load_config()['design'],'classic')
  self.assertTrue(all(c.stack.currentIndex()==1 for c in self.window.cards))
  self.window.design.setCurrentIndex(self.window.design.findData('vaultboy'))
  self.assertTrue(all(c.stack.currentIndex()==0 for c in self.window.cards))
 def test_single_account_dropdown_hidden_and_status_goes_red_when_paused(self):
  card=self.window.cards[0];self.assertTrue(card.accounts.isHidden());self.assertIn('#219653',card.status.styleSheet())
  QTest.mouseClick(self.window.pause,Qt.LeftButton);self.assertIn('#c73838',card.status.styleSheet())
 def test_vault_hides_the_large_number_but_classic_keeps_it(self):
  card=self.window.cards[0];self.assertTrue(card.number.isHidden())
  self.window.design.setCurrentIndex(self.window.design.findData('classic'));self.assertFalse(card.number.isHidden())
 def test_limit_summary_uses_remaining_quota_and_reset_time(self):
  reset=int(time.time())+3600
  text=quota_summary({'label':'5 STUNDEN','minutes':300,'used':22,'resets':reset})
  import datetime
  self.assertEqual(text,'5 Stunden Limit zu 78% bis '+datetime.datetime.fromtimestamp(reset).astimezone().strftime('%H:%M'))
  self.assertIn('unbekannt',quota_summary({'label':'WOCHE','used':50}))
  self.assertIn('Limit-Reset:',self.window.cards[0].reset.text())
 def test_vault_artwork_shows_weekly_quota_without_weekly_text(self):
  self.state['accounts'][1]['windows']=[{'label':'5 STUNDEN','used':22},{'label':'WOCHE','used':72}]
  atomic_json(data_dir()/'state.json',self.state);self.window.update_state();card=self.window.cards[1]
  self.assertEqual(card.bar.remaining,28);self.assertEqual(card.window.text(),'');self.assertTrue(card.second_label.isHidden());self.assertIn('5 Stunden Limit zu 78%',card.reset.text())
  self.state['accounts'][1]['windows']=self.state['accounts'][1]['windows'][:1];atomic_json(data_dir()/'state.json',self.state);self.window.update_state();self.assertIsNone(card.bar.remaining)
  self.window.design.setCurrentIndex(self.window.design.findData('classic'));self.assertFalse(card.second_label.isHidden())
 def test_vault_claude_has_two_independent_pictures_and_no_footer_text(self):
  self.state['accounts'][1]['windows']=[{'label':'5 STUNDEN','used':5},{'label':'WOCHE','used':90}]
  atomic_json(data_dir()/'state.json',self.state);self.window.update_state();card=self.window.cards[1]
  self.assertEqual(card.bar.remaining,10);self.assertEqual(card.bar.five_remaining,95);self.assertEqual(card.bar.provider,'claude')
  self.assertTrue(card.reset.isHidden());self.assertTrue(card.window.isHidden());self.assertTrue(card.second_label.isHidden())
  self.window.design.setCurrentIndex(self.window.design.findData('classic'));self.assertFalse(card.reset.isHidden())
 def test_background_picker_saves_cancel_keeps_and_reset_restores(self):
  from PySide6.QtGui import QColor
  with patch('app_gui.QColorDialog.getColor',return_value=QColor('#123456')):QTest.mouseClick(self.window.background,Qt.LeftButton)
  self.assertEqual(load_config()['esp_background'],'#123456')
  with patch('app_gui.QColorDialog.getColor',return_value=QColor()):QTest.mouseClick(self.window.background,Qt.LeftButton)
  self.assertEqual(load_config()['esp_background'],'#123456')
  QTest.mouseClick(self.window.background_reset,Qt.LeftButton);self.assertEqual(load_config()['esp_background'],'auto')
 def test_add_dialog_has_both_providers_and_no_password_field(self):
  dialog=LoginDialog(self.window);self.assertEqual([dialog.provider.itemData(i) for i in range(2)],['codex','claude']);self.assertEqual(dialog.name.maxLength(),36);dialog.reject()
if __name__=='__main__':unittest.main()
