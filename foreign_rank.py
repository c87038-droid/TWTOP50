"""Foreign-investor net-buy rankings from complete daily official reports."""
from datetime import date
from decimal import Decimal
from urllib.parse import urlencode
import csv
import io
import institutional_rank as ir
import dated_official as official
import market_data as md


def validate_interval(start, end, today=None):
    today = today or md.now_tw().date()
    if not isinstance(start, date) or not isinstance(end, date):
        raise ir.RankingError('請選擇正確日期')
    if start > end:
        raise ir.RankingError('起始日期不可晚於截止日期')
    if end > today:
        raise ir.RankingError('不可查詢未來日期')


def month_starts(start, end):
    month = start.replace(day=1)
    while month <= end:
        yield month
        month = date(month.year + (month.month == 12), 1 if month.month == 12 else month.month + 1, 1)


def fetch_month_days(month, get_json=None):
    url = official.TWSE_INDEX + '?' + urlencode(dict(date=month.strftime('%Y%m%d'), response='json'))
    payload = (get_json or md.get_json)(url, timeout=15)
    if not isinstance(payload, dict) or str(payload.get('stat','')).upper() != 'OK':
        raise ir.SourceUnavailable(f'無法核對{month:%Y-%m}交易日，暫不進行區間加總')
    days = set()
    matched = False
    for fields, rows, _ in official.fields_tables(payload):
        fs = [official.clean(f) for f in fields]
        if '日期' not in fs or '發行量加權股價指數' not in fs:
            continue
        matched = True
        index = fs.index('日期')
        if payload.get('total') is not None and int(payload['total']) > len(rows):
            raise ir.RankingError('官方月報列數不足，暫不進行區間加總')
        for row in rows:
            try:day = official.day_from(row[index])
            except (ValueError,TypeError,IndexError) as exc:raise ir.RankingError('官方交易日期格式異常') from exc
            if (day.year, day.month) != (month.year, month.month) or day in days:
                raise ir.RankingError('官方月報日期重複或月份不符')
            days.add(day)
    if not matched:raise ir.RankingError('官方月報缺少日期及指數欄位')
    return sorted(days)


def interval_days(start, end, month_fetcher=None):
    validate_interval(start, end)
    fetch = month_fetcher or fetch_month_days
    result = []
    for month in month_starts(start, end):
        days = fetch(month)
        if any((d.year,d.month)!=(month.year,month.month) for d in days):
            raise ir.RankingError('交易日月份不符')
        result.extend(d for d in days if start <= d <= end)
    if len(result) != len(set(result)):raise ir.RankingError('交易日重複')
    return sorted(result)


def project_snapshot(snapshot):
    """Keep only the official foreign column to bound cache memory."""
    day = snapshot['day']
    if set(snapshot.get('reports',{})) != set(ir.MARKETS):
        raise ir.RankingError('上市／上櫃日報尚未齊備')
    reports = {}
    for market, report in snapshot['reports'].items():
        if report['day'] != day or not report['records']:
            raise ir.RankingError('上市／上櫃日報日期不一致或沒有資料')
        reports[market] = dict(day=day, source_url=report['source_url'], count=len(report['records']))
    records = []
    for r in snapshot['records']:
        records.append({k:r[k] for k in ('code','name','market','day','foreign')})
    return dict(day=day, records=records, reports=reports)


def aggregate_foreign(snapshots, days, limit=20):
    """Use all stocks every day, including daily net sales, before selecting top 20."""
    if not days or list(days) != sorted(set(days)):
        raise ir.RankingError('區間沒有可核對的交易日，或交易日順序不正確')
    totals = {}; observed = set(); sources = []
    for snapshot in snapshots:
        day = snapshot['day']
        if day not in days or day in observed:
            raise ir.RankingError('日報日期重複或不在查詢範圍')
        if set(snapshot.get('reports',{})) != set(ir.MARKETS):
            raise ir.RankingError(f'{day} 上市／上櫃資料不完整')
        for market, report in snapshot['reports'].items():
            if report['day'] != day:raise ir.RankingError('來源報表日期不一致')
            sources.append(dict(day=day,market=market,url=report['source_url']))
        seen = set()
        if not snapshot['records']:raise ir.RankingError('交易日日報沒有資料')
        for r in snapshot['records']:
            code = r['code']
            if (r['day'] != day or code in seen or not md.stock_code(code)
                    or r['market'] not in ir.MARKETS or not r['name']):
                raise ir.RankingError(f'{day} 股票資料日期、代號或名稱不正確')
            seen.add(code)
            foreign = ir.shares(r['foreign'])
            value = totals.setdefault(code,dict(code=code,name=r['name'],foreign=0,markets=set(),reported_days=0,last_day=day))
            value['foreign'] += foreign
            value['reported_days'] += 1
            value['markets'].add(r['market'])
            if day >= value['last_day']:
                value['name']=r['name'];value['last_day']=day
        observed.add(day)
    if observed != set(days):
        raise ir.RankingError('缺少交易日日報，暫不顯示不完整的區間排行')
    ranked = [r for r in totals.values() if r['foreign'] > 0]
    ranked.sort(key=lambda r:(-r['foreign'],r['code']))
    rows = [dict(code=r['code'],name=r['name'],foreign=r['foreign'],reported_days=r['reported_days'],
                 market='／'.join(m for m in ir.MARKETS if m in r['markets']),rank=i)
            for i,r in enumerate(ranked[:limit],1)]
    return dict(rows=rows,days=list(days),sources=sources,retrieved=md.now_tw())


def fetch_range(start, end, day_fetcher=None, month_fetcher=None, progress=None):
    days = interval_days(start,end,month_fetcher)
    if not days:
        raise ir.NotPublished('所選區間尚無已完成收盤的交易日，可能休市或今日尚未收盤')
    fetch = day_fetcher or (lambda d:project_snapshot(ir.fetch_snapshot(d,latest=False)))
    def snapshots():
        for i,day in enumerate(days,1):
            try:snapshot = fetch(day)
            except Exception as exc:
                raise ir.SourceUnavailable(f'{day} 日報尚未齊備或暫時無法讀取；請更新，或調整截止日期') from exc
            if progress:progress(i,len(days),day)
            yield snapshot
    result=aggregate_foreign(snapshots(),days)
    result.update(requested_start=start,requested_end=end)
    return result


def csv_bytes(result):
    out=io.StringIO();writer=csv.writer(out)
    writer.writerow(['查詢起日','查詢迄日','實際首交易日','實際末交易日','區間交易日數','排名','股票代號','股票名稱','市場','外資及陸資淨買超股數(不含外資自營商)','外資淨買超張數','有資料日數'])
    for r in result['rows']:
        writer.writerow([result['requested_start'],result['requested_end'],result['days'][0],result['days'][-1],
                         len(result['days']),r['rank'],r['code'],r['name'],r['market'],r['foreign'],
                         str(Decimal(r['foreign'])/Decimal(1000)),r['reported_days']])
    return ('\ufeff'+out.getvalue()).encode('utf-8')
