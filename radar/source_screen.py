"""Read public screening snapshots, cache by trading date, verify the observations before use."""
from pathlib import Path
import requests, pandas as pd, io, time, json, sys, hashlib, datetime
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parent
CACHE=ROOT.parent/'screens'
CACHE.mkdir(exist_ok=True)
BASE='https://huggingface.co/datasets/lutaoyan/quant-data/resolve/main/market/screening/trade_date='
def pull(d):
    out=CACHE/(d+'.parquet')
    if out.is_file():return 'cached'
    try:
        j=requests.get(BASE+d+'/part-00000.parquet',timeout=(8,25))
        if j.status_code==429:return 'rate'
        j.raise_for_status()
        assert j.content[:4]==b'PAR1'
        a=pd.read_parquet(io.BytesIO(j.content),columns=['symbol','tradedate'])
        if len(a)<3900 or a.symbol.duplicated().any() or not a.tradedate.eq(d.replace('-','')).all():return 'format'
        out.write_bytes(j.content)
        time.sleep(.4)
        return 'ok'
    except Exception as e:return type(e).__name__
def fetch():
    days=pd.read_csv(ROOT/'long.csv',usecols=['day']).day.tolist()
    dates=[d for d in days if '2024-11-01'<=d<='2026-11-30'][::-1]
    bad=[]
    with ThreadPoolExecutor(3) as client:
        for i in range(0,len(dates),12):
            batch=dates[i:i+12]
            answers=list(client.map(pull,batch))
            bad.extend([(d,v) for d,v in zip(batch,answers) if v not in ('ok','cached')])
            print(i+len(batch),len(bad),batch[-1],answers[-1],flush=True)
            if 'rate' in answers or (len(batch)>=5 and all(a not in ('ok','cached') for a in answers)):break
    print('files',len(list(CACHE.glob('*.parquet'))),'failed',bad[:8])
if __name__=='__main__':fetch()
