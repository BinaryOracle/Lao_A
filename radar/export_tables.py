"""Export aggregate, time-aligned research tables from local data or a distributed snapshot."""
from pathlib import Path
import csv,json,sys
from aftermath import measure
BASE=Path(__file__).resolve().parent
def read(file):return json.loads((BASE/file).read_text(encoding='utf8'))
def export(out):
    out.mkdir(exist_ok=True,parents=True)
    if (BASE/'radar.json').exists():r=read('radar.json')
    else:
        page=(BASE/'A股情绪与板块周期.html').read_text(encoding='utf8')
        r,_=json.JSONDecoder().raw_decode(page,page.index('const B={')+len('const B='))
    x=read('intraday.json');c=read('catalyst.json')
    assert x['day']==r['days'][-1][0] and not r['partial']
    def write(file,rows):
        with (out/file).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f)
            for row in rows:w.writerow([round(v,5) if isinstance(v,float) else v for v in row])
        print(file,len(rows)-1)
    a=[['补跌日期','第五日','主题','原领涨','三中军','前一交易日同一龙头中军掉队','此前五日领先点数','补跌当日涨跌幅%',*[k+'第'+str(j)+'日累计%' for k in ['原龙','中军','其余成员','全组'] for j in range(1,6)]]]
    for q in measure(r):
        a.append([q['date'],q['end'],q['k'],r['names'][q['s']],'、'.join(r['names'][s] for s in q['cap']),'是' if q['prior'] else '否',q['gap'],q['fall'],*q['leader'],*q['middle'],*q['rest'],*q['group']])
    write('龙头补跌后五日跟踪.csv',a)
    a=[['日期','范围','分组','时点','有效数','对前收%','自开盘%','原龙对前收%','中军对前收%','上涨数','高于开盘','低于开盘','较开盘跌至少3%','收红但低于开盘','涨停数']]
    for k,z in [('普通高开≥3%',x['gap']),('涨停开盘',x['openingCap']),('昨日涨停',x['previous']),*x['themes'].items()]:
        for v in z:
            a.append([x['day'],'固定观察组' if k in x['themes'] else '沪深可比',k,v['t'][:2]+':'+v['t'][2:],*[v[b] for b in 'n r intra lead cap up above red loss diff sealed'.split()]])
    write('盘面八时点与板块承接.csv',a)
    a=[['起始年份或合计','样本范围','分组','指标','数值','单位','95%区间下限','95%区间上限','观察数','有效日期数','历史行情截止']]
    for y,yr in c['forecasts']['years'].items():
        def add(family,label,q,key,col,unit='%',n=None,days=None):
            if q.get(key) is None:return
            a.append([y,family,label,col,q[key],unit,*q.get(key+'_ci',[None,None]),q.get('n',n),q.get('days',days),c['period'][-1]])
        for k,q in yr['groups'].items():
            label={'已涨≥10%':'前5日≥10%','已涨<10%':'前5日<10%','先涨组去单笔最差':'前5日≥10%去单笔最差'}.get(k,k)
            typ='非限价开盘·全部' if k in ['预减或转差','负向低开≤−3%'] else '正向预告·非限价开盘' if k in ['正向预告','正向低开','平开至不足3%','翻倍预增','其他增长','扭亏'] else '正向预告·非限价且高开≥3%'
            for key,col in zip('gap hold mean median red back loss diff daily red_day nxt exit tail delayed exit_n'.split(),'开幅均值 收盘对前收 日内均值 日内中位 收低于开盘比例 收盘不高于前收比例 日内亏至少3%比例 收红却低于开盘比例 日等权日内 日等权收低比例 至次日开盘毛均值 考虑跌停延迟后毛均值 模拟退出亏至少5%比例 延迟样本 完整退出数'.split()):
                meta={**q,'red_day_ci':q.get('red_ci',[None,None])}
                if key=='red':meta.pop('red_ci',None)
                add(typ,label,meta,key,col,'次' if key in ['delayed','exit_n'] else '%')
        for k,q in yr['heatcheck'].items():
            for key,col in [('tail','退出亏至少5%比例差'),('loss','日内跌至少3%比例差'),('intraday','日内收益差'),('exit_ret','模拟退出收益差')]:
                add('正向预告高开·前20日涨幅≥20%减低组',k,q,key,col,'百分点',q['events'])
        for key,col in [('intraday','日内收益差'),('next_open_ret','至次日开盘收益差'),('red','低于开盘比例差')]:
            add('正向预告高开减其他高开','同日同板同开幅同前五日档',yr['control'],key,col,'百分点')
        t=c['transmission'][y]
        for k,q in [('基准触发日',t['hit']),('未触发日',t['other']),('触发且分歧',t['split']),('未触发且分歧',t['split_other']),*[(s+'%门槛',b) for s,b in t['sensitivity'].items()]]:
            for key,col,unit in [('improved','情绪分上升','天'),('board_loss','接力亏损','天'),('mixed','情绪分上升且接力亏损','天'),('board','次日接力均值','%'),('new','次日新高开组日内均值','%'),('mood','次日情绪分变化均值','分')]:
                add('普通高开不少于20只·次日反馈',k,q,key,col,unit,q['days'])
        if y!='合计':
            for k,q in c['years'][y].items():
                for key,col in [('intraday_mean','日内均值'),('close_below_preclose','回落至前收或以下比例'),('open_buy_next_open_mean','至次日开盘毛均值')]:
                    add('全市场高开代理·非限价',k,q,key,col)
    write('利好兑现与次日反馈统计.csv',a)
if __name__=='__main__':export(Path(sys.argv[1] if len(sys.argv)>1 else 'outputs').resolve())
