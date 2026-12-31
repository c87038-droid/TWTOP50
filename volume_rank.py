"""Combined TWSE/TPEx official closing volume ranks, with same-date cap tags."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
import csv
import io
import market_data as md
import dated_official as d

MARKETS = ('上市', '上櫃')
MINIMUM = {'上市': 500, '上櫃': 300}


def volume(v):
    n = d.number(str(v))
    if n is None or n < 0 or n != n.to_integral_value():
        raise ValueError('成交股數缺漏或格式異常')
    return int(n)


def amount(v):
    n = d.number(str(v))
    if n is None or n < 0 or n != n.to_integral_value():
        raise ValueError('成交金額缺漏或格式異常')
    return int(n)


def parse_quotes(payload, market, day, minimum=None, rank_by='shares_traded'):
    """Read exact dated daily report or dated OpenAPI array; units are shares."""
    rows = []
    if isinstance(payload, list):
        keys = ('Code', 'Name', 'ClosingPrice', 'TradeVolume') if market == '上市' else (
            'SecuritiesCompanyCode', 'CompanyName', 'Close', 'TradingShares')
        for raw in payload:
            code = d.clean(raw.get(keys[0]))
            if not md.stock_code(code):
                continue
            if md.parse_date(raw.get('Date')) != day:
                raise ValueError('OpenAPI回傳日期不符')
            rows.append(dict(code=code, name=d.clean(raw.get(keys[1])),
                             price=d.number(raw.get(keys[2])), shares_traded=volume(raw.get(keys[3])),
                             change=d.number(str(raw.get('Change', '')))))
            if rank_by == 'amount':
                field = 'TradeValue' if market == '上市' else 'TransactionAmount'
                rows[-1]['amount'] = amount(raw.get(field))
    else:
        actual = d._payload_day(payload)
        if actual is not None and actual != day:
            raise ValueError('日報回傳日期不符')
        candidates = []
        for fields, raw, _ in d.fields_tables(payload):
            get = lambda *names: d._find_field(fields, names)
            code_i = get('證券代號', '代號', '股票代號')
            name_i = get('證券名稱', '名稱', '股票名稱')
            price_i = get('收盤價', '收盤')
            vol_i = get('成交股數', '成交股數(股)', '成交股數（股）')
            amount_i = get('成交金額', '成交金額(元)', '成交金額（元）', '成交值', '成交值(元)', '成交值（元）')
            if rank_by == 'amount' and amount_i is None:
                continue
            date_i = get('日期', '資料日期', '交易日期')
            change_i = get('漲跌價差', '漲跌', '漲跌價')
            sign_i = get('漲跌(+/-)', '漲跌(+／-)', '漲跌符號', '+/-')
            if None in (code_i, name_i, price_i, vol_i) or (actual is None and date_i is None):
                continue
            block = []
            for v in raw:
                required = (code_i, name_i, price_i, vol_i) + ((amount_i,) if rank_by == 'amount' else ())
                if not isinstance(v, (tuple, list)) or len(v) <= max(required):
                    raise ValueError('官方行情列不完整')
                code = d.clean(v[code_i])
                if not md.stock_code(code):
                    continue
                if date_i is not None and d.day_from(v[date_i]) != day:
                    raise ValueError('指定日期行情列日期不符')
                change = d._row_change(str(v[change_i]) if change_i is not None else '',
                                       v[sign_i] if sign_i is not None else '')
                block.append(dict(code=code, name=d.clean(v[name_i]), price=d.number(v[price_i]),
                                  shares_traded=volume(v[vol_i]), change=change))
                if rank_by == 'amount':
                    block[-1]['amount'] = amount(v[amount_i])
            candidates.append(block)
        rows = max(candidates, key=len, default=[])
    floor = MINIMUM[market] if minimum is None else minimum
    if len(rows) < floor or len({r['code'] for r in rows}) != len(rows):
        raise ValueError(f'{market}日報不完整或有重複代號（{len(rows)}檔）')
    return rows


def company_map(raw, market, minimum=None):
    info = {}
    for r in raw:
        code = str(r.get('公司代號') or r.get('SecuritiesCompanyCode') or '').strip()
        issued = md.company_shares(r)
        if md.stock_code(code) and issued:
            info[code] = issued
    if len(info) < (MINIMUM[market] if minimum is None else minimum):
        raise ValueError(f'{market}發行股數資料不足')
    return info


def make_rank(reports, info, day, minimums=None, rank_by='shares_traded'):
    """All ordinary shares with matched company metadata; volume is ranked before truncation."""
    stocks = []
    for market in MARKETS:
        min_count = (minimums or MINIMUM)[market]
        seen = set()
        for r in reports[market]:
            code = r['code']
            if code not in info[market]:
                continue
            if code in seen:
                raise ValueError('同市場股票代號重複')
            seen.add(code)
            price = r['price']
            cap = price * info[market][code] if price is not None and price > 0 else None
            prev = price - r['change'] if price is not None and r['change'] is not None else None
            pct = r['change'] / prev * 100 if prev is not None and prev > 0 else None
            stocks.append(dict(r, market=market, cap=cap, pct=pct))
        if len(seen) < min_count:
            raise ValueError(f'{market}有效普通股不足')
    by_cap = sorted((r for r in stocks if r['cap'] is not None),
                    key=lambda r: (-r['cap'], r['code'], r['market']))
    if len(by_cap) < 50:
        raise ValueError('有效收盤價不足50檔，不能確認市值前50大')
    cap_rank = {(r['market'], r['code']): i for i, r in enumerate(by_cap[:50], 1)}
    # Rank using unrounded integer shares or actual transaction amount in NTD.
    if rank_by not in ('shares_traded', 'amount'):
        raise ValueError('不支援的排行欄位')
    ranked = sorted((r for r in stocks if r[rank_by] > 0),
                    key=lambda r: (-r[rank_by], r['code'], r['market']))[:20]
    for i, r in enumerate(ranked, 1):
        r['rank'] = i
        r['cap_rank'] = cap_rank.get((r['market'], r['code']))
    return dict(day=day, rows=ranked, count=len(stocks), retrieved=md.now_tw())


def source_urls(market, day):
    if market == '上市':
        return (d.make_url(d.TWSE_DATED, date=day.strftime('%Y%m%d'), type='ALLBUT0999', response='json'),
                md.LISTED_QUOTE_URL)
    return (d.make_url(d.TPEX_DATED, date=day.strftime('%Y/%m/%d'), type='EW', response='json'),
            md.OTC_QUOTE_URL)


def fetch_snapshot(today, lookback=10, get_json=None, shares_data=None, rank_by='shares_traded'):
    get = get_json or md.get_json
    with ThreadPoolExecutor(max_workers=4) as pool:
        if shares_data is None:
            a = pool.submit(md.get_list, md.LISTED_SHARES_URL)
            b = pool.submit(md.get_otc_shares, md.opener())
            shares_data = {'上市': a.result(), '上櫃': b.result()}
        info = {m: company_map(shares_data[m], m) for m in MARKETS}
        # Fetch OpenAPI only once per refresh. Dated report takes precedence.
        def fetch_open(market):
            try:
                return get(source_urls(market, today)[1], timeout=12)
            except Exception:
                return None
        open_futures = {m: pool.submit(fetch_open, m) for m in MARKETS}
        def fetch_market(market, day):
            dated, op = source_urls(market, day)
            try:
                return parse_quotes(get(dated, timeout=12), market, day, rank_by=rank_by), dated
            except Exception as first:
                try:
                    return parse_quotes(open_futures[market].result(), market, day, rank_by=rank_by), op
                except Exception as second:
                    raise ValueError(f'{market} {day}：{first}；備援：{second}') from second
        problems = []
        for offset in range(lookback):
            day = today - timedelta(days=offset)
            if day.weekday() >= 5:
                continue
            # Do not call today's official close a completed session during trading hours.
            at = md.now_tw()
            if day == at.date() and at.hour * 60 + at.minute < 810:
                continue
            attempts = {m: pool.submit(fetch_market, m, day) for m in MARKETS}
            try:
                received = {m: f.result() for m, f in attempts.items()}
                result = make_rank({m: v[0] for m, v in received.items()}, info, day, rank_by=rank_by)
                result['sources'] = {m: v[1] for m, v in received.items()}
                return result
            except Exception as exc:
                problems.append(str(exc)[:180])
                # Ensure both requests finish before trying another date.
                for f in attempts.values():
                    try:
                        f.result()
                    except Exception:
                        pass
        raise ValueError('找不到同日完整的上市及上櫃收盤行情：' + '；'.join(problems[:2]))


def lots(n):
    return f'{Decimal(n)/1000:,.3f}'.rstrip('0').rstrip('.')


def csv_bytes(result):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(['交易日', '成交量排名', '股票代號', '名稱', '市場', '成交股數', '成交張數',
                     '收盤價', '漲跌幅(%)', '市值前50大名次'])
    for r in result['rows']:
        writer.writerow([result['day'], r['rank'], r['code'], r['name'], r['market'], r['shares_traded'],
                         Decimal(r['shares_traded'])/1000, r['price'] if r['price'] is not None else '',
                         f"{r['pct']:.2f}" if r['pct'] is not None else '', r['cap_rank'] or ''])
    return out.getvalue().encode('utf-8-sig')


def amount_csv_bytes(result):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(['交易日', '成交金額排名', '股票代號', '名稱', '市場', '成交金額(元)', '成交金額(億元)',
                     '成交股數', '成交張數', '收盤價', '漲跌幅(%)', '市值前50大名次'])
    for r in result['rows']:
        writer.writerow([result['day'], r['rank'], r['code'], r['name'], r['market'],
                         r['amount'], Decimal(r['amount'])/100000000,
                         r['shares_traded'], Decimal(r['shares_traded'])/1000,
                         r['price'] if r['price'] is not None else '',
                         f"{r['pct']:.2f}" if r['pct'] is not None else '', r['cap_rank'] or ''])
    return out.getvalue().encode('utf-8-sig')


def amount_yi(n):
    return f'{Decimal(n)/100000000:,.2f}'
