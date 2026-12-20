"""Offline examples with fictional, pre-written cards and a disposable workspace."""
from pathlib import Path
from tempfile import TemporaryDirectory

from demo import request


def build(root):
    request(root, 'setup')
    request(root, 'configure', payload={k:dict(mode='manual', tool='独立窗口') for k in ('keeper','distill')})
    request(root, 'plan', payload={'club':dict(name='虚构读书会', sources=['notice'])})
    note = ('读书会原定在东厅，4 月 5 日起改到西厅，4 月 8 日收到通知。'
            '读书会试映蓝鲸纪录片。投影设备到前台借。')
    item = dict(type='纠正',form='摘要',user=note,context='虚构场馆安排',state='当时有效',at='通知')
    request(root, 'add','club','notice',payload=dict(coverage='示例',work='确认安排',
            changes='变更场地',pending='无',cards=[item]))
    refs = request(root,'seal')['unreviewed']
    request(root,'review',payload=dict(approved=refs,note='仅作演示'))
    def card(text, **meta):
        return dict(title=text[:4],conclusion=text,scope='本轮活动',sources=refs,memory=meta)
    rows = [
        card('读书会地点在东厅',valid_at='2025-04-01',created_at='2025-04-01',
             invalid_at='2025-04-05',expired_at='2025-04-08'),
        card('读书会地点改为西厅',valid_at='2025-04-05',created_at='2025-04-08'),
        card('试映蓝鲸纪录片',entities=['放映组']),
        card('投影设备到前台借',entities=['放映组']),
    ]
    request(root,'index',payload=rows)
    return rows


if __name__ == '__main__':
    with TemporaryDirectory() as temp:
        root = Path(temp).resolve()/'v2'
        build(root)
        for flag, label in [('--valid','实际地点'),('--known','系统当时记录的地点')]:
            answer = request(root,'recall','--query','地点',flag,'2025-04-06')
            print('4 月 6 日的'+label, [c['text'] for c in answer['results']])
        for mode in ('dense','graph','isolated'):
            answer = request(root,'recall','--query','蓝鲸','--mode',mode)
            print(mode, [c['text'] for c in answer['results']])
