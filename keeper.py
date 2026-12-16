"""Project-scoped work after intake. Only configured external tools may generate results."""
from datetime import date, datetime, timezone
import os
from pathlib import Path
import tempfile

import bootstrap as b
import workers
import english

SKILLS = Path(__file__).resolve().parent/'skills'
LONG = ('close', 'archive')
FIELDS = ('current','changes','next','gaps')
LABELS = {'summary':'阶段整理','handoff':'正式交接','close':'结项复盘','archive':'指定主题提炼'}
LABELS.update(english.LABELS)
MARK = '<!-- superagent-current -->'
END = '<!-- /superagent-current -->'


def replace(root, rel, text):
    dest = b.safe(root,rel)
    dest.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode('utf8')
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(data)
    try:
        os.replace(temp,dest)
    finally:
        temp.unlink(missing_ok=True)
    b.require(dest.read_bytes()==data,'写入后核对失败，请检查 '+rel)


def register(root, plan, project, data):
    base=f'AgentWorkspace/项目/{project}'
    b.require(isinstance(data,dict) and set(data)=={'name','directory'},'提供项目名称 name 和工作目录 directory')
    title=b.line(data['name'])
    folder=Path(data['directory'])
    b.require(folder.is_absolute() and folder.is_dir(),'工作目录须为已有目录的绝对路径')
    data={'name':data['name'].strip(),'directory':str(folder.resolve())}
    existing=b.safe(root,base+'/登记.json')
    if existing.is_file():
        b.require(b.read(existing)==data,'同编号登记信息不同，请先核对项目')
    else:
        b.require(project not in plan and not b.safe(root,base).exists(),'项目已存在，请沿用原编号')
    home='AgentWorkspace/首页.md'
    index=b.safe(root,home).read_text('utf8')
    link=f'- [{title}](项目/{project}/看板.md) · {project}'
    if link not in index.splitlines():
        b.require(f'- [{title}](' not in index,'存在同名项目，请核对归属')
    b.write(root,base+'/登记.json',b.encode(data))
    b.write(root,base+'/AGENTS.md',b.project_rules(project))
    if not b.safe(root,base+'/看板.md').exists():
        b.write(root,base+'/看板.md',f'# {title}\n\n仓管 keeper-{project}\n\n工作目录 {b.line(data["directory"])}\n'.encode())
    if link not in index.splitlines():
        replace(root,home,index.rstrip()+'\n\n'+link+'\n')
    return {'project':project,'keeper':'keeper-'+project,'board':base+'/看板.md','started':False}


def normalize(data):
    b.require(isinstance(data,dict),'投递须为 JSON 对象')
    task=dict(data)
    if 'handoff' in task:
        b.require('action' not in task and isinstance(task['handoff'],bool),'旧版 handoff 和 action 不能混用')
        task['action']='handoff' if task.pop('handoff') else 'summary'
    action=task.get('action')
    if action in english.LABELS:
        return english.normalize(task)
    b.require(action in LABELS,'请核对收尾或英语动作')
    fields={'action','date','scope','facts'}
    if action in LONG:
        fields.update(('basis','publish'))
        b.require(isinstance(task.get('publish'),bool),'复盘需明确指定布尔值 publish')
    if action=='archive':
        fields.update(('subject','topic'))
        b.key(task.get('subject'))
        b.require(task['publish'],'仅保留进度请使用 summary')
    b.require(set(task)==fields,'投递字段与动作不符，请核对 session-handoff 的投递说明')
    for field in fields-{'publish'}:
        b.line(task[field])
    b.require(date.fromisoformat(task['date']).isoformat()==task['date'],'日期格式使用 YYYY-MM-DD')
    return task


def card_path(project,task):
    if task['action']=='weekly-finish':
        return f"{english.CARDS}/{task['week']}.md"
    key='project' if task['action']=='close' else 'topic-'+task['subject']
    return f'myprofile/项目卡/{project}/{key}.md'


def project_material(root, project, job, task):
    base=f'AgentWorkspace/项目/{project}'
    action=task['action']
    board=b.safe(root,base+'/看板.md')
    current=b.safe(root,base+'/当前.md')
    data={'project':project,'job':job,'task':task,'board':board.read_text('utf8')}
    if current.is_file():
        data['previous']=current.read_text('utf8')
    history=[]
    for folder in ('记录','日常'):
        for f in b.safe(root,f'{base}/{folder}').glob('*.md'):
            history.append(b.safe(root,f.relative_to(root)))
    history.sort(key=lambda f:(f.stat().st_mtime_ns,f.name))
    if action=='summary':
        history=history[-3:]
    data['history']={f.relative_to(root/base).as_posix():f.read_text('utf8') for f in history}
    return data


