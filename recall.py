"""Local V2 ranking over existing, reviewed cards. No model or chat-log access."""
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
import math
import re
import unicodedata

import bootstrap as b
import english
from itertools import chain

TIMES = ('valid_at', 'invalid_at', 'created_at', 'expired_at')
MODES = ('standard', 'facts', 'dense', 'graph', 'isolated')
VERSION = 'cards-v2.0.0'


def day(value):
    if value is None:
        return None
    b.require(isinstance(value, str) and re.fullmatch(r'\d{4}-\d\d-\d\d', value),
              '日期请使用 YYYY-MM-DD，未知请用 null')
    return date.fromisoformat(value)


def metadata(obj):
    """Only accept supplied labels and explicit dates. Never infer dates from file writes."""
    b.require(isinstance(obj, dict) and set(obj) <= {*TIMES, 'entities', 'kind', 'retracted'},
              '请检查 memory 字段')
    out = {k: obj.get(k) for k in TIMES}
    for start, end in (TIMES[:2], TIMES[2:]):
        left, right = day(out[start]), day(out[end])
        b.require(not (left and right) or left < right, '结束日须晚于开始日')
    labels = obj.get('entities', [])
    b.require(isinstance(labels, list) and all(isinstance(x, str) and x.strip()
              and len(x) <= 80 and len(x.splitlines()) == 1 for x in labels), 'entities 应为名称数组')
    out['entities'] = sorted({' '.join(unicodedata.normalize('NFKC', x).casefold().split())
                              for x in labels})
    out['kind'] = obj.get('kind', '知识')
    b.require(out['kind'] in ('纠正', '决定', '实践', '知识', '历史', '待核'), '未知记忆类型')
    out['retracted'] = obj.get('retracted', False)
    b.require(type(out['retracted']) is bool, 'retracted 须为布尔值')
    return out


def visible(meta, valid=None, known=None, today=None):
    """Two independent, half-open intervals. Missing starts cannot prove past presence."""
    now = today or datetime.now(timezone.utc).date()
    def within(start, end, when):
        left, right = day(meta[start]), day(meta[end])
        if when is not None and left is None:
            return False
        point = when or now
        return (left is None or left <= point) and (right is None or point < right)

    if meta['retracted']:
        # A historical belief is inspectable only with evidence of its withdrawal.
        if valid or not known or not meta['expired_at']:
            return False
    if known or not valid:
        if not within('created_at', 'expired_at', known):
            return False
    if valid or not known:
        return within('valid_at', 'invalid_at', valid)
    return True


def load(root):
    """Only the sealed, approved index and current project pages participate."""
    index = b.safe(root, 'myprofile/索引/词项向量.json')
    cards = []
    if index.is_file():
        approved = set(b.read(b.safe(root, '管理/审核/通过.json'))['approved'])
        sealed = set(b.read(b.safe(root, '已封存.json'))['cards'])
        for row in b.read(index)['items']:
            path = row['path']
            b.require(re.fullmatch(r'myprofile/蒸馏/[a-f0-9]{20}\.md', path)
                      and row['sources'] and set(row['sources']) <= approved & sealed,
                      '索引中出现未经审核的来源')
            cards.append(row)
    weekly = b.safe(root, english.CARDS).glob('????-W??.md')
    for page in sorted(chain(b.safe(root, 'myprofile/项目卡').glob('*/*.md'), weekly)):
        path = page.relative_to(root).as_posix()
        text = b.safe(root, path).read_text('utf8')
        source = text.rsplit('\n来源　', 1)[-1].splitlines()[0].strip()
        b.require(source.startswith('AgentWorkspace/项目/') and b.safe(root, source).is_file(),
                  '项目卡缺少来源记录')
        week = path.startswith(english.CARDS + '/')
        project = 'english' if week else b.key(page.parent.name)
        job = b.key(b.safe(root, source).stem)
        ticket = b.safe(root, f'管理/仓管回执/{project}/{job}.json')
        b.require(ticket.is_file(), '项目卡缺少仓管回执')
        receipt = b.read(ticket)
        if week:
            b.require(receipt.get('week') == page.stem and receipt.get('action') == 'weekly-finish',
                      '复习卡与学习周不符')
        version = f"{path.rsplit('/', 1)[0]}/版本/{job}.md"
        b.require(receipt.get('status') == 'done' and receipt.get('card') == path
                  and receipt.get('record') == source == f'AgentWorkspace/项目/{project}/日常/{job}.md'
                  and receipt.get('version') == version and b.safe(root, version).read_bytes() == page.read_bytes(),
                  '项目卡与仓管回执或版本不一致')
        cards.append(dict(path=path, sources=[source]))

    seen = set()
    for row in cards:
        path = row['path']
        b.require(path not in seen, '同一卡路径重复')
        seen.add(path)
        data = b.safe(root, path).read_bytes()
        digest = b.sha(data)
        b.require(row.get('doc_hash', digest) == digest, '卡片已变动，请先核对索引')
        lines = data.decode('utf-8-sig').splitlines()
        b.require(len(lines) >= 5 and lines[0].startswith('# ') and lines[4].startswith('适用范围　'),
                  '无法识别卡片的标题、结论或适用范围')
        yield dict(id=path, title=lines[0][2:], text=lines[2], scope=lines[4][5:],
                   lines=[3, 5], sources=row['sources'], source_hash=digest,
                   memory=metadata(row.get('memory', {})))


