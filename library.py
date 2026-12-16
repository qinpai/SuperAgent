"""Post-intake operations. Roles are enforced by workflow, not OS permissions."""
from collections import Counter
import json
import math
import os
import re
import tempfile
from datetime import datetime, timezone
import bootstrap as b
import workers


def vector(text):
    # Sparse character bigrams and words. Keep the vocabulary in the private index only.
    tokens = Counter()
    for part in re.findall(r'[\u3400-\u9fff]+|[a-z0-9]+', text.lower()):
        if part.isascii() or len(part)==1:
            tokens[part]+=1
        else:
            tokens.update(part[i:i+2] for i in range(len(part)-1))
    norm = math.sqrt(sum(x*x for x in tokens.values())) or 1
    return {k:v/norm for k,v in tokens.items()}


def current(root, rel, text):
    dest = b.safe(root,rel)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        temp=type(dest)(f.name)
        f.write(text.encode('utf8'))
    try:
        os.replace(temp,dest)
    finally:
        temp.unlink(missing_ok=True)


def update(root, plan, args, packet):
    project, job=b.key(args.project),b.key(args.source)
    b.require(project in plan and packet.get('keeper')=='keeper-'+project,'请由对应项目的仓管办理')
    base=f'AgentWorkspace/项目/{project}'
    rel=f'{base}/日常/{job}.md'
    fields=[('date','工作日期'),('scope','覆盖范围'),('current','现状和决定'),('changes','变化与依据'),
            ('next','下一步'),('gaps','未核实')]
    text=f"# {project} · {job}\n\n"+''.join(f'## {t}\n\n{b.line(packet[k])}\n\n' for k,t in fields)
    if packet.get('handoff'):
        text+='## 正式交接\n\n'+b.line(packet['handoff'])+'\n'
    previous=b.safe(root,rel).exists()
    b.write(root,rel,text.encode('utf8'))
    if not previous:
        stamp=datetime.now(timezone.utc).isoformat()
        current(root,base+'/当前.md',f'整理时间 {stamp}\n\n'+text)
        if packet.get('handoff'):
            current(root,base+'/HANDOFF.md',f'整理时间 {stamp}\n\n'+text)
    return {'record':rel,'already_existed':previous}


def submit(root,plan,args,packet):
    project,job=b.key(args.project),b.key(args.source)
    b.require(project in plan,'请核对项目编号')
    spec=workers.selected(root,'keeper')
    role='keeper-'+project
    base=f'AgentWorkspace/项目/{project}'
    rel=f'{base}/日常/{job}.md'
    if b.safe(root,rel).exists():
        return {'record':rel,'already_existed':True,'started':False}
    b.require(isinstance(packet,dict) and set(packet)=={'date','scope','facts','handoff'}
              and isinstance(packet['handoff'],bool),'请提供 date、scope、facts 和布尔值 handoff')
    for field in ('date','scope','facts'):
        b.line(packet[field])
    board=b.safe(root,base+'/当前.md')
    if not board.exists():
        board=b.safe(root,base+'/看板.md')
    fields=['current','changes','next','gaps']
    if packet['handoff']:
        fields.append('handoff')
    instruction=('对比前次进展和本次事实，写清仍有效的决定、修改原因、下一步和缺项。'
                 '保留未失效的约束，不虚构结果。只有要求交接才写交接正文。返回对象，字段为 '+'、'.join(fields)+'。')
    result=workers.deliver(spec,role,instruction,{'task':packet,'previous':board.read_text('utf8')},args.run)
    if not args.run:
        return result
    b.require(isinstance(result,dict) and set(result)==set(fields),'仓管返回字段不符，未写入')
    for field in fields:
        b.line(result[field])
    saved=update(root,plan,args,dict(result,keeper=role,date=packet['date'],scope=packet['scope']))
    return {**saved,'role':role,'tool':spec['tool'],'started':True}


