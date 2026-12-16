"""Only synthetic, local data. No access to real chat directories."""
import json
from pathlib import Path
import tempfile
import unittest
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from demo import request
import sources


def dump(rows):
    return b''.join((json.dumps(x)+'\n').encode() for x in rows)


class TestDeploy(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.tmp=Path(work.name).resolve()
        self.root=self.tmp/'Superagent-Data'
        request(self.root,'setup')

    def test_doubao(self):
        p=self.tmp/'one/agents/agent/system/trajectory.jsonl'
        p.parent.mkdir(parents=True)
        p.write_bytes(dump([{'role':'user','content':'投影只留结论'},
                            {'role':'assistant','tool_calls':[{}]}, {'role':'tool','content':'hidden'},
                            {'role':'assistant','content':'已修改'}, {'role':'user','content':'api_key=sample'}]))
        key=request(self.root,'scan','doubao','--base',str(self.tmp))['items'][0]['source']
        data=request(self.root,'read','doubao',key,'--base',str(self.tmp))
        self.assertEqual([v.get('text') for v in data['messages']],['投影只留结论','已修改',None])
        self.assertIn('gap',data['messages'][-1])
        p.write_bytes(b'{bad')
        request(self.root,'read','doubao',key,'--base',str(self.tmp),fails=True)

    def test_dsh(self):
        try:
            from compression.zstd import compress
        except ImportError:
            try:
                from zstandard import compress
            except ImportError:
                self.skipTest('zstandard not installed')
        for depth in (0,1):
            path=self.tmp/f'folder/session-{depth}/session.v4.jsonl.zstd'
            path.parent.mkdir(parents=True)
            messages=[{'type':'session','version':4,'delegationDepth':depth}]
            for k in ('runtime-context','agent-instructions','user','retry','time-context','user-approval'):
                messages.append({'type':'user/message','data':{'source':{'kind':k},'content':[{'type':'text','text':k}]}})
            path.write_bytes(compress(dump(messages))+compress(dump([{'type':'assistant/message','data':{'message':
                   {'content':[{'type':'tool-call','text':'private'}, {'type':'text','text':'ok'}]}}}])))
        rows=sources.scan('dsh',self.tmp)['items']
        self.assertEqual(len(rows),2)
        self.assertEqual([m['text'] for m in sources.page('dsh',rows[0]['source'],self.tmp)['messages']],['user','ok'])
        with self.assertRaises(ValueError):
            sources.page('dsh',rows[1]['source'],self.tmp)

    def test_codex(self):
        p=self.tmp/'2026/01/02/rollout-example.jsonl'
        p.parent.mkdir(parents=True)
        events=[{'type':'session_meta','payload':{'source':'cli'}},
                {'type':'event_msg','payload':{'type':'user_message','message':'duplicate'}}]
        for role,msg in [('user','# AGENTS.md instructions for sample'),('developer','hidden'),
                         ('user','测试'*305),('assistant','done')]:
            events.append({'type':'response_item','payload':{'type':'message','role':role,
                         'content':[{'type':'output_text' if role=='assistant' else 'input_text','text':msg}]}})
        p.write_bytes(dump(events))
        key=next(iter(sources.inventory('codex', self.tmp)))
        start=0
        version=None
        all_text=''
        while start is not None:
            result=sources.page('codex',key,self.tmp,start,200,version)
            start=result['next']
            version=result['version']
            all_text+=''.join(m['text'] for m in result['messages'])
        self.assertEqual(all_text,'测试'*305+'done')
        p.write_bytes(p.read_bytes()+b'\n')
        with self.assertRaises(ValueError):
            sources.page('codex',key,self.tmp,200,200,version)
        self.assertEqual(sources.scan('codex',self.tmp/'unknown')['found'],0)

    def test_intake_and_review(self):
        r=self.root
        request(r,'setup')
        plan={'demo':{'name':'演示','sources':['missing']}}
        request(r,'plan',payload=plan)
        import subprocess
        from demo import CLI
        prompt=subprocess.check_output([sys.executable,'-B','-X','utf8',str(CLI),'--root',str(r),
                                       'prompt','demo','missing']).decode()
        file=r/'管理/补录/demo/missing.json'
        self.assertIn(str(file),prompt)
        file.parent.mkdir()
        item=dict(type='纠正',form='摘要',user='只留结论',context='投影',state='当时有效',at='第 5 轮')
        packet=dict(coverage='虚构对话',work='试讲',changes='缩短',pending='无',cards=[item])
        file.write_text(json.dumps(packet),'utf8')
        request(r,'receive','demo','missing')
        request(r,'review',payload={},fails=True)
        seal=request(r,'seal')
        paths=seal['unreviewed']
        request(r,'review',payload={'note':'只限投影','approved':paths})
        request(r,'configure',payload={k:{'mode':'manual','tool':'独立交接窗口'} for k in ('keeper','distill')})
        result=dict(title='投影',conclusion='第4页只保留结论',scope='本次试讲',sources=paths)
        request(r,'index',payload=[{**result,'sources':['unknown']}],fails=True)
        request(r,'index',payload=[result])
        hit=request(r,'search','投影结论')[0]
        self.assertEqual(hit['sources'],paths)
        packet=dict(keeper='keeper-demo',date='2026-01-01',scope='演示',current='定稿',changes='无',
                    next='等待试讲',gaps='无',handoff='读第4页')
        request(r,'update','demo','item-1',payload={**packet,'keeper':'keeper-other'},fails=True)
        request(r,'update','demo','item-1',payload=packet)
        self.assertIn('等待试讲',(r/'AgentWorkspace/项目/demo/当前.md').read_text('utf8'))
        self.assertTrue((r/'AgentWorkspace/项目/demo/HANDOFF.md').exists())
        self.assertFalse(request(r,'audit')['gaps'])


if __name__=='__main__':
    unittest.main()
