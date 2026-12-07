"""Completed daily-bar research. Pure calculations; no order placement."""
from datetime import datetime, date
from urllib.parse import quote, urlencode
import csv
import io
import math
import re
import market_data as md

LABELS = {'bull': '多頭排列', 'break60': '突破季線', 'break240': '突破年線', 'volume': '成交量放大', 'institution': '法人連續買超'}

def number(v):
    n = md.numeric(v)
    return float(n) if n is not None else None

def parse_bars(payload, cutoff):
    chart = payload.get('chart', {})
    if chart.get('error') or not chart.get('result'):
        raise ValueError('日K來源無有效結果')
    r = chart['result'][0]
    if r.get('meta', {}).get('exchangeTimezoneName') not in ('Asia/Taipei', None):
        raise ValueError('來源不是台灣市場時區')
    q = r['indicators']['quote'][0]
    out = {}
    for i, ts in enumerate(r.get('timestamp', [])):
        d = datetime.fromtimestamp(ts, md.TW).date()
        if d > cutoff:
            continue
        values = {k: number(q.get(k, [])[i]) if i < len(q.get(k, [])) else None for k in ('open', 'high', 'low', 'close', 'volume')}
        # Do not drop dates with missing opens: this would invent a next-day fill.
        if values['close'] is None or values['close'] <= 0:
            raise ValueError(f'{d} 收盤缺漏，無法安全計算連續日線')
        out[d] = dict(day=d, **values)
    if not out:
        raise ValueError('沒有已完成的日K')
    return [out[d] for d in sorted(out)]

def fetch_bars(symbol, cutoff):
    errors = []
    for host in ('query1.finance.yahoo.com', 'query2.finance.yahoo.com'):
        try:
            return parse_bars(md.get_json(f'https://{host}/v8/finance/chart/{quote(symbol)}?interval=1d&range=5y&events=div%2Csplits', timeout=12), cutoff)
        except Exception as exc:
            errors.append(str(exc)[:100])
    raise ValueError('日K讀取失敗：' + '；'.join(errors))

def features(bars, ratio=1.5):
    output, closes = [], []
    for i, b in enumerate(bars):
        closes.append(b['close'])
        ma = {n: sum(closes[-n:])/n if i+1 >= n else None for n in (5,20,60,120,240)}
        f = dict(b, ma=ma, volume_shares=b['volume'])
        f['bull'] = all(ma[n] is not None for n in ma) and all(ma[a] > ma[z] for a,z in ((5,20),(20,60),(60,120),(120,240))) if i >= 239 else None
        for n in (60,240):
            f['break'+str(n)] = None if i < n else (bars[i-1]['close'] <= output[-1]['ma'][n] and b['close'] > ma[n])
        vols = [x['volume'] for x in bars[max(0,i-20):i]]
        avg = sum(vols)/20 if len(vols)==20 and all(v is not None and v>=0 for v in vols) else None
        f['volume_ratio'] = b['volume']/avg if avg and b['volume'] is not None and b['volume']>=0 else None
        f['volume'] = f['volume_ratio'] >= ratio if f['volume_ratio'] is not None else None
        output.append(f)
    return output

def norm(s):
    return re.sub(r'[\s（）()]', '', re.sub('<[^>]+>', '', str(s)))

def parse_institutions(payload, requested):
    # A latest-day response must never masquerade as historical data.
    returned = payload.get('date') or payload.get('reportDate')
    if not returned or md.parse_date(returned) != requested:
        raise ValueError('法人報表日期不符或缺少可驗證日期')
    tables = payload.get('tables') or [payload]
    result = {}
    for table in tables:
        fields = [norm(x) for x in table.get('fields', [])]
        rows = table.get('data') or table.get('aaData') or []
        def locate(choices):
            return next((i for i,v in enumerate(fields) if v in choices), None)
        ix = {'code':locate(('證券代號','股票代號','代號')), 'foreign':locate(('外陸資買賣超股數不含外資自營商','外資及陸資買賣超股數不含外資自營商','外資及陸資不含外資自營商買賣超股數','外資及陸資買賣超股數')), 'trust':locate(('投信買賣超股數',)), 'dealer':locate(('自營商買賣超股數','自營商合計買賣超股數')), 'total':locate(('三大法人買賣超股數','三大法人買賣超','三大法人買賣超股數合計'))}
        if any(v is None for v in ix.values()):
            # TPEx's official 24-column layout has seven repeated buy/sell/net groups.
            # Only accept the documented shape and headers, never arbitrary positional data.
            if (len(fields)==24 and fields[0] in ('代號','證券代號')
                and fields[1] in ('名稱','證券名稱') and '三大法人' in fields[-1]
                and all(fields[i]=='買賣超股數' for i in (4,7,10,13,16,19,22))):
                ix = dict(code=0, foreign=4, trust=13, dealer=22, total=23)
            else:
                continue
        for row in rows:
            if len(row) <= max(ix.values()):
                continue
            code = str(row[ix['code']]).strip()
            values = {k: number(row[j]) for k,j in ix.items() if k!='code'}
            if md.stock_code(code) and all(v is not None for v in values.values()) and abs(values['total']-sum(values[k] for k in ('foreign','trust','dealer')))<=1:
                result[code] = values
    if not result:
        raise ValueError('法人報表欄位不符，請改匯入標準CSV；不推測欄位位置')
    return result

