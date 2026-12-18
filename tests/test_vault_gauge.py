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
if __name__=='__main__':unittest.main()
