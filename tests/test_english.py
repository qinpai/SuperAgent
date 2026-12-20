"""Synthetic English sessions only. Never launch a real worker."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import superagent as app
import english


class EnglishTests(TestCase):
    def call(self, *args, data=None):
        argv = ['superagent.py', '--root', str(self.root), *args]
        with patch.object(sys,'argv',argv), patch.object(app,'stdin',return_value=data):
            return app.main()

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()/'data'
        worker = patch('workers.subprocess.run',side_effect=AssertionError('unexpected launch'))
        self.run = worker.start()
        self.addCleanup(worker.stop)
        self.call('setup')
        self.call('plan',data={'demo':{'name':'虚构项目','sources':[]}})
        self.call('seal')
        self.first = self.call('english-setup')
        self.task = dict(action='daily',date='2025-01-06',scope='早餐',practiced=True,
                         summary='能讲出早餐食材',next='What did you cook?')
        self.prep = dict(action='weekly-prepare',date='2025-01-12',week='2025-W02',scope='做饭')
        test = dict(scene='早餐',answer='I made toast.',help='独立',result='独立说出做吐司')
        self.finish = dict(self.prep,action='weekly-finish',completed=True,publish=True,tests=[test])
        self.result = dict(current='周复习',changes='描述食材',next='换个场景',gaps='未测晚餐',weekly='做饭')
        self.card = dict(decision='new',title='本周饮食',conclusion='能说出早餐',
                         scope='早餐',evidence='独立说出烤面包')

    def manual(self):
        self.call('configure',data={'keeper':{'mode':'manual','tool':'用户选择的工具'},'distill':{'mode':'off'}})

    def accept(self, job, packet, **extra):
        env = self.call('submit','english',job,data=packet)['envelope']
        return self.call('update','english',job,data=dict(env,result=dict(self.result,**extra)))

    def save(self, job, **fields):
        return self.call('english-save',job,data=dict(self.task,**fields))

    def test_opening_material_is_local_and_latest(self):
        self.assertEqual(self.first['briefing']['profile'],{})
        self.assertIsNone(self.first['briefing']['lesson'])
        fields=dict(action='preferences',scope='确认',date='2025-01-06',confirmed=True)
        self.call('english-save','a',data=dict(fields,speaking='短句',goal='会话'))
        self.call('english-save','b',data=dict(fields,goal='购物'))
        self.call('english-save','c',data=dict(fields,date='2025-01-01',goal='旧目标'))
        self.save('one',feedback=['请稍等'],errors=['时态'],vocabulary=['plate'])
        self.save('two',summary='能独立表达')
        self.save('back',date='2024-12-30',summary='补记')
        result=self.call('english-resume','--week','2025-W02')
        packet=result['briefing']
        self.assertEqual(packet['profile']['表达习惯']['text'],'短句')
        self.assertEqual(packet['profile']['希望能做的事']['text'],'购物')
        for key in ('state','lesson'):
            self.assertIn('能独立表达',packet[key]['text'])
        self.assertIn('时态',packet['errors']['text'])
        self.assertIn('请稍等',packet['feedback']['text'])
        self.assertIsNone(packet['review']['outline'])
        self.assertNotIn('review',self.call('english-resume')['briefing'])
        self.run.assert_not_called()

    def test_unverified_outline_is_blocked(self):
        self.manual()
        self.save('one')
        self.accept('prep',self.prep)
        path=self.root/english.review_path('2025-W02','复习提纲')
        path.write_text(path.read_text('utf8')+'改写',encoding='utf8')
        with self.assertRaisesRegex(ValueError,'回执'):
            self.call('english-resume','--week','2025-W02')

    def test_first_use_and_optional_preferences(self):
        self.assertTrue(self.first['first_use'])
        self.assertIsNone(self.first['next'])
        self.assertTrue(all((self.root/p).is_file() for p in self.first['files']))
        self.assertIn('纠错',english.read(self.root,english.PAGES[6]))
        packet = dict(action='preferences',date='2025-01-06',scope='首次使用',speaking='短句',listening='慢一点')
        with self.assertRaises(ValueError):
            self.call('english-save','intro',data=packet)
        rec = self.call('english-save','intro',data=dict(packet,confirmed=True))
        self.assertEqual(rec['learning_files'],[english.PAGES[-1]])
        self.assertFalse(self.call('english-setup')['first_use'])
        self.assertTrue(self.call('english-resume')['first_practice'])
        self.assertIn('慢一点',english.read(self.root,english.PAGES[-1]))
        self.assertNotIn('平均可用时间',english.read(self.root,english.PAGES[-1]))
        self.assertIsNone(self.call('english-resume')['date'])
        self.assertFalse(list((self.root/'myprofile').rglob('*.md')))
        self.run.assert_not_called()

    def test_same_day_append_idempotent_backfill_missing_lesson(self):
        a = self.save('one')
        self.assertFalse(a['started'])
        self.assertTrue(self.save('one')['already_existed'])
        with self.assertRaises(ValueError):
            self.save('one',next='Changed')
        self.save('two',next='Was it good?',vocabulary=['make soup'],errors=['时态'])
        self.save('backfill',date='2025-01-01',next='Old prompt')
        state = self.call('english-resume')
        self.assertEqual(state['next'],'Was it good?')
        self.assertFalse(state['first_practice'])
        lesson = self.root/state['source']
        self.assertEqual(lesson.read_text('utf8').count('### 断点'),2)
        self.assertIn('Was it good?',english.read(self.root,a['board']))
        self.assertIn('make soup',english.read(self.root,english.PAGES[8]))
        self.assertIn('时态',english.read(self.root,english.PAGES[9]))
        lesson.unlink()
        state = self.call('english-resume')
        self.assertEqual(state['next'],'Was it good?')
        self.assertTrue(state['gaps'])
        self.assertEqual(state['source'],english.PAGES[10])
        self.run.assert_not_called()

    def test_note_only_and_confirmed_rule(self):
        note = dict(action='daily',practiced=False,scope='反馈',date='2025-01-08',feedback=['等我说完'])
        rule = dict(action='teaching-update',scope='确认',date='2025-01-09',rule='保留思考时间',
                    basis='本人确认',confirmed=True)
        with self.assertRaises(ValueError):
            self.call('english-save','rule',data=rule)
        old = english.read(self.root,english.PAGES[6])
        self.call('english-save','note',data=note)
        self.assertIsNone(self.call('english-resume')['next'])
        self.assertEqual(old,english.read(self.root,english.PAGES[6]))
        self.call('english-save','rule',data=rule)
        self.assertIn(rule['rule'],english.read(self.root,english.PAGES[6]))
        self.assertFalse(list((self.root/'英语素材/每日课稿').iterdir()))
        for invalid in [dict(note,next='not practiced'),dict(note,feedback=[]),
                        dict(self.task,next=''),dict(note,date='2999-01-01')]:
            with self.assertRaises(ValueError):
                self.call('english-save','bad',data=invalid)
        self.run.assert_not_called()

    def test_no_shortcuts_or_unscoped_sends(self):
        self.manual()
        with self.assertRaises(ValueError):
            self.call('submit','english','new',data=self.prep)
        self.save('one')
        for bad in [self.task,self.finish,dict(self.prep,week='2025-W99'),
                    dict(action='close',scope='周末',date='2025-01-11',facts='无',basis='确认',publish=True)]:
            with self.assertRaises(ValueError):
                self.call('submit','english','bad',data=bad)
        with self.assertRaises(ValueError):
            self.call('submit','demo','bad',data=self.prep)
        self.accept('prep',self.prep)
        for bad in [dict(self.finish,completed=False),dict(self.finish,tests=[]),
                    dict(self.finish,tests=[dict(self.finish['tests'][0],answer='未测')])]:
            with self.assertRaises(ValueError):
                self.call('submit','english','bad',data=bad)
        self.assertFalse((self.root/english.CARDS).exists())
        self.run.assert_not_called()

    def test_manual_weekly_scope_card_and_makeup(self):
        self.manual()
        self.save('old',date='2024-12-30',summary='上周其他话题')
        self.save('one')
        self.save('new',date='2025-01-13',summary='下周话题')
        self.call('english-save','pref',data=dict(action='preferences',scope='偏好',date='2025-01-07',
                                                   feeling='私人感受',confirmed=True))
        hand = self.call('submit','english','prep',data=self.prep)
        self.assertEqual(hand['skills'],['project-maintenance','english-weekly-review'])
        for secret in ('上周其他话题','下周话题','私人感受'):
            self.assertNotIn(secret,hand['prompt'])
        self.assertIn('早餐食材',hand['prompt'])
        self.save('extra',next='Who was there?')
        with self.assertRaisesRegex(ValueError,'上下文'):
            self.call('update','english','prep',data=dict(hand['envelope'],result=self.result))
        self.accept('prep',self.prep)
        brief=self.call('english-resume','--week','2025-W02')['briefing']
        self.assertIn('下周话题',brief['state']['text'])
        self.assertNotIn('下周话题',brief['review']['practice']['text'])
        self.assertEqual(brief['review']['outline']['text'],'做饭')
        self.assertNotIn('card',self.accept('short',dict(self.finish,publish=False)))
        hold = self.accept('hold',self.finish,card=dict(decision='hold',reason='缺少依据'))
        self.assertEqual(hold['status'],'hold')
        self.assertFalse((self.root/english.CARDS).exists())
        rec = self.accept('first',self.finish,card=self.card)
        self.assertEqual(rec['card'],english.CARDS+'/2025-W02.md')
        self.assertIn('I made toast.',english.read(self.root,rec['record']))
        again = self.accept('makeup',dict(self.finish,date='2025-01-19'),
                            card=dict(self.card,decision='update',conclusion='能独立复述'))
        self.assertEqual(again['card'],rec['card'])
        self.assertIn('能说出早餐',english.read(self.root,rec['version']))
        self.assertIn('能独立复述',english.read(self.root,rec['card']))
        self.assertEqual([r['path'] for r in self.call('search','饮食')],[rec['card']])
        weekly=self.call('recall','--query','饮食')['results'][0]
        self.assertEqual(weekly['sources'],[again['record']])
        self.assertEqual(weekly['text'],'能独立复述')
        self.assertEqual(self.call('english-resume')['date'],'2025-01-13')
        self.assertFalse((self.root/'myprofile/索引').exists())
        self.assertFalse(self.call('audit')['gaps'])
        self.run.assert_not_called()

    def test_cli_preview_and_explicit_mock(self):
        self.call('configure',data={'keeper':{'mode':'cli','tool':'测试','argv':[sys.executable,'test']},
                                    'distill':{'mode':'off'}})
        self.save('one')
        self.assertFalse(self.call('submit','english','prep',data=self.prep)['started'])
        self.run.assert_not_called()
        self.run.side_effect = None
        self.run.return_value = subprocess.CompletedProcess([],0,stdout=json.dumps(self.result).encode())
        rec = self.call('submit','english','prep','--run',data=self.prep)
        self.assertTrue(rec['started'])
        self.assertEqual(rec['role'],'keeper-english')
        self.run.assert_called_once()

    def test_fresh_english_only_and_rollback(self):
        self.root = self.root.parent/'fresh'
        self.call('setup')
        self.call('plan',data={'english':{'name':'英语口语练习','sources':[]}})
        with self.assertRaises(ValueError):
            self.call('english-setup')
        self.call('seal')
        self.call('english-setup')
        before = english.read(self.root,english.PAGES[10])
        with patch.object(app.b,'write',side_effect=OSError('模拟失败')),self.assertRaises(OSError):
            self.save('fail')
        self.assertEqual(before,english.read(self.root,english.PAGES[10]))
        self.assertFalse(list((self.root/'英语素材/每日课稿').iterdir()))
        self.assertEqual(self.call('status','english','fail')['status'],'pending')