def context(root, project, job, task):
    action=task['action']
    fields=list(FIELDS)
    skills=['project-maintenance']
    if action in english.WEEKLY:
        skills.append('english-weekly-review')
        fields.append('weekly')
        data=dict(project=project,job=job,task=task,material=english.material(root,task))
    else:
        data=project_material(root,project,job,task)
    if action=='handoff':
        skills.append('project-handoff')
        fields.append('handoff')
    if action in LONG or action=='weekly-finish':
        if action in LONG:
            skills.append('project-retrospective')
        if task['publish']:
            fields.append('card')
            old=b.safe(root,card_path(project,task))
            data['prior_card']=old.read_text('utf8') if old.is_file() else None
    rules=[]
    for skill in skills:
        path=SKILLS/skill/'SKILL.md'
        b.require(path.is_file(),'缺少仓管 Skill，停止投递 '+skill)
        rules.append(path.read_text('utf8').split('\n---\n',1)[-1])
    instructions='\n'.join(rules)+'\n只返回一个 JSON 对象，字段严格为 '+ '、'.join(fields)+'。除 card 对象外，各值均为非空单行字符串。'
    fingerprint=b.sha(b.encode([data,instructions,workers.config_for(root)['keeper']]))
    return instructions,data,fields,skills,fingerprint


def card_files(root,project,job,task,card,record,receipt):
    b.require(isinstance(card,dict),'缺少制卡决定')
    decision=card.get('decision')
    if decision=='hold':
        b.require(set(card)=={'decision','reason'},'暂缓须说明原因')
        b.line(card['reason'])
        receipt.update(status='hold',reason=card['reason'])
        return {}
    path=card_path(project,task)
    expected='update' if b.safe(root,path).exists() else 'new'
    b.require(decision==expected and set(card)=={'decision','title','conclusion','scope','evidence'},
              '制卡决定与现有项目卡或必填字段不符')
    version=f"{path.rsplit('/',1)[0]}/版本/{job}.md"
    text=(f"# {b.line(card['title'])}\n\n{b.line(card['conclusion'])}\n\n"
          f"适用范围　{b.line(card['scope'])}\n\n依据　{b.line(card['evidence'])}\n\n"
          f"确认日期　{task['date']} · 项目 {project} · 任务 {job}\n\n来源　{record}\n")
    if task['action']=='weekly-finish':
        text+=f"\n学习周　{task['week']}\n\n本周学习与复测　{b.line(receipt['weekly'])}\n"
    receipt.update(card=path,version=version,decision=decision)
    return {version:text,path:text}


def commit_files(root,files,receipt):
    """Validate all targets first and restore the prior versions on a failed write."""
    immutable={receipt['record'],receipt.get('snapshot'),receipt.get('version')}
    ticket=f"管理/仓管回执/{receipt['project']}/{receipt['job']}.json"
    files[ticket]=b.encode(receipt).decode('utf8')
    immutable.add(ticket)
    previous={}
    for path in files:
        dest=b.safe(root,path)
        b.require(path not in immutable or not dest.exists(),'同号记录已存在，请核对原任务')
        previous[path]=dest.read_bytes() if dest.exists() else None
    attempted=[]
    try:
        for path,content in files.items():
            attempted.append(path)
            if path in immutable:
                b.write(root,path,content.encode('utf8'))
            else:
                replace(root,path,content)
    except Exception:
        for path in reversed(attempted):
            dest=b.safe(root,path)
            if not dest.is_file() or dest.read_bytes()!=files[path].encode('utf8'):
                continue
            if previous[path] is None:
                dest.unlink()
            else:
                replace(root,path,previous[path].decode('utf8'))
        raise


def save(root,project,job,task,result,fields,skills,spec,started,local_files=None):
    b.require(isinstance(result,dict) and set(result)==set(fields),'仓管结果与指定动作不符，未写入')
    for key in set(fields)-{'card'}:
        b.line(result[key])
    base=f'AgentWorkspace/项目/{project}'
    record=f'{base}/日常/{job}.md'
    stamp=datetime.now(timezone.utc).isoformat(timespec='seconds')
    receipt=dict(project=project,job=job,role='keeper-'+project,action=task['action'],
                 scope=task['scope'],time=stamp,date=task['date'],gaps=result['gaps'],
                 mode=spec['mode'],tool=spec['tool'],skills=skills,
                 status='done',record=record,current=base+'/当前.md',board=base+'/看板.md',
                 task_hash=b.sha(b.encode(task)),started=started,already_existed=False)
    files=local_files or {}
    if local_files:
        receipt.update(learning_files=list(files))
    if task['action'] in english.WEEKLY:
        extra,review=english.weekly_files(root,job,task,result)
        receipt.update(week=task['week'],weekly=result['weekly'],learning_files=list(extra))
        files.update(extra)
    if 'card' in fields:
        files.update(card_files(root,project,job,task,result['card'],record,receipt))
    text=(f"# {project} · {job} · {LABELS[task['action']]}\n\n整理时间 {stamp}\n\n"
          f"工作日期 {task['date']}\n\n## 覆盖范围\n\n{b.line(task['scope'])}\n\n")
    for field,label in zip(FIELDS,('现状和决定','变化与依据','下一步','未核实')):
        text+=f'## {label}\n\n{b.line(result[field])}\n\n'
    if 'card' in receipt:
        text+='长期卡　'+receipt['card']+'\n\n'
    if receipt['status']=='hold':
        text+='暂缓制卡　'+b.line(receipt['reason'])+'\n\n'
    if task['action']=='handoff':
        text+='## 正式交接\n\n'+b.line(result['handoff'])+'\n'
        receipt.update(handoff=base+'/HANDOFF.md',snapshot=base+'/交接/'+job+'.md')
        files[receipt['snapshot']]=text
        files[receipt['handoff']]=text
    note=text
    if task['action'] in english.WEEKLY:
        note+='\n'+review+'\n'
    if 'learning_files' in receipt:
        note+='\n## 学习资料\n\n'+'\n'.join('- '+p for p in receipt['learning_files'])+'\n'
    if 'facts' in task:
        note+='\n## 投递摘要\n\n'+b.line(task['facts'])+'\n'
    if 'basis' in task:
        note+='\n## 本人确认依据\n\n'+b.line(task['basis'])+'\n'
    files[record]=note
    files[receipt['current']]=text
    board=b.safe(root,receipt['board']).read_text('utf8')
    b.require(board.count(MARK)==board.count(END) and board.count(MARK)<=1
              and (MARK not in board or board.index(MARK)<board.index(END)),'看板标记异常')
    section=(f'{MARK}\n最近整理 {stamp} · 覆盖 {b.line(task["scope"])}\n\n'
             f'**当前**　{b.line(result["current"])}\n\n**下一步**　{b.line(result["next"])}\n\n'
             f'**未核实**　{b.line(result["gaps"])}\n\n'
             f'[当前状态](当前.md) · [本轮记录](日常/{job}.md)\n{END}')
    if MARK in board:
        board=board.split(MARK,1)[0]+section+board.split(END,1)[1]
    else:
        title,_,tail=board.partition('\n')
        board=title+'\n\n'+section+'\n\n'+tail.lstrip()
    files[receipt['board']]=board
    commit_files(root,files,receipt)
    return receipt


