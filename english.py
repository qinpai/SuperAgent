"""Opt-in English companion. Daily entries are deterministic, weekly reviews are delegated."""
from datetime import date, timedelta
from pathlib import Path
import re

import bootstrap as b

HERE = Path(__file__).resolve().parent
BASE = 'AgentWorkspace/项目/english'
BOOK = '英语素材'
READY = f'{BASE}/英语陪练.json'
CARDS = 'myprofile/学习卡/英语'
NAMES = ('00 索引', '01 话题种子库', '02 句型支架库', '03 词块库', '04 学术表达库',
         '05 复述素材库', '06 教学规则', '07 学员反馈与规则修订', '08 生词本',
         '09 常见错误记录', '10 英语口语学习状态', '学习偏好')
PAGES = [f'{BOOK}/{name}.md' for name in NAMES]
LOCAL = ('preferences', 'daily', 'teaching-update')
WEEKLY = ('weekly-prepare', 'weekly-finish')
LABELS = dict(zip(LOCAL + WEEKLY, ('学习偏好', '英语日常', '确认教学规则', '周复习提纲', '周复习结果')))
PREFS = {'time':'平均可用时间', 'listening':'听多长舒服', 'speaking':'表达习惯',
         'feeling':'自我感受', 'goal':'希望能做的事', 'help':'卡住时的帮助',
         'correction':'纠错偏好', 'language':'语言与语音偏好', 'topic':'熟悉的话题'}
NOTES = {'feedback':7, 'vocabulary':8, 'errors':9}
START = re.compile(r'^## (\d{4}-\d{2}-\d{2}) · ([a-z0-9_-]+)$', re.M)


def active(root):
    return b.safe(root, READY).is_file()


def check(root):
    b.require(active(root), '英语未启用，请核对 english 项目后运行 english-setup')
    b.require(b.read(b.safe(root, READY)) == {'keeper':'keeper-english','schema':1}, '英语登记不匹配')
    b.require(b.safe(root, BASE+'/AGENTS.md').read_text('utf8').splitlines()[0] == '# keeper-english',
              '请核对英语仓管身份')
    b.require(b.safe(root, BASE+'/看板.md').is_file(), '缺少英语看板')


def setup(root, plan, register):
    folder = b.safe(root, BOOK)
    if active(root):
        check(root)
        b.require(all(b.safe(root, p).is_file() for p in PAGES), '英语资料不全，保留现状，请核对备份')
        return resume(root)
    b.require(not folder.exists() or not any(folder.iterdir()), '已有同名资料目录，请先核对归属')
    if 'english' in plan or b.safe(root, BASE+'/登记.json').exists():
        b.require(b.safe(root, BASE+'/AGENTS.md').read_text('utf8').startswith('# keeper-english\n')
                  and b.safe(root, BASE+'/看板.md').is_file(), '请核对已有英语项目')
    else:
        folder.mkdir(exist_ok=True)
        register(root, plan, 'english', {'name':'英语口语练习', 'directory':str(folder)})
    index = ('先看学习偏好和 06、07，按实际练习日比对 10 与每日课稿末尾断点。'
             '已确认的更新优先。主助手只读，通过安装目录的英语投递入口保存。\n\n')
    index += '\n'.join(f'- [{s}](<{s}.md>)' for s in NAMES[1:]) + '\n- [每日课稿](每日课稿/)\n'
    rules = (HERE/'语音与聊天.md').read_text('utf8').replace('[第一次练英语](第一次练英语.md)', '安装目录的《第一次练英语》')
    hints = [index, '记录本人愿意聊的经历。', '按需给一个句子开头。', '用短语和半句积累表达。',
             '有需要时再补充专业场景。', '只用本人选定的复述材料。', rules,
             '保留当时的要求及范围，按最新反馈调整。', '词块、原话、自然说法和简短说明。',
             '按错误模式追踪原话、改法、累计次数和状态。', '按实际练习日追加，下次从断点继续。',
             '只保留本人同意记住的偏好，同一项以最新确认的为准。']
    for name, rel, hint in zip(NAMES, PAGES, hints):
        b.write(root, rel, f'# {name}\n\n{hint}\n'.encode())
    b.write(root, BOOK+'/AGENTS.md', (
        '# 语音与聊天\n\n先读英语分支安装目录的 skills/english-practice/SKILL.md 和语音与聊天.md。'
        '初次用一句简短问话，等待回应。学员讲完才纠正，每次只改一处，等重说，不同时追问。\n\n'
        '主助手对学习资料只读。按安装目录 skills/session-handoff/references/english.md 的专用入口投递。'
        '日常用 english-save 本机记录，不制卡。主动周复习使用本人指定的仓管，实测后才考虑当周卡。\n'
    ).encode())
    b.safe(root, BOOK+'/每日课稿').mkdir(exist_ok=True)
    b.write(root, READY, b.encode({'keeper':'keeper-english','schema':1}))
    return resume(root)


