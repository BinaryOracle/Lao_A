"""Publish the authenticated research site from an existing full offline snapshot."""
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
PAGE='A股情绪与板块周期.html'


def data(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<',r'\u003c')


def atomic(path,content):
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=path.parent,delete=False) as tmp:
        tmp.write(content)
    os.chmod(tmp.name,0o644)
    os.replace(tmp.name,path)


def build(snapshot,out):
    src=Path(snapshot).read_text(encoding='utf8')
    marker='const B={'
    if marker not in src:
        raise ValueError('Source must be the complete offline research page')
    obj=json.JSONDecoder().raw_decode(src,src.index(marker)+len(marker)-1)[0]
    out=Path(out)
    out.mkdir(exist_ok=True,parents=True)
    fields=['cycle','ts','rets','lab','robust','micro']
    rest={k:obj[k] for k in fields}
    rest['date']=obj['days'][-1][0]
    payload=data(rest)
    filename='research-'+hashlib.sha256(payload.encode()).hexdigest()[:16]+'.json'
    atomic(out/filename,payload)
    # The overview uses 15-day strips and the monthly heat calendar.
    for k in fields:
        obj[k]={}
    obj['cycle']={k:[None]*max(0,len(rows)-15)+rows[-15:] for k,rows in rest['cycle'].items()}
    obj['ts']={k:[[v[0]] for v in rows[:-1]]+[rows[-1]] for k,rows in rest['ts'].items()}
    def get(f):
        return (HERE/f).read_text(encoding='utf8')
    page=get('index.html').replace('/*CYCLE_STYLE*/','\n'.join(get(f) for f in
        ('cycle.css','panel.css','lab.css','research.css')))
    page=page.replace('<script>/*ECHARTS*/</script><script>/*ICONS*/</script>','')
    page=page.replace('/*DATA*/',data(obj))
    page=page.replace('<main>','<main><p id="loading" role="status" data-archive="'+filename+'" hidden></p>',1)
    page=page.replace('<!--MORE-->','').replace('<!--FLOW-->','')
    scripts=['pages.js','flow.js','views.js','lab.js','repricing.js','web.js','runtime.js']
    page=page.replace('</body>',''.join('<script>'+get(f)+'</script>' for f in scripts)+'</body>')
    atomic(out/PAGE,page)
    for f in ['echarts.min.js','lucide.min.js']:
        atomic(out/f,get(f))
    print('Research overview',len(page.encode()),'archive',filename,len(payload.encode()))


if __name__=='__main__':
    build(sys.argv[1],sys.argv[2])