def fetch_institutions(market, day):
    if market == '上市':
        url = 'https://www.twse.com.tw/rwd/zh/fund/T86?' + urlencode(dict(date=day.strftime('%Y%m%d'),selectType='ALLBUT0999',response='json'))
    else:
        url = 'https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?' + urlencode(dict(date=day.strftime('%Y/%m/%d'),type='Daily',sect='EW',id='',response='json'))
    return parse_institutions(md.get_json(url, timeout=12), day)

def read_institution_csv(raw):
    result = {}
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    for r in reader:
        d = date.fromisoformat(r['date'])
        market, code = r['market'], r['code'].strip()
        if market not in ('上市','上櫃') or not md.stock_code(code):
            raise ValueError('market須為上市／上櫃，code須為股票代號')
        vals = {k:number(r[k]) for k in ('foreign','trust','dealer','total')}
        if any(v is None for v in vals.values()) or abs(vals['total']-sum(vals[k] for k in ('foreign','trust','dealer'))) > 1:
            raise ValueError('法人股數無效或三大法人合計不符')
        key = (market, d)
        if code in result.setdefault(key, {}):
            raise ValueError('CSV有重複股票日期')
        result[key][code] = vals
    return result

def institutional_signal(reports, market, code, days, n, kind):
    if len(days) < n:
        return None
    values = [reports.get((market,d), {}).get(code, {}).get(kind) for d in days[-n:]]
    if any(v is None for v in values):
        return None
    return all(v > 0 for v in values)

def match(f, selected, mode='全部符合'):
    vals = [f.get(k) for k in selected]
    if not vals: return False
    return all(v is True for v in vals) if mode=='全部符合' else any(v is True for v in vals)

def backtest(bars, start, end, selected, sell_ma=20, ratio=1.5, cash=1000000., fee=.001425, tax=.003, slip=.0005, mode='全部符合'):
    if start>end or cash<=0 or any(x<0 or x>=1 for x in (fee,tax,slip)) or sell_ma not in (20,60,240):
        raise ValueError('回測參數無效')
    if not selected or any(k not in ('bull','break60','break240','volume') for k in selected):
        raise ValueError('回測只支援已具備完整日K的技術條件')
    fs = features(bars, ratio)
    equity, trades, qty, entry, pending = [], [], 0, None, None
    initial = cash
    for f in fs:
        if not start <= f['day'] <= end:
            continue
        if pending:
            o = f['open']
            if o is not None and o>0 and f['volume_shares'] is not None and f['volume_shares']>0:
                if pending[0]=='buy' and not qty:
                    p = o*(1+slip)
                    qty = int(cash/(p*(1+fee)))
                    if qty:
                        cost = qty*p*(1+fee)
                        cash -= cost
                        entry = dict(signal=pending[1], day=f['day'], price=p, cost=cost, qty=qty)
                elif pending[0]=='sell' and qty:
                    p = o*(1-slip)
                    proceeds = qty*p*(1-fee-tax)
                    cash += proceeds
                    trades.append({'買進訊號日':entry['signal'], '買進日':entry['day'], '買價':entry['price'], '賣出訊號日':pending[1], '賣出日':f['day'], '賣價':p, '股數':qty, '淨損益':proceeds-entry['cost'], '報酬率%':100*(proceeds/entry['cost']-1)})
                    qty, entry = 0, None
            # Missing next open cancels this order, never jumps to a later day's open.
            pending = None
        equity.append({'日期':f['day'], '權益':cash+qty*f['close']})
        if qty:
            if f['ma'][sell_ma] is not None and f['close']<f['ma'][sell_ma]:
                pending = ('sell', f['day'])
        elif match(f,selected,mode):
            pending = ('buy', f['day'])
    if not equity:
        raise ValueError('所選日期沒有可用日K')
    peak, dd = initial, 0
    for r in equity:
        peak = max(peak, r['權益'])
        dd = min(dd, r['權益']/peak-1)
    return dict(equity=equity,trades=trades,return_pct=100*(equity[-1]['權益']/initial-1),drawdown_pct=100*dd,win_pct=100*sum(t['淨損益']>0 for t in trades)/len(trades) if trades else None,open_position=entry,pending=pending)
