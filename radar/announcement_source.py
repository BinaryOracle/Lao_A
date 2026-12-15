"""Read public Eastmoney earnings-forecast records and timestamps. Cache only selected fields locally."""
from pathlib import Path
import requests,time,json,math,datetime
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parent.parent/'study'/'notices'
ROOT.mkdir(exist_ok=True,parents=True)
ANN='https://np-anotice-stock.eastmoney.com/api/security/ann'
FIN='https://datacenter-web.eastmoney.com/api/data/v1/get'
COLS='SECURITY_CODE,NOTICE_DATE,REPORT_DATE,PREDICT_TYPE,ADD_AMP_LOWER,ADD_AMP_UPPER,PREDICT_AMT_LOWER,PREDICT_AMT_UPPER,PREYEAR_SAME_PERIOD'
def query(url,params):
    for retry in range(4):
        try:
            r=requests.get(url,params=params,timeout=(7,18))
            if r.status_code in [429,403]: raise SystemExit('stop '+str(r.status_code))
            r.raise_for_status()
            reply=r.json()
            assert reply['success'],str(reply)[:140]
            time.sleep(.42)
            return reply
        except (requests.exceptions.RequestException,ValueError,AssertionError) as e:
            if retry==3:raise
            time.sleep(2**retry)
def collect(kind,s,e):
    dest=ROOT/f'{kind}-{s}.json'
    if dest.exists():return
    rows=[];n=1;expected=None
    while True:
        if kind=='A':
            arg=dict(sr=-1,page_size=100,page_index=n,ann_type='A',f_node='1',s_node='5',begin_time=s,end_time=e)
            res=query(ANN,arg)['data'];count=res['total_hits']
            for row in res['list']:
                if not any(t.get('column_code')=='001002004001' for t in row['columns']):continue
                rows.append({**{k:row[k] for k in ['art_code','title','display_time','eiTime','notice_date']},'codes':[x['stock_code'] for x in row['codes']]})
            pages=math.ceil(count/100)
        else:
            arg=dict(sortColumns='NOTICE_DATE,SECURITY_CODE',sortTypes='-1,1',pageSize=500,pageNumber=n,reportName='RPT_PUBLIC_OP_NEWPREDICT',columns=COLS,source='WEB',client='WEB',filter=f"(REPORT_DATE='{s}')(PREDICT_FINANCE_CODE=\"004\")")
            res=query(FIN,arg)['result'];count=res['count'];pages=res['pages'];rows.extend(res['data'])
        if n==1:expected=count
        if n>=pages:break
        n+=1
    print(kind,s,n,expected,len(rows),flush=True)
    dest.write_text(json.dumps(dict(source=url_for(kind),start=s,end=e,total=expected,records=rows),ensure_ascii=False),encoding='utf8')
def url_for(kind):return ANN if kind=='A' else FIN
def pull(which):
    if which=='F':
        for d in ['2026-09-30','2026-06-30','2026-03-31','2025-12-31','2025-09-30','2025-06-30','2025-03-31','2024-12-31']:collect('F',d,d)
    else:
        for yr in [2026,2025]:
            for a,b in [('10-01','11-20' if yr==2026 else '12-31'),('07-01','09-30'),('04-01','06-30'),('01-01','03-31')]:
                collect('A',str(yr)+'-'+a,str(yr)+'-'+b)
if __name__=='__main__':
    with ThreadPoolExecutor(2) as t:list(t.map(pull,['A','F']))