def process(root,plan,args,stdin):
    b.require(b.safe(root,'已封存.json').is_file(),'本批尚未封存，请先核对覆盖范围并等待用户确认')
    seal=b.read(b.safe(root,'已封存.json'))
    b.require(seal['plan']==b.sha(b.encode(plan)), '批次已变化')
    if args.action=='update':
        workers.selected(root,'keeper',manual=True)
        return update(root,plan,args,stdin())
    if args.action=='submit':
        return submit(root,plan,args,stdin())
    approved='管理/审核/通过.json'
    index='myprofile/索引/词项向量.json'
    if args.action=='search':
        db=b.read(b.safe(root,index))
        q=vector(args.query)
        hits=[]
        for rec in db['items']:
            score=sum(v*rec['vector'].get(k,0) for k,v in q.items())
            if score>0:
                hits.append({'score':round(score,5),'path':rec['path'],'sources':rec['sources']})
        return sorted(hits,key=lambda h:-h['score'])[:8]
    audit=b.audit(root,plan)
    b.require(not audit['gaps'] and audit['unreviewed']==seal['cards'],'封存来源不一致')
    if args.action=='review':
        data=stdin()
        b.require(set(data)=={'approved','note'} and isinstance(data['approved'],list),'审核清单格式不符')
        b.line(data['note'])
        for path in data['approved']:
            b.require(path in seal['cards'],'审核项不在本批')
            text=b.safe(root,path).read_text('utf8')
            b.require('\n- 状态　当时有效\n' in text,'已撤销、已被替代或待核对的卡不能直接入选')
        b.write(root,approved,b.encode(data))
        return {'approved':len(set(data['approved']))}
    b.require(b.safe(root,approved).is_file(),'还没有审核清单，请由管理员先复核并提交 review')
    allowed=set(b.read(b.safe(root,approved))['approved'])
    b.require(allowed and allowed<=set(seal['cards']), '审核清单为空或包含本批之外的卡片')
    if args.action=='distill':
        spec=workers.selected(root,'distill')
        b.require(not b.safe(root,index).exists(),'本批已有索引，请直接检索。未启动工具。')
        evidence={path:b.safe(root,path).read_text('utf8') for path in sorted(allowed)}
        data=workers.deliver(spec,'distill',
            '只归纳获准证据，保留适用范围、纠正和例外。返回数组，每项含 title、conclusion、scope 和 sources。'
            'sources 是原始卡相对路径数组，所有获准路径均须覆盖。无法得出可靠结论时返回空数组。',
            evidence,args.run)
        if not args.run:
            return data
    else:
        workers.selected(root,'distill',manual=True)
        data=stdin()
    b.require(allowed and isinstance(data,list) and data,'没有获准的卡或蒸馏结果')
    items=[]
    used=set()
    for item in data:
        refs=item['sources']
        b.require(isinstance(refs,list) and refs and set(refs)<=allowed,'有来源未获准')
        used.update(refs)
        ident=b.sha(b.encode(item))[:20]
        rel=f'myprofile/蒸馏/{ident}.md'
        body='# '+b.line(item['title'])+'\n\n'+b.line(item['conclusion'])+'\n\n适用范围　'+b.line(item['scope'])
        b.require(vector(body),'正文为空')
        doc=body+'\n\n## 依据\n\n'+'\n'.join(f'- [{p.split("/")[-1]}](../../{p})' for p in refs)+'\n'
        items.append({'sources':refs,'vector':vector(body),'path':rel,'doc':doc})
    b.require(used==allowed,'蒸馏结果未覆盖全部获准卡片')
    b.require(len({it['path'] for it in items})==len(items),'蒸馏结果重复')
    db={'algorithm':'Chinese character bigrams + alphanumeric words / L2 cosine','items':items}
    for it in items:
        b.write(root,it['path'],it.pop('doc').encode('utf8'))
    b.write(root,index,b.encode(db))
    result={'indexed':len(items),'path':index}
    if args.action=='distill':
        result.update(role='distill',tool=spec['tool'],started=True)
    return result
