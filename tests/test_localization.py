import json
import os
from pathlib import Path
import sys
import unittest

BASE=Path(__file__).resolve().parents[1]
SIM=Path(os.environ.get('AMRSIM_ROOT',r'C:/Users/maxim/Downloads/doc-1790342627/amrsim-participants'))
sys.path[:0]=[str(BASE),str(SIM)]
from controller import Controller
from amrsim.params import controller_config

class LocalizationTests(unittest.TestCase):
    def setUp(self):
        self.sc=json.loads((SIM/'scenarios/01_clear.json').read_text())
        self.cfg=controller_config()
        self.pose=[self.sc['start'][key] for key in ('x','y','theta')]
        m=self.sc['missions'][0];p=self.sc['map']['points'][m['to']]
        self.obs=dict(t=0.,odom=dict(dx=0.,dy=0.,dtheta=0.),imu=dict(heading=self.pose[2],yaw_rate=0.),
            lidar=dict(ranges=[float('nan')]*360),gnss=dict(valid=False,x=None,y=None,hdop=None),
            mission=dict(id=m['id'],reference_path=m['reference_path'],goal=[p['x'],p['y'],p['heading']]))
    def test_unknown_start_with_blind_sensors_stays_stopped(self):
        c=Controller(self.sc['map'],self.cfg,None)
        self.obs['lidar']['disabled_beams']=list(range(360))
        out=c.step(self.obs)
        self.assertEqual((out['v'],out['w'],out['status']),(0.,0.,'lost'))
        self.assertIsNone(out['pose_est'])
    def test_unknown_start_without_returns_scans_instead_of_claiming_sensor_failure(self):
        c=Controller(self.sc['map'],self.cfg,None)
        out=c.step(self.obs)
        self.assertEqual(out['status'],'moving')
        self.assertGreater(out['w'],0.)
        self.assertIsNone(out['pose_est'])
        self.assertNotIn('blind sensors',out['note'])
    def test_known_pose_without_returns_is_not_lost(self):
        c=Controller(self.sc['map'],self.cfg,self.pose)
        for _ in range(10):out=c.step(self.obs)
        self.assertNotEqual(out['status'],'lost')
        self.assertNotIn('SENSOR_BLIND',out.get('note',''))
    def test_complete_blackout_brakes_then_lost(self):
        c=Controller(self.sc['map'],self.cfg,self.pose)
        self.obs['lidar']['disabled_beams']=list(range(360))
        for _ in range(10):out=c.step(self.obs)
        self.assertEqual(out['status'],'lost');self.assertEqual(out['v'],0.)
    def test_real_unknown_start_run_moves_and_acquires(self):
        r=json.loads((BASE/'test-results/engineering/v_unknown_start.json').read_text())
        metrics=r['engineering_metrics']
        self.assertGreater(metrics['search_motion_ticks'],0)
        self.assertGreater(metrics['localization_events'],0)
        self.assertLess(max(metrics['acquisition_errors_m']),.2)
        self.assertFalse(r['cheat']);self.assertFalse(r['score']['fatal'])
    def test_sector_is_exactly_30_percent(self):
        from importlib.util import spec_from_file_location,module_from_spec
        spec=spec_from_file_location('faults',BASE/'server/engineering_runner.py')
        mod=module_from_spec(spec);spec.loader.exec_module(mod)
        a,b=mod.PROFILES['v_lidar_30']['sector']
        self.assertEqual(b-a,108)

if __name__=='__main__':unittest.main()
