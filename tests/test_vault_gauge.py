import sys,unittest
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'gui')]
from vault_gauge import pose_for,point_fill
class VaultGaugeTests(unittest.TestCase):
 def test_thresholds(self):
  for remaining,pose in [(0,'empty'),(1,'empty'),(33.9,'empty'),(34,'mid'),(66.9,'mid'),(67,'full'),(100,'full')]:self.assertEqual(pose_for(remaining),pose)
 def test_six_points_match_the_actual_remaining_quota(self):
  for remaining in [0,1,16.6667,33.3333,49.5,50,58,95,100]:self.assertAlmostEqual(sum(point_fill(remaining,i) for i in range(6)),remaining*6/100)
 def test_missing_data_does_not_show_a_full_limit(self):
  self.assertEqual(sum(point_fill(None,i) for i in range(6)),0)
 def test_invalid_quota_is_rejected(self):
  with self.assertRaises(ValueError):pose_for(float('nan'))
class BackgroundMaskTests(unittest.TestCase):
 def test_edge_background_is_transparent_but_enclosed_white_is_preserved(self):
  sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'packaging'))
  from build_artwork import background_alpha
  from PySide6.QtGui import QImage,QColor
  image=QImage(7,7,QImage.Format_RGB32);image.fill(QColor('white'))
  for y in range(2,5):
   for x in range(2,5):image.setPixelColor(x,y,QColor('black'))
  image.setPixelColor(3,3,QColor('white'));mask=background_alpha(image)
  self.assertEqual(mask[0],0);self.assertEqual(mask[3*7+3],255);self.assertEqual(mask[2*7+2],255)
if __name__=='__main__':unittest.main()
