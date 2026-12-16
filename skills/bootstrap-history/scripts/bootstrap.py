"""One-time private workspace for history intake. Python 3.10+, standard library only."""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

MARKER = "superagent-history/v1"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def key(value):
    require(isinstance(value, str) and re.fullmatch('[a-z0-9][a-z0-9_-]{0,63}', value)
            and not re.fullmatch(r'con|prn|aux|nul|com\d|lpt\d', value), '项目或来源编号不合法')
    return value


def line(x):
    require(isinstance(x, str) and x.strip() and len(x) <= 1200 and len(x.splitlines()) == 1
            and not re.search(r'[\r\n\x00-\x08]', x), '字段须为非空单行，最多 1200 字符')
    return re.sub(r'([\\<>*_\[\]`|])', r'\\\1', x.strip())


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text('utf-8-sig'))


def safe(root, rel):
    p = root / rel
    require(not Path(rel).is_absolute() and '..' not in Path(rel).parts
            and p.resolve() == p and p.is_relative_to(root), '拒绝越界或重定向')
    return p


def write(root, rel, data):
    p = safe(root, rel)
    if p.exists():
        require(p.read_bytes() == data, f'已有不同内容，保留原文件并交管理员核对 {rel}')
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    # Publish a complete file without replacing a racing writer's output.
    with tempfile.NamedTemporaryFile(dir=p.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(data)
    try:
        os.link(tmp, p)
    finally:
        tmp.unlink(missing_ok=True)
    require(p.read_bytes() == data, f'读回失败 {rel}')


def project_rules(project):
    from workers import BOUNDARY
    return (f'# keeper-{project}\n\n只维护 {project}。日常主 Agent 只读，初始化的直接写权在封存后终止。\n\n'+BOUNDARY+'\n').encode()


def prepare(root):
    from workers import BOUNDARY
    if root.exists():
        require(safe(root,'部署.json').is_file() and read(root/'部署.json') == {'schema':MARKER},
                '目标已存在，未改动。请指定新的同级目录')
        return {'ready':str(root),'existing':True}
    root.mkdir(parents=True)
    for name in ('AgentWorkspace/项目','myprofile/原始卡','管理/补录','管理/审核'):
        (root/name).mkdir(parents=True)
    write(root,'部署.json',encode({'schema':MARKER}))
    write(root,'AGENTS.md',('# 私人资料库\n\n'+BOUNDARY+'\n\n初始化阶段，总管理员与指定原会话直接整理，封存后主 Agent 只读。工作先查 AgentWorkspace/首页.md。\n').encode())
    return {'ready':str(root),'existing':False}


def init(root, plan):
    require(not (root/'批次.json').exists(), '已创建批次，请查 audit，勿覆盖')
    require(isinstance(plan, dict) and plan, '需提供项目和来源清单')
    home = ['# 历史项目入口', '', '这里记录当时的情况。恢复工作前核实最新成果。', '']
    for project, entry in plan.items():
        key(project)
        require(set(entry) == {'name', 'sources'}, '项目需填写 name 和 sources')
        title = line(entry['name'])
        sources = entry['sources']
        require(isinstance(sources, list) and len(set(sources)) == len(sources), '来源须为不重复的编号数组')
        for s in sources:
            key(s)
        home.append(f'- [{title}](项目/{project}/看板.md) · {project}')
    prepare(root)
    for project, entry in plan.items():
        write(root,f'AgentWorkspace/项目/{project}/AGENTS.md',project_rules(project))
        lines = ['# ' + line(entry['name']), '',f'仓管 keeper-{project} · 日常接续先看当前.md，再查历史记录。','', '仅为历史批次。按记录内的实际日期核对变化，缺件见 audit。', '']
        if not entry['sources']:
            lines[-2]='新项目，无历史会话。'
        lines += [f'- [{s}](记录/{s}.md)' for s in entry['sources']]
        write(root, f'AgentWorkspace/项目/{project}/看板.md', ('\n'.join(lines)+'\n').encode())
    write(root, 'AgentWorkspace/首页.md', ('\n'.join(home)+'\n').encode())
    write(root, '批次.json', encode({'schema': MARKER, 'projects': plan}))
    return {'initialized': str(root), 'projects': len(plan)}


def build(project, source, packet):
    require(set(packet) == {'coverage','work','changes','pending','cards'}, '材料字段与约定不符')
    label = f'{project}/{source}'
    note = [f'# {label}', '']
    for k, title in [('coverage','来源和覆盖范围'), ('work','当时的目标与结果'),
                     ('changes','要求和判断如何变化'), ('pending','缺口与接手位置')]:
        note += [f'## {title}', '', line(packet[k]), '']
    cards = packet['cards']
    require(isinstance(cards, list), 'cards 应为数组，无本人判断时传空数组')
    output = {}
    for item in cards:
        require(set(item) == {'at','type','form','user','context','state'}, '卡片字段不符')
        require(item['type'] in ('要求','纠正','否决','判断','实践反馈'), '卡片类型不符')
        require(item['form'] in ('原话','摘要'), '请区分原话与摘要')
        require(item['state'] in ('当时有效','已被替代','已撤回','待核对'), '缺少当时的适用状态')
        cid = sha(encode([project,source,item['at'],item['user']]))[:20]
        path = f'myprofile/原始卡/{project}/{source}/{cid}.md'
        require(path not in output, '材料内重复卡片')
        body = [f'# {item["type"]} · {cid}', '', f'- 来源　{label}', '- 定位　' + line(item['at']),
                '- 范围与前因后果　' + line(item['context']), '- 状态　' + item['state'],
                '- 审核　待管理员核对，未蒸馏', '', '## 本人' + item['form'], '', line(item['user']), '']
        output[path] = '\n'.join(body).encode()
        note.append(f'- [原始卡 {cid}](../../../../{path}) · {item["type"]} · {item["state"]}')
    output[f'AgentWorkspace/项目/{project}/记录/{source}.md'] = '\n'.join(note).encode()
    return output


def ingest(root, plan, project, source, packet):
    require(key(project) in plan and key(source) in plan[project]['sources'], '未列入本批授权范围')
    require(not (root/'已封存.json').exists(), '本批已封存，停止初始化写入')
    output = build(project, source, packet)
    hashes = {p:sha(data) for p,data in output.items()}
    ticket = f'管理/收件/{project}/{source}.json'
    # Reserve a unique content manifest before writing. Identical retries repair incomplete sets.
    write(root, ticket, encode(hashes))
    for path,data in output.items():
        write(root, path, data)
    write(root, f'管理/回执/{project}/{source}.json', encode(hashes))
    return {'verified': list(output), 'cards': len(output)-1}


def audit(root, plan):
    gaps, cards, included = [], [], set()
    for entry in ['AgentWorkspace/首页.md', *(f'AgentWorkspace/项目/{key(k)}/看板.md' for k in plan)]:
        if not safe(root,entry).is_file():
            gaps.append(entry)
    count = 0
    for project, entry in plan.items():
        for source in entry['sources']:
            tag = f'{key(project)}/{key(source)}'
            ticket = safe(root, f'管理/收件/{tag}.json')
            receipt = safe(root, f'管理/回执/{tag}.json')
            if not ticket.is_file() or not receipt.is_file() or ticket.read_bytes() != receipt.read_bytes():
                gaps.append(tag)
                continue
            files = read(receipt)
            note = f'AgentWorkspace/项目/{project}/记录/{source}.md'
            require(note in files, '回执缺项目记录')
            for path, digest in files.items():
                require(path == note or re.fullmatch(r'myprofile/原始卡/'+tag+r'/[0-9a-f]{20}\.md', path),
                        '回执路径与项目不符')
                p = safe(root, path)
                if not p.is_file() or sha(p.read_bytes()) != digest:
                    gaps.append(path)
                elif path != note:
                    cards.append(path)
                included.add(path)
            count += 1
    for pattern in ['myprofile/原始卡/**/*.md','AgentWorkspace/项目/*/记录/*.md']:
        gaps.extend(p.relative_to(root).as_posix() for p in root.glob(pattern)
                    if p.relative_to(root).as_posix() not in included)
    return {'receipts':count, 'gaps':gaps, 'unreviewed':sorted(cards),
            'sealed':(root/'已封存.json').is_file()}
