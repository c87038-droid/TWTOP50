"""Historical Taiwan common-stock dividends from FinMind, with public HiStock fallback.
Amounts are per-share distribution face amounts; not yields or cash received.
"""
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
import re
import csv
import io
import market_data as md

API = 'https://api.finmindtrade.com/api/v4/data'
DOCS = 'https://finmind.github.io/tutor/TaiwanMarket/Fundamental/#taiwanstockdividend'
AMOUNTS = ('CashEarningsDistribution', 'CashStatutorySurplus',
           'StockEarningsDistribution', 'StockStatutorySurplus')

class DividendError(ValueError):
    pass


def valid_code(code):
    code = str(code).strip()
    if not md.stock_code(code):
        raise DividendError('請輸入4碼上市／上櫃普通股代號，例如2330；本頁不查詢ETF。')
    return code


def amount(v):
    if v is None or str(v).strip() in ('', '-', '--', '不適用'):
        return None
    try:
        d = Decimal(str(v).replace(',', '').strip())
    except InvalidOperation as exc:
        raise DividendError('股利金額格式異常') from exc
    if not d.is_finite() or d < 0:
        raise DividendError('股利金額必須是非負有限數字')
    return d


def sum_known(values):
    return None if any(v is None for v in values) else sum(values, Decimal(0))


def optional_day(v):
    text = str(v or '').strip()
    if text in ('', '-', '--', '不適用'):
        return ''
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError as exc:
        raise DividendError('股利日期格式異常') from exc


def earnings_period(raw):
    text = re.sub(r'\s+', '', str(raw or ''))
    match = re.fullmatch(r'(\d{2,4})年(?:第?([1-4])季|([上下])半年)?', text)
    if not match:
        return None, text or '未提供', None
    year = int(match[1])
    year = year + 1911 if year < 1911 else year
    if not 1900 <= year <= md.now_tw().year + 1:
        raise DividendError('股利所屬年度異常')
    if match[2]:
        quarters = frozenset((int(match[2]),))
    elif match[3]:
        quarters = frozenset((1,2) if match[3] == '上' else (3,4))
    else:
        quarters = frozenset((1,2,3,4))
    return year, text, quarters


def parse_payload(payload, code):
    code = valid_code(code)
    if not isinstance(payload, dict) or payload.get('status') != 200 or not isinstance(payload.get('data'), list):
        raise DividendError('股利資料來源回應異常或已達查詢額度，請稍後再試')
    events = {}
    for raw in payload['data']:
        if not isinstance(raw, dict) or str(raw.get('stock_id', '')).strip() != code:
            raise DividendError('回傳股票代號不一致')
        if any(k not in raw for k in AMOUNTS):
            raise DividendError('股利資料缺少必要金額欄位')
        year, period, quarters = earnings_period(raw.get('year'))
        base = optional_day(raw.get('date'))
        if not base:
            raise DividendError('股利資料缺少分派基準日')
        vals = {k: amount(raw[k]) for k in AMOUNTS}
        cash = sum_known([vals[k] for k in AMOUNTS[:2]])
        stock = sum_known([vals[k] for k in AMOUNTS[2:]])
        row = dict(code=code, year=year, period=period, quarters=quarters, base=base,
                   cash=cash, stock=stock, total=sum_known([cash, stock]),
                   cash_ex=optional_day(raw.get('CashExDividendTradingDate')),
                   stock_ex=optional_day(raw.get('StockExDividendTradingDate')),
                   payment=optional_day(raw.get('CashDividendPaymentDate')),
                   announced=optional_day(raw.get('AnnouncementDate')),
                   announcement_time=str(raw.get('AnnouncementTime') or ''))
        key = (period, base)
        prior = events.get(key)
        stamp = lambda r: (r['announced'], r['announcement_time'])
        if prior and stamp(row) == stamp(prior) and row != prior:
            raise DividendError('同一股利紀錄金額或日期衝突，暫不加總')
        if prior is None or stamp(row) >= stamp(prior):
            events[key] = row
    return sorted(events.values(), key=lambda r: (r['year'] or 0, r['base'], r['period']), reverse=True)


def annual_summary(rows):
    groups = {}
    for r in rows:
        if r['year'] is not None:
            groups.setdefault(r['year'], []).append(r)
    result = []
    for year, group in sorted(groups.items(), reverse=True):
        coverage = set()
        overlap = False
        for r in group:
            if r.get('basis') == 'ex_date':
                continue
            if coverage.intersection(r['quarters']):
                overlap = True
            coverage.update(r['quarters'])
        cash = None if overlap else sum_known([r['cash'] for r in group])
        stock = None if overlap else sum_known([r['stock'] for r in group])
        note = '期別重疊，請看明細' if overlap else '已收錄' + str(len(group)) + '筆（不保證全年完整）'
        if not overlap and coverage and coverage != {1,2,3,4}:
            note = '僅收錄第' + '、'.join(map(str,sorted(coverage))) + '季'
        result.append(dict(year=year, cash=cash, stock=stock,
                           total=sum_known([cash, stock]), count=len(group), note=note))
    return result


