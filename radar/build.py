from pathlib import Path
import sys, subprocess, json, zipfile
base=Path(__file__).resolve().parent
out=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else base/'outputs'
out.mkdir(exist_ok=True,parents=True)
def raw(f):return (base/f).read_text(encoding='utf8')
steps=(['refresh.py','review.py'] if '--update' in sys.argv else [])+['model.py','cycle.py']
if '--ai' in sys.argv:steps.append('relay.py')
if '--cached' in sys.argv:
    if '--update' in sys.argv or '--ai' in sys.argv:raise ValueError('cached mode is offline only')
    steps=[]
if '--snapshot' in sys.argv:
    if '--update' in sys.argv or '--ai' in sys.argv:raise ValueError('snapshot mode is offline only')
    steps=[]
    page=raw('A股情绪与板块周期.html')
    marker='const B='
    snapshot,_=json.JSONDecoder().raw_decode(page,page.index(marker+'{')+len(marker))
for f in steps:subprocess.run([sys.executable,str(base/f)],check=True,cwd=base)
html=raw('index.html').replace('/*CYCLE_STYLE*/',raw('cycle.css')+raw('panel.css')).replace('<!--MORE-->','<script>'+raw('pages.js')+'</script>').replace('<!--FLOW-->','<script>'+raw('flow.js')+'\n'+raw('views.js')+'</script>')
html=html.replace('</style>','\n'+raw('lab.css')+'\n'+raw('research.css')+'</style>',1)
html=html.replace('</body>', '<script>'+raw('lab.js')+'\n'+raw('repricing.js')+'\n'+raw('runtime.js')+'</script></body>')
for marker,file in [('/*ECHARTS*/','echarts.min.js'),('/*ICONS*/','lucide.min.js'),('/*DATA*/','radar.json')]:
    if file=='radar.json':
        from relay import matching
        obj=snapshot if '--snapshot' in sys.argv else json.loads(raw(file))
        from aftermath import measure
        obj['aftermath']=measure(obj)
        obj['ai']=matching(obj)
        obj['lab']=json.loads(raw('stats.json'))
        obj['robust']=json.loads(raw('robust.json'))
        obj['micro']=json.loads(raw('micro.json'))
        obj['catalyst']=json.loads(raw('catalyst.json'))
        tape=json.loads(raw('intraday.json')) if (base/'intraday.json').exists() else {}
        obj['intraday']=tape if tape.get('day')==obj['days'][-1][0] and not obj['partial'] else None
        assert obj['catalyst']['schema']=='catalyst-study-v2'
        payload=json.dumps(obj,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    else:payload=raw(file).replace('</script','<\\/script')
    html=html.replace(marker,payload)
d=obj
assert len(d['days'])>300 and len(d['themes'])==20
assert all(len(x)==len(d['days']) for x in d['ts'].values())
assert all(0<=x[1]<=100 and 0<=x[3]<=100 for x in d['days'])
assert all(x[0]<x[7] for x in d['events'])
assert all(a[0]<b[0] for a,b in zip(d['days'],d['days'][1:]))
print('days',len(d['days']),'events',len(d['events']),'bytes',len(html))
(out/'A股情绪与板块周期.html').write_text(html,encoding='utf8')
if '--pack' in sys.argv:
    archive=out/('A股复盘研究包.zip' if '--archive' in sys.argv else '研究源码与行情快照.zip')
    with zipfile.ZipFile(archive.with_suffix('.partial'),'w',zipfile.ZIP_DEFLATED) as z:
        # Redistributable snapshot. Original per-security and source-provider
        # panels are kept local because their licensing terms are not bundled.
        excluded={'radar.json','data.json','second.csv.gz','samples.csv.gz',
                  'long-tail.csv.gz','wide-tail.csv.gz','daily_short.csv',
                  'source_health.csv','source_check.json'}
        summaries={'comment.json','micro.json','robust.json','stats.json',
                   'universe.json','catalyst.json','intraday.json'}
        for f in base.iterdir():
            if not f.is_file() or f.name in excluded or f.name in {'A股情绪与板块周期.html','A股短线生态与利好兑现研究.md'}:
                continue
            if f.suffix in ('.py','.js','.html','.md','.css','.txt'):
                z.write(f,'pulse/'+f.name)
            elif f.name in summaries:
                z.write(f,'pulse/'+f.name)
        page=out/'A股情绪与板块周期.html'
        report=out/'A股短线生态与利好兑现研究.md'
        if page.exists(): z.write(page,'pulse/A股情绪与板块周期.html')
        for f in sorted(out.glob('*.csv')):
            if f.name in ['利好兑现与次日反馈统计.csv','龙头补跌六例逐日复盘.csv','盘面八时点与板块承接.csv','龙头补跌后五日跟踪.csv']:z.write(f,'pulse/'+f.name)
        for f in sorted(out.glob('龙虎榜*')):
            if f.suffix in {'.html','.csv'}:z.write(f,'pulse/'+f.name)
        board=base.parent/'board'
        if not (board/'update.py').exists(): board=base/'board'
        if (board/'update.py').exists():
            for f in sorted(board.iterdir()):
                if f.name in {'update.py','ledger.py','source.py','watch.json','board.html','board.css','board.js','webview.py'}:
                    z.write(f,'pulse/board/'+f.name)
        if report.exists(): z.write(report,'pulse/A股短线生态与利好兑现研究.md')
    archive.with_suffix('.partial').replace(archive)
    print('archive ready',archive.name,archive.stat().st_size)
