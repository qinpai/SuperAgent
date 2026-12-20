"""Agent-facing commands. All user data lives outside this checkout."""
from datetime import datetime, timezone
import argparse
import json
from pathlib import Path
import sys
from contextlib import contextmanager

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'skills/bootstrap-history/scripts'))
import bootstrap as b
import sources
import library
import workers
import recall


def stdin():
    return json.loads(sys.stdin.buffer.read().decode('utf-8-sig'))


def root_for(path):
    b.require(path.is_absolute() and path.resolve() == path, '请使用无跳转的私人目录绝对路径')
    b.require(not path.is_relative_to(HERE) and not any((p/'.git').exists() for p in [path,*path.parents]),
              '拒绝在工具目录或 Git 工作区内存放私人数据')
    return path


@contextmanager
def lock(root):
    folder = b.safe(root,'管理/写入中')
    try:
        folder.mkdir()
    except FileExistsError:
        raise ValueError('有写入正在进行，稍后重试。如曾异常退出，由管理员核对后清理空锁目录。') from None
    try:
        yield
    finally:
        folder.rmdir()


def fallback(root, plan, project, source):
    b.require(b.key(source) in plan.get(b.key(project),{}).get('sources',[]),'补录项未登记')
    path=b.safe(root, f'管理/补录/{project}/{source}.json')
    template=(HERE/'补录模板.md').read_text('utf8')
    return template.replace('【项目】',project).replace('【来源】',source).replace('【文件】',str(path))


def main():
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('--root', type=Path, default=HERE.parent/'Superagent-Data')
    commands=parser.add_subparsers(dest='action',required=True)
    for verb in ('setup','tools','configure','plan','audit','seal','add','prompt','receive','scan','read',
                 'review','index','search','recall','register','status','update','submit','distill',
                 'english-setup','english-resume','english-save'):
        cmd=commands.add_parser(verb,allow_abbrev=False)
        if verb=='english-resume':
            cmd.add_argument('--week',metavar='YYYY-Www')
        if verb=='english-save':
            cmd.set_defaults(project='english')
            cmd.add_argument('source',metavar='JOB')
        if verb in ('submit','distill'):
            cmd.add_argument('--run',action='store_true',help='仅按本机明确选定的外部 CLI 执行一次，省略时仅提供材料')
        if verb in ('scan','read'):
            cmd.add_argument('client',choices=sources.PATTERNS)
            cmd.add_argument('--base',type=Path,help='已授权的单个客户端会话目录')
        if verb=='read':
            cmd.add_argument('source')
            cmd.add_argument('--offset',type=int,default=0)
            cmd.add_argument('--version')
            cmd.add_argument('--limit',type=int,default=12000)
            cmd.add_argument('--include-child',action='store_true')
        if verb=='recall':
            target=cmd.add_mutually_exclusive_group(required=True)
            target.add_argument('--query')
            target.add_argument('--id')
            cmd.add_argument('--limit',type=int,default=3)
            cmd.add_argument('--mode',choices=recall.MODES,default='standard')
            for opt in ('valid','known','version'):
                cmd.add_argument('--'+opt)
        if verb=='search':
            cmd.add_argument('query')
        if verb=='register':
            cmd.add_argument('project')
        if verb in ('add','prompt','receive','update','submit','status'):
            cmd.add_argument('project')
            cmd.add_argument('source',metavar='JOB' if verb in ('submit','update','status') else 'SOURCE')
    args=parser.parse_args()
    root=root_for(args.root)
    a=args.action
    if a=='setup':
        return {**b.prepare(root),'workers':workers.describe(root),
                'handoff_skill':str(HERE/'skills/session-handoff/SKILL.md')}
    marker=b.safe(root,'部署.json')
    b.require(marker.is_file() and b.read(marker).get('schema')==b.MARKER,'请先 setup 并确认目录')
    if a=='tools':
        return workers.describe(root)
    if a=='configure':
        with lock(root):
            return workers.configure(root,stdin())
    if a in ('scan','read'):
        b.require(not (root/'已封存.json').exists(),'本批已封存，初始化读取已结束')
        if a=='scan':
            return sources.scan(args.client,args.base)
        return sources.page(args.client,args.source,args.base,args.offset,args.limit,args.version,args.include_child)
    if a=='plan':
        with lock(root):
            return b.init(root,stdin())
    b.require(b.safe(root,'批次.json').is_file(),'请先用 plan 登记授权的项目和来源')
    batch=b.read(b.safe(root,'批次.json'))
    b.require(batch['schema']==b.MARKER,'批次不匹配')
    plan=batch['projects']
    if a=='audit':
        return b.audit(root,plan)
    with lock(root):
        if a in ('review','index','search','recall','register','status','update','submit','distill',
                 'english-setup','english-resume','english-save'):
            return library.process(root,plan,args,stdin)
        if a=='seal':
            report=b.audit(root,plan)
            b.require(not report['gaps'],'本批缺件，请先 audit 并补录')
            if not report['sealed']:
                b.write(root,'已封存.json',b.encode({'time':datetime.now(timezone.utc).isoformat(),
                          'plan':b.sha(b.encode(plan)), 'cards':report['unreviewed']}))
            return b.audit(root,plan)
        b.require(not (root/'已封存.json').exists(), '本批已封存')
        project,source=b.key(args.project),b.key(args.source)
        if a=='prompt':
            return fallback(root,plan,project,source)
        packet=stdin() if a=='add' else b.read(b.safe(root,f'管理/补录/{project}/{source}.json'))
        return b.ingest(root,plan,project,source,packet)


if __name__=='__main__':
    try:
        result=main()
        print(result if isinstance(result,str) else json.dumps(result,ensure_ascii=False,indent=2))
    except Exception as e:
        # Don't print raw records, private paths or tool payloads on parse errors.
        sys.exit('未完成。'+(str(e) if type(e) is ValueError else type(e).__name__+'，请检查目录、版本或材料格式。'))