def fetch_api_policy(code, get_json=None):
    code = valid_code(code)
    params = dict(dataset='TaiwanStockDividend', data_id=code, start_date='2005-01-01')
    url = API + '?' + urlencode(params)
    p = (get_json or md.get_json)(url, timeout=20)
    rows = parse_payload(p, code)
    return dict(code=code, rows=rows, annual=annual_summary(rows), retrieved=md.now_tw(), source=url)


def display(v):
    if v is None:
        return '—'
    # Compact display; original precision is retained in the downloaded CSV.
    text = format(v.quantize(Decimal('0.0001')), 'f').rstrip('0').rstrip('.')
    return text or '0'


def csv_bytes(rows, name=""):
    out=io.StringIO(); w=csv.writer(out)
    w.writerow(['股票代號','股票名稱','彙整年度','來源所屬期別','現金股利(元/股)',
                '股票股利(配股面額元/股)','合計(配發額元/股)','除息日','除權日','現金發放日','分派基準日','公告日','年度彙整依據'])
    for r in rows:
        w.writerow([r['code'],name,r['year'] or '',r['period'],r['cash'],r['stock'],r['total'],
                    r['cash_ex'],r['stock_ex'],r['payment'],r['base'],r['announced'],'除權息日期年度' if r.get('basis') == 'ex_date' else '股利所屬年度'])
    return ('\ufeff'+out.getvalue()).encode('utf-8')


# Public HTML fallback; sources are never combined in a single result.
from html.parser import HTMLParser
from urllib.request import Request
from urllib.parse import quote