def sections(text):
    starts = list(START.finditer(text))
    for i, match in enumerate(starts):
        end = starts[i+1].start() if i+1 < len(starts) else len(text)
        yield match[1], match[2], text[match.end():end].strip()


def read(root, rel):
    return b.safe(root, rel).read_text('utf8')


def briefing(root, day, week, gaps):
    # Only return this to the learner's local session, never add it to a worker prompt.
    def entries(rel, start=None, end=None):
        if not b.safe(root,rel).is_file():
            return []
        return sorted((row for row in sections(read(root,rel))
                       if (not start or row[0] >= start) and (not end or row[0] <= end)),
                      key=lambda row:row[0])

    def latest(rel, start=None, end=None):
        rows=entries(rel,start,end)
        if not rows:
            return None
        when,job,body=rows[-1]
        return dict(date=when,job=job,source=rel,text=body)

    prefs={}
    for when, job, body in entries(PAGES[-1]):
        for line in body.splitlines():
            key, sep, value=line.removeprefix('- ').partition('　')
            if sep and key in PREFS.values():
                prefs[key]=dict(text=value,date=when,job=job)
    data=dict(profile=prefs,profile_source=PAGES[-1],feedback=latest(PAGES[7]),
              rule=latest(PAGES[6]),state=latest(PAGES[10]),
              lesson=latest(f'{BOOK}/每日课稿/{day}.md',day,day) if day else None)
    if day and not data['state']:
        gaps.append('缺练习状态，先核实课稿')
    if day and data['state'] and data['lesson'] and data['state']['job']!=data['lesson']['job']:
        gaps.append('状态和课稿不是同一次练习，先核对日期和任务')
    left=right=None
    if week:
        monday=week_start(week)
        left,right=monday.isoformat(),(monday+timedelta(days=6)).isoformat()
        outline=latest(review_path(week,'复习提纲'))
        if outline:
            job=b.key(outline['job'])
            ticket=b.safe(root,f'管理/仓管回执/english/{job}.json')
            rec=b.read(ticket) if ticket.is_file() else {}
            b.require(rec.get('status')=='done' and rec.get('action')=='weekly-prepare'
                      and rec.get('week')==week and rec.get('weekly')==outline['text']
                      and rec.get('date')==outline['date'] and rec.get('job')==job
                      and rec.get('project')=='english' and outline['source'] in rec.get('learning_files',[]),
                      '周提纲与准备回执不一致，请核对原任务')
        data['review']=dict(week=week,outline=outline,
                            practice=latest(PAGES[10],left,right),
                            prior_result=latest(review_path(week,'复习结果')))
    data['errors']=latest(PAGES[9],left,right)
    data['vocabulary']=latest(PAGES[8],left,right)
    return data


