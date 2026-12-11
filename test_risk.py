import os
os.environ.setdefault('OMP_NUM_THREADS','2')
os.environ.setdefault('OPENBLAS_NUM_THREADS','2')
import unittest
import numpy as np
import pandas as pd
from risk import (features, split, run, scenario, queue, policy_card, POLICIES,
                  paired_interval, reliability, drift_index)

class RiskContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.train,cls.test,cls.metrics,_ = run(130)

    def minimal(self):
        s=pd.DataFrame([dict(account_id='T',snapshot_date='2025-01-01',product='Credit card',tenure=4,balance=10000)])
        o=pd.DataFrame([dict(account_id='T',observed_on=d,utilization=u,dpd=0,paid_share=1.) for d,u in
                        [('2024-11-01',.1),('2024-12-01',.2),('2025-01-01',.3),('2025-01-02',.99)]])
        return s,o

    def test_asof_feature_excludes_future(self):
        s,o=self.minimal()
        e=pd.DataFrame(dict(account_id=['T'],event_date=['2025-03-01']))
        f=features(s,o,e)
        self.assertAlmostEqual(f.util_now.item(),.3)
        self.assertAlmostEqual(f.util_change.item(),.2)
        self.assertEqual(f.history_count.item(),3)
        self.assertEqual(f.event_90d.item(),1)

    def test_label_horizon_boundaries(self):
        s,o=self.minimal()
        for date,label in [('2025-01-01',0),('2025-01-02',1),('2025-04-01',1),('2025-04-02',0)]:
            with self.subTest(date=date):
                self.assertEqual(features(s,o,pd.DataFrame(dict(account_id=['T'],event_date=[date]))).event_90d.item(),label)

    def test_reject_censored_label(self):
        s,o=self.minimal()
        s['snapshot_date']='2026-03-01'
        with self.assertRaises(ValueError):
            features(s,o,pd.DataFrame(dict(account_id=['T'],event_date=['2026-03-03'])))

    def test_no_date_overlap(self):
        dates=pd.date_range('2023-01-01','2025-12-01',freq='MS')
        train,cal,test=split(pd.DataFrame(dict(snapshot_date=dates)))
        self.assertLess(train.snapshot_date.max()+pd.Timedelta(days=90),cal.snapshot_date.min())
        self.assertLess(cal.snapshot_date.max()+pd.Timedelta(days=90),test.snapshot_date.min())
        self.assertEqual(len(test),5)

    def test_output_is_mature_and_unique(self):
        self.assertEqual(len(self.test),650)
        self.assertTrue(self.test.account_id.is_unique)
        self.assertTrue(self.test.pd90.between(0,1).all())
        self.assertTrue((self.test.history_count==3).all())
        self.assertGreater(self.test.event_90d.sum(),0)

    def test_stress_changes_exposure_not_labels(self):
        base=scenario(self.test)
        stress=scenario(self.test,'Severe')
        self.assertTrue((stress.estimated_loss>base.estimated_loss).all())
        pd.testing.assert_series_equal(base.event_90d,stress.event_90d)
        self.assertNotIn('estimated_loss',self.test)

    def test_equal_capacity_and_metrics(self):
        f=scenario(self.test)
        for rule in POLICIES:
            q=queue(f,8,rule)
            self.assertEqual(q.groupby(f.snapshot_date).sum().to_list(),[10]*5)
            c=policy_card(f,8,rule)
            self.assertEqual(c['Reviews'],50)
            self.assertAlmostEqual(c['Recall'],float((q & f.event_90d.astype(bool)).sum()/f.event_90d.sum()))

    def test_ties_are_reproducible_after_shuffling(self):
        f=scenario(self.test)
        f['current_dpd']=0
        f['balance']=100
        q=queue(f,8,'Days past due')
        g=f.sample(frac=1,random_state=44)
        self.assertEqual(set(f[q].account_id),set(g[queue(g,8,'Days past due')].account_id))

    def test_interval_and_calibration(self):
        f=scenario(self.test)
        lo,hi=paired_interval(f,8,200)
        self.assertLessEqual(lo,hi)
        self.assertTrue(np.isfinite([lo,hi]).all())
        self.assertEqual(reliability(f).Accounts.sum(),len(f))
        self.assertGreaterEqual(drift_index(self.train,self.test),0)

if __name__=='__main__':
    unittest.main()
