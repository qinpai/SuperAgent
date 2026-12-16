"""Post-intake operations. Roles are enforced by workflow, not OS permissions."""
from collections import Counter
from itertools import chain
import math
import re
import bootstrap as b
import workers
import keeper
import english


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


def process(root,plan,args,stdin):
    b.require(b.safe(root,'已封存.json').is_file(),'本批尚未封存，请先核对覆盖范围并等待用户确认')
    seal=b.read(b.safe(root,'已封存.json'))
    b.require(seal['plan']==b.sha(b.encode(plan)), '批次已变化')
    if args.action=='english-setup':
        return english.setup(root,plan,keeper.register)
    if args.action=='english-resume':
        return english.resume(root)
    if args.action in ('submit','update','register','status','english-save'):
        return keeper.process(root,plan,args,stdin)
    approved='管理/审核/通过.json'
    index='myprofile/索引/词项向量.json'
    if args.action=='search':
        db=b.safe(root,index)
        items=b.read(db)['items'] if db.is_file() else []
        # Project cards have their own lifecycle. Never change the sealed intake index.
        for f in chain(b.safe(root,'myprofile/项目卡').glob('*/*.md'),
                       b.safe(root,english.CARDS).glob('????-W??.md')):
            rel=f.relative_to(root).as_posix()
            text=b.safe(root,rel).read_text('utf8')
            source=text.rsplit('\n来源　',1)[-1].strip()
            items.append({'path':rel,'sources':[source],'vector':vector(text)})
        q=vector(args.query)
        hits=[]
        for rec in items:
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