def resume(root,week=None):
    check(root)
    gaps, options = [], []
    for p in PAGES:
        if not b.safe(root, p).is_file():
            gaps.append('缺少 '+p)
    state = b.safe(root, PAGES[10])
    if state.exists():
        for day, _, body in sections(state.read_text('utf8')):
            if '\n下次第一问　' in body:
                options.append((day, body.rsplit('\n下次第一问　',1)[1], PAGES[10]))
    for f in sorted(b.safe(root, BOOK+'/每日课稿').glob('????-??-??.md'), reverse=True):
        rel = f.relative_to(root).as_posix()
        entries = [(day, body.rsplit('### 断点\n\n',1)[1], rel)
                   for day, _, body in sections(read(root,rel))
                   if day == f.stem and '### 断点\n\n' in body]
        if entries:
            options.append(entries[-1])
            break
    # A stable sort keeps the last lesson ahead of state on a tie.
    day, entry, source = sorted(options, key=lambda x:x[0])[-1] if options else (None, None, None)
    if source == PAGES[10]:
        gaps.append('状态日期更新或同日课稿缺断点，按状态接续')
    prefs = b.safe(root,PAGES[-1])
    known = prefs.exists() and START.search(prefs.read_text('utf8'))
    packet=briefing(root,day,week,gaps)
    return dict(project='english',briefing=packet, first_use=not (options or known), first_practice=not options,
                date=day, next=entry,
                source=source, gaps=gaps, directory=str(root/BOOK), files=PAGES, started=False)


def week_start(week):
    b.require(isinstance(week,str) and re.fullmatch(r'\d{4}-W\d{2}',week), '周次使用 ISO 周年 YYYY-Www')
    return date.fromisocalendar(int(week[:4]),int(week[-2:]),1)


def normalize(task):
    action = task['action']
    base = {'action','date','scope'}
    b.require(base <= task.keys(), '缺少日期或覆盖范围')
    b.line(task['scope'])
    day = date.fromisoformat(b.line(task['date']))
    b.require(day.isoformat() == task['date'] and day <= date.today(), '需要实际发生日期 YYYY-MM-DD')
    if action in ('preferences','teaching-update'):
        b.require(task.get('confirmed') is True, '需本人明确同意保存偏好或合并规则')
        keys = task.keys() - base - {'confirmed'}
        if action == 'preferences':
            b.require(keys and keys <= PREFS.keys(), '只提供本人确认过的偏好')
        else:
            b.require(keys == {'rule','basis'}, '请写确认后的规则与反馈依据')
        for key in keys:
            b.line(task[key])
    elif action == 'daily':
        practiced = task.get('practiced')
        b.require(type(practiced) is bool, '必须注明有无实际练习')
        fields = task.keys() - base - {'practiced'}
        if practiced:
            b.require({'summary','next'} <= fields, '练习需有摘要和下次入口')
            for key in fields - NOTES.keys():
                b.require(key in ('summary','next','quote','changes','difficulty','correction'), '课稿字段不符')
                b.line(task[key])
        else:
            b.require(fields and fields <= NOTES.keys(), '没有练习时只允许记词、错误或反馈')
        for key in fields & NOTES.keys():
            items = task[key]
            b.require(isinstance(items,list) and items, '笔记应为非空数组')
            for line in items:
                b.line(line)
    else:
        b.require(week_start(task.get('week')) <= day, '不能复习尚未开始的周次')
        base.add('week')
        if action == 'weekly-finish':
            base.update(('completed','publish','tests'))
            b.require(task.get('completed') is True and type(task.get('publish')) is bool, '需完成实测并明确是否制卡')
            tests = task.get('tests')
            b.require(isinstance(tests,list) and tests, '缺少真实复测记录')
            for item in tests:
                b.require(isinstance(item,dict) and set(item) == {'scene','answer','help','result'}, '实测资料缺项')
                for val in item.values():
                    b.line(val)
                b.require(item['help'] in ('独立','提示后','仍卡住') and item['answer'].strip() not in
                          ('无','未测','未回答','待测','未作答'), '请核对真实回答与提示程度')
        b.require(task.keys() == base, '周复习字段不符')
    return task


