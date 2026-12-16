"""Official TWSE/TPEx daily institutional rankings. Counts are integer shares."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from html import unescape
from urllib.parse import urlencode
import csv
import io
import re
import market_data as md

TWSE_API = 'https://www.twse.com.tw/rwd/zh/fund/T86'
TWSE_FALLBACK = 'https://www.twse.com.tw/fund/T86'
TPEX_API = 'https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade'
TPEX_OPENAPI = 'https://www.tpex.org.tw/openapi/v1/tpex_3insti_daily_trading'
MARKETS = ('上市', '上櫃')

class RankingError(ValueError):
    pass

class NotPublished(RankingError):
    pass

class SourceUnavailable(RankingError):
    pass


def clean(v):
    return re.sub(r'\s+', '', re.sub(r'<[^>]*>', '', unescape(str('' if v is None else v))))


def field(v):
    return clean(v).replace('（','(').replace('）',')').replace('(','').replace(')','')


def parse_day(v):
    text = str(v or '').strip()
    m = re.search(r'(\d{3,4})[年/\-](\d{1,2})[月/\-](\d{1,2})', text)
    if m:
        y,mn,d = map(int, m.groups())
        return date(y+1911 if y<1911 else y,mn,d)
    if re.fullmatch(r'\d{7,8}',text):
        return md.parse_date(text)
    raise RankingError('報表缺少可驗證的交易日期')


def shares(v):
    text = clean(v).replace(',','').replace('，','').replace('−','-').replace('－','-').replace('＋','+')
    if not re.fullmatch(r'[+-]?\d+',text):
        raise RankingError('買賣超股數無效：'+text[:40])
    return int(text)


def find_index(fields, candidates):
    return next((fields.index(field(n)) for n in candidates if field(n) in fields),None)


def source_url(market,day):
    if market=='上市':
        return TWSE_API+'?'+urlencode(dict(date=day.strftime('%Y%m%d'),selectType='ALLBUT0999',response='json'))
    return TPEX_API+'?'+urlencode(dict(date=day.strftime('%Y/%m/%d'),type='Daily',sect='EW',id='',response='json'))


def check_date(actual, requested):
    if actual != requested:
        raise NotPublished(f'回傳交易日 {actual}，與查詢日 {requested} 不同')


def extract_tables(payload,market,requested):
    if not isinstance(payload,dict):
        raise RankingError('官方報表不是JSON物件')
    status=clean(payload.get('stat','ok')).lower()
    if status not in ('ok',''):
        raise NotPublished(str(payload.get('stat'))[:130])
    tables=payload.get('tables') or [payload]
    for t in tables:
        if not isinstance(t,dict) or not isinstance(t.get('fields'),list):
            continue
        raw=t.get('data')
        if not isinstance(raw,list) or not raw:
            continue
        dates=[]
        for container in (payload,t):
            for key in ('date','reportDate','Date'):
                if container.get(key):
                    dates.append(parse_day(container[key]))
        if not dates:
            for val in (payload.get('title'),t.get('title')):
                try: dates.append(parse_day(val))
                except RankingError: pass
        if not dates:
            raise RankingError('官方報表沒有日期，拒絕用查詢參數代替交易日')
        for d in dates:check_date(d,requested)
        for count_key in ('total','totalCount'):
            declared=t.get(count_key) if count_key in t else payload.get(count_key)
            if declared is not None and shares(declared)>len(raw):
                raise RankingError('官方報表只收到部分列，暫不產生排行榜')
        yield [field(x) for x in t['fields']],raw


def indexed_rows(payload,market,requested):
    for fs,raw in extract_tables(payload,market,requested):
        ix={
          'code':find_index(fs,('證券代號','股票代號','代號')),
          'name':find_index(fs,('證券名稱','股票名稱','名稱')),
          'foreign':find_index(fs,('外陸資買賣超股數(不含外資自營商)','外資及陸資(不含外資自營商)買賣超股數','外資及陸資買賣超股數(不含外資自營商)')),
          'trust':find_index(fs,('投信買賣超股數',)),
          'dealer':find_index(fs,('自營商買賣超股數','自營商合計買賣超股數')),
          'total':find_index(fs,('三大法人買賣超股數','三大法人買賣超股數合計')),
        }
        if any(x is None for x in ix.values()):
            # TPEx 24 fields: code/name, seven buy/sell/net triples, official total.
            repeated=[field(x) for x in ('買進股數','賣出股數','買賣超股數')]*7
            if (market=='上櫃' and len(fs)==24 and fs[0] in ('代號','證券代號')
                and fs[1] in ('名稱','證券名稱') and fs[2:23]==repeated
                and fs[23]=='三大法人買賣超股數合計'):
                ix=dict(code=0,name=1,foreign=4,trust=13,dealer=22,total=23)
            else:
                continue
        for v in raw:
            if not isinstance(v,(list,tuple)) or len(v)<=max(ix['code'],ix['name']):
                raise RankingError('報表列長度異常')
            code=clean(v[ix['code']])
            if not md.stock_code(code):
                continue
            if len(v)<=max(ix.values()):
                raise RankingError(f'{code} 法人欄位不完整')
            yield dict(code=code,name=clean(v[ix['name']]),market=market,day=requested,
                       **{k:shares(v[ix[k]]) for k in ('foreign','trust','dealer','total')})
        return
    raise NotPublished('指定日期尚無可辨識的完整法人明細')


def openapi_rows(payload,market,requested):
    if market!='上櫃' or not isinstance(payload,list) or not payload:
        raise NotPublished('櫃買OpenAPI尚未提供資料')
    aliases={
      'code':'SecuritiesCompanyCode','name':'CompanyName','day':'Date',
      'foreign':'Foreign Investors include Mainland Area Investors (Foreign Dealers excluded)-Difference',
      'trust':'SecuritiesInvestmentTrustCompanies-Difference','dealer':'Dealers-Difference','total':'TotalDifference'}
    names={k:field(v) for k,v in aliases.items()}
    for raw in payload:
        if not isinstance(raw,dict):raise RankingError('櫃買OpenAPI列格式異常')
        r={field(k):v for k,v in raw.items()}
        if names['day'] not in r:raise RankingError('櫃買OpenAPI沒有日期')
        check_date(parse_day(r[names['day']]),requested)
        if names['code'] not in r:raise RankingError('櫃買OpenAPI沒有股票代號')
        code=clean(r[names['code']])
        if not md.stock_code(code):continue
        if any(v not in r for v in names.values()):raise RankingError('櫃買OpenAPI欄位不完整')
        yield dict(code=code,name=clean(r[names['name']]),market=market,day=requested,
                   **{k:shares(r[names[k]]) for k in ('foreign','trust','dealer','total')})


def parse_report(payload,market,requested,min_stocks=None):
    if market not in MARKETS:raise RankingError('未知市場')
    rows=list(openapi_rows(payload,market,requested) if isinstance(payload,list) else indexed_rows(payload,market,requested))
    if not rows:raise NotPublished('沒有可排名的普通股法人資料')
    minimum=(500 if market=='上市' else 300) if min_stocks is None else min_stocks
    if len(rows)<minimum:raise RankingError(f'{market}法人資料僅{len(rows)}檔，疑似未完整公布')
    seen=set()
    for r in rows:
        if not r['name']:raise RankingError(r['code']+' 缺少股票名稱')
        if r['code'] in seen:raise RankingError('報表有重複股票：'+r['code'])
        seen.add(r['code'])
        if r['total']!=r['foreign']+r['trust']+r['dealer']:
            raise RankingError(r['code']+' 官方合計與分項不符，暫不產生排行')
    return dict(market=market,day=requested,records=rows)


def fetch_report(market,day,fetch_json=None):
    get=fetch_json or md.get_json
    u=source_url(market,day)
    urls=[u, u.replace(TWSE_API,TWSE_FALLBACK)] if market=='上市' else [u,TPEX_OPENAPI]
    errors=[]
    unpublished=[]
    for url in urls:
        try:p=get(url,timeout=10)
        except Exception as exc:
            errors.append(str(exc)[:160]);continue
        try:
            result=parse_report(p,market,day)
            result['source_url']=url
            return result
        except NotPublished as exc:unpublished.append(str(exc))
        except RankingError as exc:errors.append(str(exc))
    # A genuine, dated/no-data response can establish non-publication for a day.
    if unpublished:
        raise NotPublished(f'{market} {day}：'+unpublished[0])
    raise SourceUnavailable(f'{market} {day} 讀取失敗：'+'；'.join(errors))


def fetch_snapshot(requested,latest=True,lookback=14,fetch_json=None):
    """Choose one common published day; never combine dates or one-market-only rows."""
    today=md.now_tw().date()
    if requested>today:raise RankingError('不能查詢未來日期')
    attempts=[]
    days=[requested-timedelta(days=i) for i in range(lookback if latest else 1)]
    for d in days:
        if latest and d.weekday()>=5:continue
        reports={}; failures=[]
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs={m:pool.submit(fetch_report,m,d,fetch_json) for m in MARKETS}
            for m,f in jobs.items():
                try:reports[m]=f.result()
                except NotPublished as exc:failures.append(str(exc))
                except SourceUnavailable:raise
        if len(reports)==2:
            records=reports['上市']['records']+reports['上櫃']['records']
            if any(r['day']!=d for r in records):raise RankingError('交易日期不一致')
            return dict(day=d,records=records,reports=reports,retrieved=md.now_tw(),requested=requested,notes=attempts)
        attempts.extend(failures)
    raise NotPublished('查詢範圍內尚無上市、上櫃同一日的完整資料。'+'；'.join(attempts[:3]))


def rank_stocks(snapshot,direction,limit=20):
    if direction not in ('buy','sell'):raise RankingError('未知排行方向')
    rows=snapshot['records']
    if any(r['day']!=snapshot['day'] for r in rows):raise RankingError('禁止混合不同交易日排名')
    keys=[(r['market'],r['code']) for r in rows]
    if len(set(keys))!=len(keys):raise RankingError('排行榜資料重複')
    chosen=[r for r in rows if r['total']>0] if direction=='buy' else [r for r in rows if r['total']<0]
    chosen.sort(key=lambda r:((-r['total'] if direction=='buy' else r['total']),r['code'],r['market']))
    return [dict(r,rank=i) for i,r in enumerate(chosen[:limit],1)]


def lots(n):
    return f'{Decimal(n)/Decimal(1000):+,.3f}'


def csv_bytes(rows):
    out=io.StringIO();w=csv.writer(out)
    w.writerow(['交易日期','排名','股票代號','股票名稱','市場','三大法人買賣超股數','外資及陸資買賣超股數','投信買賣超股數','自營商買賣超股數','三大法人買賣超張數','外資及陸資買賣超張數','投信買賣超張數','自營商買賣超張數'])
    for r in rows:
        w.writerow([r['day'].isoformat(),r['rank'],r['code'],r['name'],r['market'],*[r[k] for k in ('total','foreign','trust','dealer')],*[str(Decimal(r[k])/Decimal(1000)) for k in ('total','foreign','trust','dealer')]])
    return ('\ufeff'+out.getvalue()).encode('utf-8')