class _DividendTable(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.active=False; self.cell=None; self.row=[]; self.rows=[]
        self.in_title=False;self.title=''
    def handle_starttag(self, tag, attrs):
        if tag=='title':self.in_title=True
        if tag=='table' and 'tbBasic' in dict(attrs).get('class','').split():self.active=True
        if not self.active:return
        if tag=='tr':self.row=[]
        if tag in ('th','td'):self.cell=''
        if tag=='br' and self.cell is not None:self.cell+=' '
    def handle_data(self,data):
        if self.in_title:self.title+=data
        if self.active and self.cell is not None:self.cell+=data
    def handle_endtag(self,tag):
        if tag=='title':self.in_title=False
        if not self.active:return
        if tag in ('td','th') and self.cell is not None:
            self.row.append(re.sub(r'\s+','',self.cell));self.cell=None
        if tag=='tr' and self.row:self.rows.append(self.row);self.row=[]
        if tag=='table':self.active=False


def parse_histock(html,code):
    code=valid_code(code)
    parser=_DividendTable();parser.feed(html)
    match=re.search(r'^(.+?)\s*\('+re.escape(code)+r'\)\s*除權除息',parser.title.strip())
    if not match:raise DividendError('股利頁面的股票代號或標題無法驗證')
    required=('所屬年度','發放年度','除權日','除息日','股票股利','現金股利')
    if not parser.rows or any(k not in parser.rows[0] for k in required):
        raise DividendError('公開股利頁面格式異動，暫不顯示推測資料')
    indexes={k:parser.rows[0].index(k) for k in required}
    rows={}
    for cells in parser.rows[1:]:
        if len(cells)!=len(parser.rows[0]):raise DividendError('公開股利表格列長度不一致')
        read=lambda key:cells[indexes[key]]
        payyear=read('發放年度')
        if not re.fullmatch(r'\d{4}',payyear):raise DividendError('來源發放年度異常')
        payyear=int(payyear)
        def ex_day(s):
            if s in ('','-','--','－'):return ''
            if re.fullmatch(r'\d{1,2}/\d{1,2}',s):
                m,d=map(int,s.split('/'));return date(payyear,m,d).isoformat()
            return optional_day(s.replace('/','-'))
        cash=amount(read('現金股利'));stock=amount(read('股票股利'))
        cash_ex=ex_day(read('除息日'));stock_ex=ex_day(read('除權日'))
        dates=set(d[:4] for d in (cash_ex,stock_ex) if d)
        incomplete=(cash is None or stock is None or (cash>0 and not cash_ex) or (stock>0 and not stock_ex))
        year=int(next(iter(dates))) if len(dates)==1 and not incomplete else None
        row=dict(code=code,year=year,period=read('所屬年度'),quarters=None,
                 basis='ex_date',cash=cash,stock=stock,total=sum_known([cash,stock]),
                 cash_ex=cash_ex,stock_ex=stock_ex,payment='',base='',announced='',announcement_time='')
        key=(row['period'],payyear,cash_ex,stock_ex)
        if key in rows and rows[key]!=row:raise DividendError('同一除權息事件金額衝突')
        rows[key]=row
    return sorted(rows.values(),key=lambda r:(r['year'] or 0,r['cash_ex'] or r['stock_ex']),reverse=True),match[1].strip()


def fetch_public_policy(code):
    code=valid_code(code)
    url='https://histock.tw/stock/'+code+'/'+quote('除權除息')
    request=Request(url,headers={'User-Agent':'Mozilla/5.0','Accept':'text/html'})
    with md.opener().open(request,timeout=20) as response:
        html=response.read().decode('utf-8')
    rows,name=parse_histock(html,code)
    return dict(code=code,name=name,rows=rows,annual=annual_summary(rows),
                retrieved=md.now_tw(),source=url,basis='ex_date',source_name='HiStock 嗨投資',
                notice='主要股利來源暫時無法讀取，改用嗨投資公開除權息資料。年度按除權息日期彙整，不等同盈餘所屬年度；原始所屬年度保留於明細。')



def fetch_policy(code, get_json=None):
    code=valid_code(code)
    # Dependency-injected callers test API parsing without network fallback.
    if get_json is not None:
        result=fetch_api_policy(code,get_json)
    else:
        try:
            result=fetch_api_policy(code)
        except Exception:
            return fetch_public_policy(code)
    result.update(basis='earnings',source_name='FinMind TaiwanStockDividend',notice='',name='')
    return result


# Official TWSE/TPEx company directory for code/name resolution.
from concurrent.futures import ThreadPoolExecutor
import unicodedata


def normalized_query(text):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', str(text))).replace('臺','台').casefold()


def parse_company_directory(payload, market):
    if not isinstance(payload,list) or not payload:
        raise DividendError('公司名稱名單為空或格式異常')
    output={}
    for row in payload:
        if not isinstance(row,dict):raise DividendError('公司名稱資料列格式異常')
        code=str(row.get('公司代號') or row.get('SecuritiesCompanyCode') or row.get('CompanyCode') or '').strip()
        if not md.stock_code(code):continue
        full=str(row.get('公司名稱') or row.get('CompanyName') or '').strip()
        name=str(row.get('公司簡稱') or row.get('CompanyAbbreviation') or full).strip()
        if not name:raise DividendError('公司名稱欄位缺漏')
        item=dict(code=code,name=name,full_name=full,market=market)
        if code in output and output[code]!=item:raise DividendError('同一代號對應不同公司名稱')
        output[code]=item
    if not output:raise DividendError('沒有可辨識的普通股名稱資料')
    return list(output.values())


def fetch_company_directory(get_json=None):
    get=get_json or md.get_json
    endpoints={'上市':md.LISTED_SHARES_URL,'上櫃':md.OTC_SHARES_URL}
    stocks=[];warnings=[]
    def load(market, url):
        try:
            return get(url, timeout=15)
        except Exception:
            if market != '上櫃' or get_json is not None:
                raise
            req = Request(md.OTC_SHARES_FALLBACK, headers={'User-Agent': 'Mozilla/5.0'})
            with md.opener().open(req, timeout=15) as response:
                return list(csv.DictReader(io.StringIO(response.read().decode('utf-8-sig'))))
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs={market:pool.submit(load,market,url) for market,url in endpoints.items()}
        for market,job in jobs.items():
            try:
                items=parse_company_directory(job.result(),market)
                if len(items)<(500 if market=='上市' else 300):
                    raise DividendError('公司名單不完整')
                stocks.extend(items)
            except Exception:
                warnings.append(market+'公司名稱名單暫無法取得；可改輸入股票代號。')
    codes=[r['code'] for r in stocks]
    if len(codes)!=len(set(codes)):raise DividendError('上市與上櫃公司代號重複，暫不進行名稱匹配')
    return dict(stocks=sorted(stocks,key=lambda r:r['code']),warnings=warnings)


def match_companies(query, stocks):
    q=normalized_query(query)
    if not q:raise DividendError('請輸入股票代號或名稱，例如2330或台積電。')
    exact=[r for r in stocks if q in (normalized_query(r['code']),normalized_query(r['name']),normalized_query(r['full_name']))]
    if exact:return exact
    return [r for r in stocks if any(q in normalized_query(r[k]) for k in ('code','name','full_name'))]



def external_dividend_links(code, market=''):
    """User-facing pages, separate from the cached dividend data sources."""
    code = valid_code(code)
    suffix = '.TW' if market == '上市' else '.TWO' if market == '上櫃' else ''
    return (
        ('Yahoo 股利政策', f'https://tw.stock.yahoo.com/quote/{code}{suffix}/dividend'),
        ('Goodinfo 股利政策', f'https://goodinfo.tw/tw/StockDividendPolicy.asp?STOCK_ID={code}'),
    )
