import base64,copy,hashlib,json,os,sys,tempfile,time,unittest,zlib
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'host'),str(Path(__file__).resolve().parents[1]/'gui')]
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage,QColor
from settings import defaults,save_config,load_config,validate
from custom_assets import POSES,manifest,image_path,binary_path,complete
from custom_design import import_png,CustomDesignDialog,CustomGauge
from image_sync import ImageSync

class CustomDesignTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
 def setUp(self):
  self.folder=tempfile.TemporaryDirectory();self.env=patch.dict(os.environ,{'USB_DASHBOARD_DATA_DIR':self.folder.name});self.env.start();save_config(defaults())
  self.original=Path(self.folder.name)/'original.png';im=QImage(8,8,QImage.Format_ARGB32);im.fill(QColor('transparent'));im.setPixelColor(4,4,QColor('red'));im.save(str(self.original))
 def tearDown(self):self.env.stop();self.folder.cleanup()
 def images(self):
  key=import_png(self.original);return {group:{pose:key for pose in POSES} for group in ('codex','claude_week')}
 def test_import_survives_original_deletion_and_preserves_transparency(self):
  key=import_png(self.original);self.original.unlink();self.assertTrue(image_path(key).is_file())
  data=binary_path(key,228,152).read_bytes();self.assertEqual(len(data),228*152*3);self.assertEqual(data[2],0);self.assertTrue(any(data[i] for i in range(2,len(data),3)))
 def test_invalid_images_and_paths_are_rejected(self):
  bad=Path(self.folder.name)/'bad.png';bad.write_text('not a PNG')
  with self.assertRaises(ValueError):import_png(bad)
  self.assertEqual(validate({'custom_images':{'codex':{'full':'../private'}}})['custom_images']['codex'],{})
 def test_manifest_has_nine_slots_with_optional_small_set_fallback(self):
  config=defaults();config['custom_images']=self.images();slots=manifest(config);self.assertEqual(set(slots),set(range(9)))
  self.assertEqual(slots[6]['width'],126);self.assertEqual(slots[0]['width'],228)
  for item in slots.values():self.assertEqual(item['crc'],zlib.crc32(item['data']));self.assertEqual(item['hash'],hashlib.sha256(item['data']).hexdigest())
 def test_dialog_save_cancel_and_activation_keep_other_settings(self):
  config=load_config();config['interval']=300;config['paused']=True;save_config(config)
  dialog=CustomDesignDialog();dialog.images=self.images();dialog.reject();self.assertFalse(any(load_config()['custom_images'].values()))
  dialog=CustomDesignDialog();dialog.images=self.images();dialog.save();self.assertEqual(load_config()['design'],'vaultboy')
  dialog=CustomDesignDialog();dialog.save(True);self.assertEqual(load_config()['design'],'custom');self.assertEqual(load_config()['interval'],300);self.assertTrue(load_config()['paused'])
 def test_custom_preview_uses_week_and_five_hour_independently(self):
  gauge=CustomGauge();gauge.setImages(self.images());gauge.setDetails('claude',95);gauge.setValue(100);gauge.resize(320,270);gauge.show();self.app.processEvents()
  self.assertEqual(gauge.pose,'empty');self.assertEqual(gauge.five_remaining,95);self.assertFalse(gauge.grab().isNull());gauge.close()
 def test_transfer_recovers_lost_ack_and_skips_cached_images_on_reconnect(self):
  config=defaults();config['design']='custom';config['custom_images']=self.images();sync=ImageSync();sync.configure(config);items=manifest(config)
  remote={str(k):v['hash'] for k,v in items.items() if k!=0};received=bytearray();commands=[]
  class Serial:
   def write(self,raw):commands.append(json.loads(raw))
  port=Serial();now=1.;dropped=False
  for _ in range(200):
   sync.pump(port,now);now+=.1
   if not commands:continue
   cmd=commands.pop(0);name=cmd['cmd']
   if name=='image_list':sync.handle({'event':'images','slots':remote})
   elif name=='image_begin':sync.handle({'event':'image_ack','slot':0,'offset':len(received)})
   elif name=='image_chunk':
    data=base64.b64decode(cmd['data'])
    if cmd['offset']==len(received):received.extend(data)
    if not dropped:dropped=True;now+=3.1;continue
    sync.handle({'event':'image_ack','slot':0,'offset':len(received)})
   elif name=='image_end':
    self.assertEqual(bytes(received),items[0]['data']);remote['0']=items[0]['hash'];sync.handle({'event':'image_done','slot':0,'hash':items[0]['hash']})
   if sync.status()['ready']==9:break
  self.assertTrue(dropped);self.assertEqual(sync.status()['ready'],9)
  sync.reset();sync.pump(port,now);self.assertEqual(commands.pop()['cmd'],'image_list');sync.handle({'event':'images','slots':remote});sync.pump(port,now+.1);self.assertEqual(commands,[])
 def test_failed_transfer_is_bounded_and_does_not_clear_local_images(self):
  config=defaults();config['design']='custom';config['custom_images']=self.images();sync=ImageSync();sync.configure(config)
  class Serial:
   def write(self,raw):pass
  for now in [1,5,9,13,17,21]:sync.pump(Serial(),now)
  self.assertTrue(sync.status()['error']);self.assertTrue(complete(config['custom_images']))
if __name__=='__main__':unittest.main()