def walk(cards, scores, isolated):
    """Personalized PageRank on a weighted card–entity graph, with restart at cards."""
    n = len(cards)
    labels = [c['memory']['entities'] for c in cards]
    count = Counter(x for group in labels for x in group)
    edges, incoming = [], Counter()
    for i, group in enumerate(labels):
        row = {}
        for name in group:
            freq = count[name]
            key = (i, name) if isolated else name
            row[key] = math.log((n+1)/freq) / math.sqrt(freq)
        if not row:
            row[(i, None)] = 1.
        edges.append(row)
        incoming.update(row)
    total = sum(scores)
    seed = [v/total for v in scores]
    cards_mass, entities = seed, {}
    for _ in range(150):
        next_entities = defaultdict(float)
        next_cards = [.28*x for x in seed]
        for i, row in enumerate(edges):
            scale = .72*cards_mass[i]/sum(row.values())
            for key, weight in row.items():
                next_entities[key] += scale*weight
                next_cards[i] += .72*entities.get(key, 0)*weight/incoming[key]
        diff = sum(abs(x-y) for x, y in zip(next_cards, cards_mass))
        diff += sum(abs(x-entities.get(k, 0)) for k, x in next_entities.items())
        cards_mass, entities = next_cards, next_entities
        if diff < 1e-11:
            break
    return cards_mass


def ranks(values, cards):
    order = sorted(range(len(cards)), key=lambda i: (-values[i], cards[i]['id']))
    return {i: r for r, i in enumerate(order, 1) if values[i] > 0}


def recall(root, args, vector):
    b.require(args.id is None or args.id.strip(), '请提供卡片 ID')
    cards = sorted(load(root), key=lambda x: x['id'])
    version = b.sha(b.encode([VERSION, cards]))[:20]
    b.require(not args.version or args.version == version, '库版本已变化，请重新核对')
    b.require(1 <= args.limit <= 50, 'limit 须在 1–50 之间')
    valid, known = day(args.valid), day(args.known)
    today = datetime.now(timezone.utc).date()
    cards = [c for c in cards if visible(c['memory'], valid, known, today)]
    result = dict(version=version, valid=args.valid, known=args.known, as_of=today.isoformat(),
                  mode='id' if args.id else args.mode, available_cards=len(cards), results=[],
                  note='按可见卡片计数。仅返回候选，未命中不能证明没有相关经历。')
    if args.id:
        result['results'] = [c for c in cards if c['id'] == args.id]
        return result
    q = vector(args.query)
    b.require(q, '请提供有意义的问题')
    def match(text):
        return sum(q.get(k, 0)*v for k, v in vector(text).items())
    facts = [match(c['text']) for c in cards]
    full = [match('\n'.join((c['title'],c['text'],c['scope']))) for c in cards]
    dense = [.7*f+.3*w for f,w in zip(facts,full)]
    if not any(dense):
        return result
    graph = walk(cards, dense, args.mode == 'isolated')
    direct, linked = ranks(dense, cards), ranks(graph, cards)
    if args.mode == 'standard':
        scores = []
        historical = known or valid or re.search(r'过去|当时|历史|旧版', args.query)
        for i, c in enumerate(cards):
            kind = c['memory']['kind']
            penalty = .63 if kind == '历史' and not historical else .8 if kind == '待核' else 1.
            scores.append(penalty*sum(1/(20+route[i]) for route in (direct,linked) if i in route))
    else:
        scores = {'facts':facts, 'dense':dense, 'graph':graph, 'isolated':graph}[args.mode]
    for i in list(ranks(scores,cards))[:args.limit]:
        result['results'].append(dict(cards[i], score=round(scores[i],9),
                                      direct_rank=direct.get(i), graph_rank=linked.get(i)))
    return result
