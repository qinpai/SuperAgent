"""Card-level comparisons. No model, network or real user data."""
from datetime import date
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import superagent as app
from demo_v2 import build, request

r = app.recall


class RecallTests(TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name).resolve()/'demo'
        cls.rows = build(cls.root)

    def ask(self, *args, query='地点', fails=False):
        return request(self.root, 'recall', '--query', query, *args, fails=fails)

    def test_two_clocks(self):
        for flag, cutoff, expected in [
            ('--valid','2025-04-04','东厅'), ('--valid','2025-04-05','西厅'),
            ('--known','2025-04-06','东厅'), ('--known','2025-04-08','西厅')]:
            results = self.ask(flag,cutoff)['results']
            self.assertEqual(len(results),1)
            self.assertIn(expected,results[0]['text'])
        self.assertFalse(self.ask('--valid','2025-04-06','--known','2025-04-06')['results'])
        self.assertFalse(self.ask('--known','2025-04-06',query='蓝鲸')['results'])
        self.assertEqual(len(request(self.root,'search','地点')),1)

    def test_propagation_is_optional(self):
        for mode, count in [('facts',1),('dense',1),('graph',2),('isolated',1),('standard',2)]:
            rows = self.ask('--mode',mode,query='蓝鲸')['results']
            self.assertEqual(len(rows),count)
            self.assertEqual(rows[0]['direct_rank'],1)
            if len(rows)==2:
                self.assertIsNone(rows[1]['direct_rank'])
                self.assertIn('投影设备',rows[1]['text'])
        self.assertFalse(self.ask(query='天文台')['results'])

    def test_direct_lookup_and_snapshot(self):
        res = self.ask()
        row = res['results'][0]
        self.assertTrue(row['sources'])
        self.assertEqual(row['scope'],'本轮活动')
        item = request(self.root,'recall','--id',row['id'],'--version',res['version'])
        self.assertEqual(item['results'][0]['text'],row['text'])
        self.assertFalse(request(self.root,'recall','--id',row['id'],'--valid','2025-04-03')['results'])
        self.ask('--version','another',fails=True)
        self.ask('--limit','0',fails=True)
        self.ask('--valid','2025-02-29',fails=True)
        request(self.root,'recall','--id','',fails=True)

    def test_no_overwrite_or_silent_tampering(self):
        request(self.root,'index',payload=self.rows)
        request(self.root,'index',payload=self.rows[1:],fails=True)
        path = self.root/self.ask()['results'][0]['id']
        data = path.read_bytes()
        try:
            path.write_bytes(data + b'alteration')
            self.ask(fails=True)
        finally:
            path.write_bytes(data)

    def test_withdrawal_and_unknown_dates(self):
        row = r.metadata(dict(retracted=True, created_at='2025-02-01', expired_at='2025-03-01'))
        self.assertFalse(r.visible(row))
        self.assertFalse(r.visible(row,valid=date(2025,2,15)))
        self.assertTrue(r.visible(row,known=date(2025,2,15)))
        self.assertFalse(r.visible(row,known=date(2025,3,1)))
        self.assertTrue(r.visible(r.metadata({})))
        for bad in [{'entities':'标签'}, {'valid_at':'明天'}, {'kind':'未知'}, {'retracted':'false'},
                    {'valid_at':'2025-03-05','invalid_at':'2025-03-02'}]:
            with self.assertRaises(ValueError):
                r.metadata(bad)
