"""Consecutive positive daily net purchases on verified exchange sessions."""
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
import csv
import io
import institutional_rank as ir
import dated_official as official
import market_data as md


def trading_days(end, count, get_json=None):
    """Use dated TWSE monthly close rows, never weekdays as a holiday calendar."""
    get = get_json or md.get_json
    days = set()
    month = end.replace(day=1)
    for _ in range(5):
        payload = get(official.TWSE_INDEX + '?' + urlencode({
            'date': month.strftime('%Y%m%d'), 'response': 'json'}), timeout=12)
        if not isinstance(payload, dict) or str(payload.get('stat', '')).upper() != 'OK':
            raise ir.SourceUnavailable('無法取得官方交易日，暫不計算連續買超。')
        matched = False
        for fields, rows, _ in official.fields_tables(payload):
            clean = [official.clean(f) for f in fields]
            if '日期' not in clean or '發行量加權股價指數' not in clean:
                continue
            matched = True
            i = clean.index('日期')
            for row in rows:
                try:
                    d = official.day_from(row[i])
                except (IndexError, TypeError, ValueError) as exc:
                    raise ir.RankingError('官方交易日期格式異常') from exc
                if d.year != month.year or d.month != month.month:
                    raise ir.RankingError('官方交易日回傳月份不符')
                if d <= end:
                    days.add(d)
        if not matched:
            raise ir.SourceUnavailable('官方交易日欄位不完整')
        if len(days) >= count:
            result = sorted(days, reverse=True)[:count]
            if result[0] != end:
                raise ir.RankingError('排行榜截止日不在官方交易日內')
            return result
        month = (month - timedelta(days=1)).replace(day=1)
    raise ir.SourceUnavailable('交易日數量不足')


def rank_window(snapshots, days, count, limit=20):
    """Missing sessions fail; missing stock, zero or negative net breaks a streak."""
    if len(days) != count or days != sorted(set(days), reverse=True):
        raise ir.RankingError('連續交易日清單不正確')
    by_day = {s['day']: s for s in snapshots}
    if len(by_day) != len(snapshots) or set(by_day) != set(days):
        raise ir.RankingError('缺少交易日或交易日重複，不產生連續買超排名')
    maps = {}
    for day in days:
        records = by_day[day]['records']
        mapping = {}
        for row in records:
            key = (row['market'], row['code'])
            if row['day'] != day or key in mapping:
                raise ir.RankingError('資料日期不符或股票重複')
            mapping[key] = row
        if not mapping:
            raise ir.RankingError('有交易日沒有資料')
        maps[day] = mapping
    results = []
    for key, current in maps[days[0]].items():
        history = [maps[d].get(key) for d in days]
        if any(r is None or r['total'] <= 0 for r in history):
            continue
        results.append(dict(current, minimum_days=count,
                            cumulative=sum(r['total'] for r in history),
                            start=days[-1]))
    results.sort(key=lambda r: (-r['cumulative'], -r['total'], r['code'], r['market']))
    return [dict(row, rank=i) for i, row in enumerate(results[:limit], 1)]


def fetch_window(end, count, snapshot_fetcher=None, get_json=None):
    days = trading_days(end, count, get_json)
    fetch = snapshot_fetcher or (lambda d: ir.fetch_snapshot(d, latest=False))
    with ThreadPoolExecutor(max_workers=3) as pool:
        snapshots = list(pool.map(fetch, days))
    return {'day': end, 'days': days, 'rows': rank_window(snapshots, days, count),
            'retrieved': md.now_tw(), 'sources': snapshots}


def csv_bytes(rows):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(['排名', '股票代號', '股票名稱', '市場', '起始交易日', '截止交易日',
                     '至少連買交易日', '區間累計買超股數', '最近日買超股數'])
    for r in rows:
        writer.writerow([r['rank'], r['code'], r['name'], r['market'], r['start'],
                         r['day'], r['minimum_days'], r['cumulative'], r['total']])
    return ('\ufeff' + out.getvalue()).encode('utf-8')