def process(root,plan,args,stdin):
    project=b.key(args.project)
    if args.action=='register':
        return register(root,plan,project,stdin())
    job=b.key(args.source)
    base=f'AgentWorkspace/项目/{project}'
    role='keeper-'+project
    b.require(project in plan or b.safe(root,base+'/登记.json').is_file(),'未登记的项目')
    rules=b.safe(root,base+'/AGENTS.md').read_text('utf8')
    b.require(rules.splitlines()[0]=='# '+role,'项目和仓管身份不一致')
    ticket=b.safe(root,f'管理/仓管回执/{project}/{job}.json')
    record=f'{base}/日常/{job}.md'
    if args.action=='status':
        if ticket.exists():
            return b.read(ticket)
        return {'status':'unverified' if b.safe(root,record).exists() else 'pending','role':role,'job':job}
    packet=stdin()
    manual=args.action=='update'
    b.require(isinstance(packet,dict),'请提交一个 JSON 对象')
    if manual:
        b.require(packet.get('keeper')==role,'请由对应项目的仓管办理')
    if ticket.exists():
        receipt=b.read(ticket)
        if not manual or 'task' in packet:
            task=normalize(packet['task'] if manual else packet)
            b.require(receipt['task_hash']==b.sha(b.encode(task)),'同号材料已变化，请核对原任务')
        return {**receipt,'already_existed':True,'started':False}
    if b.safe(root,record).exists():
        return {'status':'unverified','record':record,'already_existed':True,'started':False}
    if manual and 'task' not in packet:
        # Compatibility with v1 manual summaries and handoffs. Never accepts a long-term card.
        spec=workers.selected(root,'keeper',manual=True)
        task=normalize(dict(date=packet['date'],scope=packet['scope'],facts='旧格式手动交接',handoff='handoff' in packet))
        result={k:v for k,v in packet.items() if k not in ('keeper','date','scope')}
        fields=list(FIELDS)+(['handoff'] if 'handoff' in packet else [])
        return save(root,project,job,task,result,fields,[],spec,False)
    task=normalize(packet['task'] if manual else packet)
    action=task['action']
    if action in english.LABELS:
        b.require(project=='english','英语动作仅限 keeper-english')
        english.check(root)
    if project=='english' and english.active(root):
        b.require(action not in LONG,'英语学习仅在完成实际周复习后制卡')
    b.require((action in english.LOCAL)==(args.action=='english-save'),'日常英语只通过 english-save 投递')
    if action in english.LOCAL:
        result,files=english.local_files(root,job,task)
        spec={'mode':'local','tool':'英语记录程序'}
        return save(root,project,job,task,result,FIELDS,[],spec,False,files)
    spec=workers.selected(root,'keeper',manual=manual)
    instruction,data,fields,skills,digest=context(root,project,job,task)
    if manual:
        b.require(packet.get('context_hash')==digest,'交接上下文已变化，请重新取得材料再核对')
        result=packet['result']
    else:
        result=workers.deliver(spec,role,instruction,data,args.run)
        if not args.run:
            result['skills']=skills
            if spec['mode']=='manual':
                result['envelope']={'keeper':role,'task':task,'context_hash':digest,'result':None}
            return result
    b.require(context(root,project,job,task)[-1]==digest,'整理期间项目已变化，请重新核对')
    return save(root,project,job,task,result,fields,skills,spec,not manual)
