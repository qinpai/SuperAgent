"""External tools are simulated. This suite starts no agents or services."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import superagent as app


class WorkerTests(TestCase):
    def call(self,*args,payload=None):
        argv=['superagent.py','--root',str(self.root),*args]
        with patch.object(sys,'argv',argv),patch.object(app,'stdin',return_value=payload),redirect_stdout(StringIO()):
            return app.main()

    def setUp(self):
        self.root=Path(self.enterContext(TemporaryDirectory())).resolve()/'private'
        self.run=self.enterContext(patch('workers.subprocess.run',side_effect=AssertionError('unplanned launch')))
        self.setup=self.call('setup')
        self.off={'mode':'off'}
        self.cli={'mode':'cli','tool':'受托工具','argv':[sys.executable,'test-adapter']}
        self.manual={'mode':'manual','tool':'单独的工作窗口'}
        self.packet={'date':'2026-01-01','facts':'第 4 页只放结论','scope':'试讲','handoff':False}
        self.plan={'talk':{'name':'虚构试讲','sources':['one']}}
        self.answer={'current':'结论','changes':'精简投影','next':'排练','gaps':'无'}

    def config(self,keeper,distill):
        return self.call('configure',payload={'keeper':keeper,'distill':distill})

    def batch(self):
        self.call('plan',payload=self.plan)
        item=dict(type='要求',form='摘要',user='只留结论',context='投影',state='当时有效',at='第 5 轮')
        self.call('add','talk','one',payload=dict(coverage='测试',work='试讲',changes='缩短',pending='无',cards=[item]))
        paths=self.call('seal')['unreviewed']
        self.call('review',payload={'approved':paths,'note':'仅限本次试讲'})
        return paths

    def fake_result(self,value):
        self.run.side_effect=None
        self.run.return_value=subprocess.CompletedProcess([],0,stdout=json.dumps(value).encode())

    def test_fresh_and_unconfigured_never_start(self):
        status=self.setup['workers']
        self.assertFalse(status['configured'])
        self.assertFalse(status['builtin_fallback'])
        self.assertTrue(status['question'])
        self.batch()
        self.assertTrue((self.root/'AGENTS.md').is_file())
        self.assertTrue((self.root/'AgentWorkspace/项目/talk/AGENTS.md').is_file())
        for args in [('submit','talk','task','--run'),('distill','--run'),('update','talk','task'),('index',)]:
            with self.assertRaises(ValueError):
                self.call(*args,payload=self.packet)
        self.run.assert_not_called()

    def test_each_role_can_be_switched_off(self):
        self.config(self.manual,self.off)
        self.batch()
        preview=self.call('submit','talk','first',payload=self.packet)
        self.assertEqual((preview['role'],preview['status']),('keeper-talk','manual'))
        with self.assertRaises(ValueError):
            self.call('submit','talk','first','--run',payload=self.packet)
        with self.assertRaises(ValueError):
            self.call('distill','--run')
        self.config(self.off,self.manual)
        self.assertEqual(self.call('distill')['status'],'manual')
        with self.assertRaises(ValueError):
            self.call('submit','talk','first',payload=self.packet)
        self.run.assert_not_called()

    def test_cli_preview_setup_and_seal_never_start(self):
        self.config(self.cli,self.cli)
        self.assertEqual(self.call('setup')['workers'],self.call('tools'))
        self.batch()
        self.assertEqual(self.call('submit','talk','first',payload=self.packet)['status'],'preview')
        self.assertEqual(self.call('distill')['status'],'preview')
        with self.assertRaises(ValueError):
            self.call('submit','other','first','--run',payload=self.packet)
        with self.assertRaises(ValueError):
            self.call('update','talk','first',payload={**self.answer,'keeper':'keeper-talk'})
        self.run.assert_not_called()

    def test_failure_does_not_launch_a_replacement_or_write_records(self):
        self.config(self.cli,self.off)
        self.batch()
        with patch('workers.available',return_value=False),self.assertRaises(ValueError):
            self.call('submit','talk','first','--run',payload=self.packet)
        with self.assertRaises(ValueError):
            self.config(dict(self.cli,argv=['untrusted-relative-command']),self.off)
        self.run.assert_not_called()
        self.run.side_effect=subprocess.TimeoutExpired('test',180)
        with self.assertRaises(ValueError):
            self.call('submit','talk','first','--run',payload=self.packet)
        self.run.assert_called_once()
        self.assertFalse((self.root/'AgentWorkspace/项目/talk/当前.md').exists())

    def test_explicit_cli_request_only_once_even_on_replay(self):
        self.config(self.cli,self.manual)
        self.batch()
        self.fake_result(self.answer)
        for existed in (False,True):
            result=self.call('submit','talk','first','--run',payload=self.packet)
            self.assertEqual(result['already_existed'],existed)
            self.assertEqual(result['started'],not existed)
        self.run.assert_called_once()
        args,kwargs=self.run.call_args
        self.assertEqual(args[0],self.cli['argv'])
        self.assertFalse(kwargs['shell'])
        self.assertIn('keeper-talk',kwargs['input'].decode())
        self.assertFalse((self.root/'AgentWorkspace/项目/talk/HANDOFF.md').exists())

    def test_incomplete_input_and_invalid_result_never_trigger_fallback(self):
        self.config(self.cli,self.cli)
        self.call('plan',payload=self.plan)
        with self.assertRaises(ValueError):
            self.call('distill','--run')
        self.run.assert_not_called()
        with self.assertRaises(ValueError):
            self.call('submit','talk','first','--run',payload=self.packet)
        self.run.assert_not_called()

    def test_invalid_external_result_does_not_reroute(self):
        self.config(self.cli,self.off)
        self.batch()
        self.fake_result({'unexpected':'data'})
        with self.assertRaises(ValueError):
            self.call('submit','talk','bad','--run',payload=self.packet)
        self.run.assert_called_once()
        self.assertFalse((self.root/'AgentWorkspace/项目/talk/日常/bad.md').exists())

    def test_distill_is_separate_and_only_sees_approved_cards(self):
        self.config(self.off,self.cli)
        paths=self.batch()
        self.fake_result([dict(sources=paths,title='投影',conclusion='只放结论',scope='第 4 页')])
        self.assertEqual(self.call('distill','--run')['indexed'],1)
        self.assertIn(paths[0],self.run.call_args.kwargs['input'].decode())
        self.assertNotIn('虚构试讲',self.run.call_args.kwargs['input'].decode())
        with self.assertRaises(ValueError):
            self.call('distill','--run')
        self.run.assert_called_once()
