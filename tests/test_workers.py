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

    def task(self,action='summary',**extra):
        return dict(date='2026-01-03',scope='投影',facts='用户决定缩短投影内容。',action=action,**extra)

    def test_manual_handoff_links_and_stale_reply(self):
        self.config(self.manual,self.off)
        self.batch()
        task=self.task('handoff')
        hand=self.call('submit','talk','two',payload=task)
        self.assertEqual(hand['skills'],['project-maintenance','project-handoff'])
        self.assertIn('给下一位助手',hand['prompt'])
        self.assertIn('记录/one.md',hand['prompt'])
        self.assertEqual(self.call('status','talk','two')['status'],'pending')
        first=self.call('submit','talk','one',payload=self.task())
        self.assertEqual(first['skills'],['project-maintenance'])
        self.assertIn('对照项目记录',first['prompt'])
        self.assertNotIn('给下一位助手',first['prompt'])
        one=self.call('update','talk','one',payload=dict(first['envelope'],result=self.answer))
        self.assertNotIn('card',one)
        self.assertFalse((self.root/'AgentWorkspace/项目/talk/HANDOFF.md').exists())
        answer=dict(self.answer,handoff='接着核对备注')
        with self.assertRaisesRegex(ValueError,'上下文'):
            self.call('update','talk','two',payload=dict(hand['envelope'],result=answer))
        renewed=self.call('submit','talk','two',payload=task)
        self.assertIn('精简投影',renewed['prompt'])
        receipt=self.call('update','talk','two',payload=dict(renewed['envelope'],result=answer))
        self.assertEqual(self.call('status','talk','two'),receipt)
        self.assertEqual((self.root/receipt['handoff']).read_bytes(),(self.root/receipt['snapshot']).read_bytes())
        board=(self.root/receipt['board']).read_text('utf8')
        self.assertIn('日常/two.md',board)
        self.assertIn('记录/one.md',board)
        self.assertEqual(board.count('<!-- superagent-current -->'),1)
        self.assertFalse((self.root/'myprofile/项目卡').exists())
        self.run.assert_not_called()

    def test_close_requires_evidence_and_only_writes_justified_card(self):
        self.config(self.cli,self.off)
        self.batch()
        with self.assertRaises(ValueError):
            self.call('submit','talk','bad','--run',payload=self.task('close',publish=True))
        with self.assertRaises(ValueError):
            self.call('submit','talk','bad','--run',payload=self.task('summary',publish=True))
        self.run.assert_not_called()
        task=self.task('close',basis='本人确认整个试讲结束并复盘',publish=True)
        self.fake_result(dict(self.answer,card={'decision':'hold','reason':'缺实测依据'}))
        held=self.call('submit','talk','pause','--run',payload=task)
        self.assertEqual(held['status'],'hold')
        self.assertIn('缺实测依据',(self.root/held['record']).read_text('utf8'))
        self.assertFalse((self.root/'myprofile/项目卡').exists())
        self.fake_result(self.answer)
        short=self.call('submit','talk','short','--run',payload=dict(task,publish=False))
        self.assertNotIn('card',short)
        card=dict(decision='new',title='试讲经验',conclusion='保留结论',scope='投影第 4 页',evidence='试讲反馈')
        self.fake_result(dict(self.answer,card=card))
        saved=self.call('submit','talk','final','--run',payload=task)
        self.assertIn('复盘本人的决定',self.run.call_args.kwargs['input'].decode())
        self.assertEqual(saved['skills'],['project-maintenance','project-retrospective'])
        self.assertEqual((self.root/saved['version']).read_bytes(),(self.root/saved['card']).read_bytes())
        self.assertEqual(self.call('search','试讲经验')[0]['sources'],[saved['record']])
        self.assertFalse(self.call('audit')['gaps'])
        with self.assertRaises(ValueError):
            self.call('submit','talk','final','--run',payload=dict(task,facts='另一件事'))
        self.assertEqual(self.run.call_count,3)

    def test_archive_revision_preserves_first_version_and_sealed_index(self):
        self.config(self.manual,self.manual)
        paths=self.batch()
        self.call('index',payload=[dict(title='历史教学',scope='演示',conclusion='文字精简',sources=paths)])
        idx=self.root/'myprofile/索引/词项向量.json'
        before=idx.read_bytes()
        task=self.task('archive',basis='用户指定保存此主题',publish=True,subject='timing',topic='发言时长')
        def save(job,decision,conclusion):
            envelope=self.call('submit','talk',job,payload=task)['envelope']
            card=dict(decision=decision,title='计时',conclusion=conclusion,scope='试讲',evidence='本人确认')
            return self.call('update','talk',job,payload=dict(envelope,result=dict(self.answer,card=card)))
        first=save('one','new','三分钟')
        with self.assertRaises(ValueError):
            save('two','new','四分钟')
        second=save('two','update','四分钟')
        self.assertEqual(first['card'],second['card'])
        self.assertIn('三分钟',(self.root/first['version']).read_text('utf8'))
        self.assertIn('四分钟',(self.root/second['card']).read_text('utf8'))
        self.assertEqual(idx.read_bytes(),before)
        self.assertEqual(self.call('search','四分钟')[0]['path'],second['card'])
        self.assertEqual(self.call('recall','--query','四分钟')['results'][0]['id'],second['card'])
        self.assertFalse(self.call('recall','--query','四分钟','--valid','2026-01-01')['results'])
        (self.root/second['card']).write_text('伪造来源',encoding='utf8')
        with self.assertRaises(ValueError):
            self.call('recall','--id',second['card'])
        self.assertFalse((self.root/'myprofile/项目卡/talk/project.md').exists())
        self.run.assert_not_called()

    def test_manual_response_checks_board_and_write_failure_restores_old_files(self):
        self.config(self.manual,self.off)
        self.batch()
        first=self.call('submit','talk','one',payload=self.task())['envelope']
        saved=self.call('update','talk','one',payload=dict(first,result=self.answer))
        task=self.task('close',basis='本人确认结项',publish=True)
        reply=self.call('submit','talk','two',payload=task)['envelope']
        board=self.root/saved['board']
        board.write_text(board.read_text('utf8')+'\n补充决定','utf8')
        card=dict(decision='new',title='试讲',conclusion='精简',scope='第 4 页',evidence='试讲反馈')
        reply['result']=dict(self.answer,card=card)
        with self.assertRaisesRegex(ValueError,'上下文'):
            self.call('update','talk','two',payload=reply)
        renewed=self.call('submit','talk','two',payload=task)['envelope']
        renewed['result']=reply['result']
        before={p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        write=app.b.write
        def fail_receipt(root,path,content):
            if '仓管回执' in path:
                raise OSError('测试写入中断')
            return write(root,path,content)
        with patch.object(app.b,'write',side_effect=fail_receipt),self.assertRaises(OSError):
            self.call('update','talk','two',payload=renewed)
        self.assertEqual(before,{p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()})
        self.assertEqual(self.call('update','talk','two',payload=renewed)['status'],'done')
        self.run.assert_not_called()

    def test_new_projects_and_no_history_are_isolated(self):
        self.config(self.manual,self.off)
        self.call('plan',payload={'empty':{'name':'新建项目','sources':[]}})
        self.call('seal')
        info={'name':'另一个项目','directory':str(self.root.parent)}
        registered=self.call('register','other',payload=info)
        self.assertEqual(registered,self.call('register','other',payload=info))
        self.assertEqual((self.root/'AgentWorkspace/首页.md').read_text('utf8').count('项目/other/'),1)
        with self.assertRaises(ValueError):
            self.call('register','same',payload=info)
        packet=self.call('submit','empty','first',payload=self.task())['envelope']
        with self.assertRaises(ValueError):
            self.call('update','other','first',payload=dict(packet,result=self.answer))
        self.call('update','empty','first',payload=dict(packet,result=self.answer))
        other=self.call('submit','other','first',payload=self.task('handoff'))
        self.assertNotIn('精简投影',other['prompt'])
        self.assertEqual(other['role'],'keeper-other')
        self.assertTrue(self.call('audit')['sealed'])
        self.run.assert_not_called()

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
        self.assertEqual(self.call('recall','--query','结论')['results'][0]['text'],'只放结论')
        self.assertIn(paths[0],self.run.call_args.kwargs['input'].decode())
        self.assertNotIn('虚构试讲',self.run.call_args.kwargs['input'].decode())
        with self.assertRaises(ValueError):
            self.call('distill','--run')
        self.run.assert_called_once()