def local_files(root, job, task):
    state = resume(root)
    day, action = task['date'], task['action']
    files = {}

    def append(rel, body, new_title=None):
        dest = b.safe(root,rel)
        old = dest.read_text('utf8') if dest.exists() or not new_title else '# '+new_title
        files[rel] = old.rstrip()+f'\n\n## {day} · {job}\n\n{body}\n'

    practiced = task.get('practiced',False)
    if action == 'preferences':
        append(PAGES[-1], '\n'.join('- '+label+'　'+b.line(task[k]) for k,label in PREFS.items() if k in task))
    elif action == 'teaching-update':
        b.require(START.search(read(root,PAGES[7])), '请先核实 07 中的学员反馈')
        append(PAGES[6], '已确认　'+b.line(task['rule'])+'\n\n依据　'+b.line(task['basis']))
        append(PAGES[0], '本次确认的规则见 06 教学规则。')
    else:
        for key, num in NOTES.items():
            if key in task:
                append(PAGES[num], '\n'.join('- '+b.line(v) for v in task[key]))
        if practiced:
            detail = '\n\n'.join(label+'　'+b.line(task[k]) for k,label in
                        [('summary','本次表达'),('quote','学员原话'),('correction','本次纠正'),
                         ('changes','进展'),('difficulty','仍需练习')] if k in task)
            entry = b.line(task['next'])
            append(f'{BOOK}/每日课稿/{day}.md',detail+'\n\n### 断点\n\n'+entry,day+' 英语练习')
            append(PAGES[10],detail+'\n\n下次第一问　'+entry)
    recent = practiced and day >= (state['date'] or '')
    now = task['summary'] if recent else '本次仅更新'+LABELS[action]+'，原有练习断点保留'
    result = dict(current=now, changes=task.get('summary',task['scope']),
                  next=task['next'] if recent else state['next'] or '从一件熟悉的小事开始',
                  gaps='，'.join(g for g in state['gaps'] if not recent or not g.startswith('状态日期')) or '无')
    return result, files


def review_path(week, kind):
    return f'{BASE}/周复盘/{week}/{kind}.md'


def material(root, task):
    """Only the selected week's entries and relevant review notes enter the worker prompt."""
    week = task['week']
    first = week_start(week)
    last = min(first + timedelta(days=6), date.fromisoformat(task['date']))
    data = {}
    for rel in PAGES[8:11]:
        lines = [f'{d} · {job}\n{body}' for d, job, body in sections(read(root,rel))
                 if first.isoformat() <= d <= last.isoformat()]
        if lines:
            data[rel] = lines
    for i in range((last-first).days+1):
        rel = f'{BOOK}/每日课稿/{first+timedelta(days=i)}.md'
        if b.safe(root,rel).is_file():
            data[rel] = read(root,rel)
    b.require(data, '该周尚无可核对的学习材料')
    prior = (first-timedelta(days=7)).isocalendar()
    previous = f'{prior.year:04d}-W{prior.week:02d}'
    for rel in (review_path(previous,'复习结果'),review_path(week,'复习提纲'),review_path(week,'复习结果')):
        if b.safe(root,rel).is_file():
            data[rel] = read(root,rel)
    if task['action'] == 'weekly-finish':
        b.require(review_path(week,'复习提纲') in data, '请先完成指定周的复习准备')
    return data


def weekly_files(root, job, task, result):
    kind = '复习提纲' if task['action'] == 'weekly-prepare' else '复习结果'
    rel = review_path(task['week'], kind)
    old = read(root,rel) if b.safe(root,rel).exists() else f"# {task['week']} {kind}"
    note = f"## {task['date']} · {job}\n\n"+b.line(result['weekly'])
    for item in task.get('tests',[]):
        note += '\n\n- '+' · '.join(b.line(item[k]) for k in ('scene','answer','help','result'))
    return {rel:old.rstrip()+'\n\n'+note+'\n'}, note
