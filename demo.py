"""Offline smoke test. No chat or model access. Uses an isolated, disposable workspace."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

CLI = Path(__file__).resolve().parent/'superagent.py'


def request(root, action, *ids, payload=None, fails=False):
    result = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(CLI), '--root', str(root), action, *ids],
                            input=json.dumps(payload, ensure_ascii=False), encoding='utf8', capture_output=True)
    if (result.returncode != 0) != fails:
        raise RuntimeError(result.stderr or '未拦截预期失败的操作')
    return None if fails else json.loads(result.stdout)


def demo():
    with TemporaryDirectory() as temp:
        root = Path(temp).resolve()/'private-demo'
        plan = {'talk': {'name':'读书会试讲','sources':['local-01','chat-02']}}
        request(root,'setup')
        request(root, 'plan', payload=plan)
        request(root, 'plan', payload=plan, fails=True)
        packet = dict(coverage='会话 A 第 2 至 10 轮，虚构示例', work='准备第 4 页',
                      changes='试讲发现字太挤，决定改用口头说明。', pending='成稿未核实',
                      cards=[dict(at='第 10 轮用户发言', type='纠正', form='原话',
                                  user='这页只放结论，理由我口头讲。', context='只限第 4 页', state='当时有效')])
        request(root, 'add','talk','../escape', payload=packet, fails=True)
        request(root, 'add','other','local-01', payload=packet, fails=True)
        first = request(root,'add','talk','local-01',payload=packet)
        assert len(first['verified']) == 2 and first['cards'] == 1
        assert first == request(root,'add','talk','local-01',payload=packet)
        request(root,'add','talk','local-01',payload={**packet,'changes':'变更内容'},fails=True)
        assert request(root,'audit')['gaps'] == ['talk/chat-02']
        request(root,'seal',fails=True)
        second = dict(coverage='会话 B 当前可见部分',work='助手提供排版建议',
                      changes='本人未确认该建议',pending='不视为决策',cards=[])
        assert request(root,'add','talk','chat-02',payload=second)['cards'] == 0
        report = request(root,'audit')
        assert not report['gaps'] and len(report['unreviewed']) == 1
        card = root/report['unreviewed'][0]
        note = root/'AgentWorkspace/项目/talk/记录/local-01.md'
        relative = note.read_text('utf8').split('](')[-1].split(')')[0]
        assert (note.parent/relative).resolve() == card.resolve()
        assert packet['cards'][0]['user'] in card.read_text('utf8')
        original = card.read_bytes()
        card.write_bytes(b'altered test file')
        assert request(root,'audit')['gaps']
        card.write_bytes(original)
        assert request(root,'seal')['sealed']
        request(root,'add','talk','local-01',payload=packet,fails=True)
        print('通过。2 段历史，2 份短期记录，1 张待审原始卡。重复导入不增卡，封存后拒绝写入。')


if __name__ == '__main__':
    demo()
