import unittest
import pandas as pd
from lab import hybrid_ids,hybrid_queue,nondominated,case_data
from risk import queue,scenario

class HybridContracts(unittest.TestCase):
    def setUp(self):
        self.frame=pd.DataFrame(dict(account_id=[f'S{i:02}' for i in range(20)],
            snapshot_date=pd.to_datetime(['2025-08-01']*10+['2025-09-01']*10),
            product=['Credit card']*20,pd90=[.1+i%10*.07 for i in range(20)],
            current_dpd=[i%8 for i in range(20)],balance=[1500+(20-i)**2*200 for i in range(20)],
            event_90d=[int(i%3==0 or i%5==0) for i in range(20)]))

    def test_capacity_and_no_duplicate_ids(self):
        self.assertEqual(hybrid_ids([2,4,5,3],[2,5,4,3],3,67),[2,4,5])

    def test_endpoints_match_existing_policies(self):
        f=scenario(self.frame)
        self.assertTrue(queue(f,40,'Probability').equals(hybrid_queue(f,40,100)))
        self.assertTrue(queue(f,40,'Loss exposure').equals(hybrid_queue(f,40,0)))
        self.assertEqual(hybrid_queue(f,40,50).groupby(f.snapshot_date).sum().to_list(),[4,4])

    def test_event_overlap_and_monthly_totals_reconcile(self):
        data=case_data(self.frame,'Severe')
        p=data['budgets'][20][5]
        both,only,old,neither=p['overlap']
        self.assertEqual(sum(p['overlap']),p['events'])
        self.assertEqual(both+only,p['found'])
        self.assertEqual(both+old,p['baseline'])
        self.assertEqual(sum(row[0] for row in p['months']),p['slots'])
        self.assertEqual(sum(row[3] for row in p['months']),p['found'])

    def test_nondominated_keeps_ties_and_tradeoffs(self):
        pairs=[{'found':10,'loss':100},{'found':11,'loss':90},{'found':9,'loss':100},
               {'found':10,'loss':100}]
        self.assertEqual(nondominated(pairs),[pairs[0],pairs[1],pairs[3]])
