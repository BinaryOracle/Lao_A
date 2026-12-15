"""Render a small current-day page and an immutable older-day payload."""
from pathlib import Path
from hashlib import sha256
from source import dumps,write,HERE
from ledger import amounts,DAILY,INST,TAGGED


def page(days,meta,out,web=False):
    payload=dict(days=days,meta=meta)
    if web:
        previous=days[:-1]
        archive=dumps(previous)
        name='history-'+sha256(archive.encode()).hexdigest()[:16]+'.json'
        dest=out/name
        if not dest.exists():
            write(dest,archive)
        light=[]
        for d in previous:
            rows=[r for z in d['lists'] if z['kind']==DAILY for r in z['rows']]
            totals=[amounts([r for r in rows if r['cat']==cat])[2] for cat in [INST,TAGGED]]
            light.append(dict(day=d['day'],totals=totals))
        payload.update(days=light+days[-1:],archive=name)
    data=dumps(payload).replace('<',r'\u003c')
    base=(HERE/'board.html').read_text(encoding='utf8')
    html=base.replace('/*STYLE*/',(HERE/'board.css').read_text(encoding='utf8'))
    html=html.replace('/*CODE*/',(HERE/'board.js').read_text(encoding='utf8')).replace('/*PAYLOAD*/',data)
    if '/*PAYLOAD*/' in html or len(html)<len(data):
        raise ValueError('页面生成失败')
    return html
