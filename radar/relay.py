"""Only send an explicitly constructed public market summary to the designated relay."""
import os, json, getpass, sys, re, datetime, hashlib
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
BASE=Path(__file__).resolve().parent
URL='https://xixiapi.io/v1/'
DEFAULT_MODEL='gpt-6.3-astra'
def relay(path,token,body=None):
    reply=requests.request('POST' if body else 'GET', URL+path,headers={'Authorization':'Bearer '+token},
                           json=body,allow_redirects=False,timeout=(10,110))
    if reply.status_code!=200:raise RuntimeError('Relay HTTP '+str(reply.status_code))
    return reply.json()
def models(token):
    return [x['id'] for x in relay('models',token)['data'] if re.fullmatch('gpt-[.a-zA-Z0-9_-]+',x['id'])]
def key():
    return os.environ.get('XIXI_API_KEY') or getpass.getpass('Relay key: ')
if __name__=='__main__' and '--list' in sys.argv:
    print(models(key()))
def summary(d):
    e=d['extra'];b=e['board'];n=d['names'];date=d['days'][-1][0]
    def take(o,fields):
        return {k:o[k] for k in fields.split()}
    status='phase cycle gain pain'
    field='n up dn w l strong more reverse earn follow weak sink sink5'
    panels={}
    for k,v in d['cycle'].items():
        r=v[-1]
        if r['category']=='观察':continue
        panels[k]=[r['category'],r['phase'],r['tag'],r['ret'],r['nup'],r['n'],r['cap'],n[r['leader']],r['leadR'],n[r['best']],r['bestR']]
    top=[(x['name'],x['y'],x['h'],x['r'],x['open']) for x in b['pool'] if x['h']>1 or x['y']>=2]
    return dict(date=date,time=d['tm'],盘中=d['partial'],近期情绪=[take(r,'day '+status) for r in d['market'][-4:]],
        午间情绪=take(d['noon']['market'],status) if 'noon' in d else None,
        榜单时间=e['concepts'][0][5] if e['concepts'] else None,
        浙大网新昨收开盘现价涨幅=[e['quotes']['600797'][k] for k in [5,6,2,3]],
        触板后分钟回封=[x['name'] for x in b['pool'] if x.get('back')],
        午间广度=take(d['noon']['wide'],field) if 'noon' in d else None,沪深京=take(d['recent'][date],field),
        沪深非ST估算=b['groups'],接力股昨板今板涨幅开盘涨幅=top[:25],
        观察组字段='类别 阶段 特征 当日均涨% 上涨数 总数 中军均涨% 昨日十日龙头 当日% 最强股 当日%',
        自选组=panels,东财概念涨幅上涨下跌数领涨股=[x[:5] for x in e['concepts'] if x[0] in ['机器人执行器','人形机器人','华为昇腾','华为鲲鹏','半导体概念','算力租赁','新零售']],
        行业前列=[x[:5] for x in e['industries'] if x[2]+x[3]>=15][:7],
        原龙头与候选=[dict(组别=z['theme'],原龙头=n[z['old']],候选=n.get(z['new']),判断=z['state'],跟涨=z['followers'],原龙跌停=z['limit'],候选前三日涨幅=z.get('three')) for z in d['handoffs'] if z['i']==len(d['days'])-1],
        分钟末价=[['时间']+[n[s] for s in d['focus']]]+[x for x in d['mins'] if x[0] in ('09:30','09:37','09:38','09:41','09:42','11:30')],
        指数={k:v[1] for k,v in zip(d['idx'],d['days'][-1][10])})
def digest(d):
    return hashlib.sha256(json.dumps(summary(d),sort_keys=True).encode()).hexdigest()
def matching(d):
    path=BASE/'comment.json'
    if path.exists():
        obj=json.loads(path.read_text())
        if obj.get('hash')==digest(d) and obj.get('model')==obj.get('requested')==os.environ.get('XIXI_MODEL',DEFAULT_MODEL):return obj
    return None
def analyse():
    d=json.loads((BASE/'radar.json').read_text())
    fields=['总判断','主线','异动','热点与退潮','接力与断板','节点','转强条件','转弱条件']
    prompt='你是A股超短线复盘分析员。只根据给出的行情，输出一个中文JSON对象，键依次为'+','.join(fields)+'，每项为40到100字的纯文本，禁用Markdown。结合交易者真正能验证的证据，每项写具体名字和分歧点，避免堆数字。区分盘中与收盘、观察组与概念指数、资金去向与价格表现。不能臆测真实资金、量化意图、消息，禁用交易指令和目标价。主线判断考虑中军和跟涨。异动结合观察组外行业。热点与退潮写当前活跃热点和旧热点。节点讨论候选是否先于跌停走强，切勿认定接替成功。转强、转弱条件各列两个可观察条件，勿虚构概率。总判断写分歧和午后变化。w/l是当日涨跌至少5%的家数，strong/more/reverse是昨涨至少5%家数/今日续涨/反跌至少5%。earn/follow是昨强今日均涨跌%和开盘至今均收益%。weak/sink/sink5是昨跌至少5%及今续跌和再跌至少5%。沪深非ST估算各项的prem ium指今日均涨幅，intra是开盘到当前，sealed为当前涨停家数。'
    model=os.environ.get('XIXI_MODEL',DEFAULT_MODEL)
    token=key()
    prompt=prompt.replace('prem ium','premium')+' 行业、概念榜若缺失，请明确限于观察组，若榜单时间与快照不同则对榜单单独注明时间。规则状态是当日暂定，板块名称仅代表固定观察组合。-2表示昨未触板，-1表示昨跌停，0作为今日连板数为未封板。'
    prompt+=' 最终输出时，所有数字已由应用另行绘制。你只写定性解释，近期情绪数组最后一条是当前状态，午间情绪发生在它之前，禁止反写时间顺序，严禁在任何字段复述阿拉伯数字、涨跌幅、时间、家数或连板数。特别区分相对昨收有溢价和从开盘价至今亏损。不要说板块带动另一板块，不能使用没有证据的因果。仅谈有数据支持的个股。'
    res=relay('chat/completions',token,dict(model=model,messages=[{'role':'system','content':prompt},{'role':'user','content':json.dumps(summary(d),ensure_ascii=False)}],response_format={'type':'json_object'},stream=False))
    raw=res['choices'][0]['message']['content']
    if token in raw or 'sk-' in raw:raise ValueError('invalid reply')
    result=json.loads(raw[raw.index('{'):raw.rindex('}')+1])
    if not all(isinstance(result.get(k),str) and 8<len(result[k])<380 for k in fields):raise ValueError('incomplete analysis')
    remote=res.get('model')
    if not remote or remote!=model:
        label=remote if isinstance(remote,str) and re.fullmatch(r'gpt-[.a-zA-Z0-9_-]{1,60}',remote) else 'unknown'
        raise ValueError('Relay model mismatch: '+label)
    obj=dict(hash=digest(d),generated=datetime.datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d %H:%M'),model=remote,requested=model,analysis={k:result[k] for k in fields})
    (BASE/'comment.json').write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
    print(remote,obj['analysis'])
if __name__=='__main__' and '--list' not in sys.argv:analyse()
