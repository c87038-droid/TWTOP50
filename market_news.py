"""Financial RSS headline reader. Publication times remain distinct from retrieval time."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from urllib.request import Request
import re
import xml.etree.ElementTree as ET
import market_data as md

SOURCES = (
    dict(key='cnyes',name='鉅亨網',feed='https://news.cnyes.com/rss/v1/news/category/tw_stock',
         home='https://news.cnyes.com/',hosts=('news.cnyes.com',)),
    dict(key='cna',name='中央通訊社',feed='https://feeds.feedburner.com/rsscna/finance',
         home='https://www.cna.com.tw/',hosts=('www.cna.com.tw','cna.com.tw')),
)
TOPICS = ('大盤與法人', '產業與個股', '國際市場', '政策與總經')
MAX_BYTES = 2_000_000

class NewsError(ValueError):
    pass


def plain_text(text):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', unescape(str(text or '')))).strip()


def publication_time(text):
    text = str(text or '').strip()
    if not text:
        raise NewsError('缺少發布時間')
    try:
        result = parsedate_to_datetime(text)
    except (ValueError, TypeError, OverflowError):
        try:
            result = datetime.fromisoformat(text.replace('Z', '+00:00'))
        except ValueError as exc:
            raise NewsError('發布時間格式異常') from exc
    if result.tzinfo is None or result.utcoffset() is None:
        raise NewsError('發布時間缺少時區，暫不列入')
    return result.astimezone(md.TW)


def article_url(text, source):
    raw = str(text or '').strip()
    parts = urlsplit(raw)
    if (parts.scheme not in ('http','https') or parts.hostname not in source['hosts']
            or parts.username is not None or parts.password is not None):
        raise NewsError('文章連結不是已知媒體網址')
    try:
        if parts.port not in (None,80,443):raise NewsError('文章連結連接埠異常')
    except ValueError as exc:
        raise NewsError('文章連結格式異常') from exc
    if not parts.path.startswith('/news/'):
        raise NewsError('連結不是新聞文章頁面')
    query = [(k,v) for k,v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.lower().startswith('utm_') and k.lower() not in ('fbclid','gclid')]
    return urlunsplit(('https', parts.hostname, parts.path, urlencode(query), ''))


def topic(title):
    if any(k in title for k in ('美股','道瓊','那斯達克','標普','費半','歐股','日股','港股','亞股')):
        return '國際市場'
    if any(k in title for k in ('台股','加權','大盤','收盤','開盤','盤前','盤後','外資','投信','三大法人','官股','國安基金')):
        return '大盤與法人'
    if any(k in title for k in ('金管會','證交所','櫃買中心','央行','聯準會','利率','通膨','匯率','台幣','美元','關稅')):
        return '政策與總經'
    return '產業與個股'


def parse_feed(raw, source, at):
    if isinstance(raw,str):raw=raw.encode('utf-8')
    if len(raw)>MAX_BYTES or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise NewsError('RSS大小或格式異常')
    try:root=ET.fromstring(raw)
    except ET.ParseError as exc:raise NewsError('RSS內容不是有效XML') from exc
    if root.tag!='rss' or root.find('channel') is None:
        raise NewsError('無法辨識RSS新聞頻道')
    output=[];skipped=0
    for item in root.findall('./channel/item')[:200]:
        try:
            title=plain_text(item.findtext('title'))
            if not title:raise NewsError('缺少新聞標題')
            published=publication_time(item.findtext('pubDate'))
            if published>at+timedelta(minutes=5):raise NewsError('發布日期晚於現在')
            original=item.findtext('{http://rssnamespace.org/feedburner/ext/1.0}origLink')
            url=article_url(original or item.findtext('link'),source)
            output.append(dict(title=title,url=url,published=published,source=source['name'],
                               source_key=source['key'],topic=topic(title)))
        except (NewsError,ValueError,TypeError):
            skipped+=1
    if not output and root.findall('./channel/item'):
        raise NewsError('RSS沒有可驗證發布時間及連結的新聞')
    return output,skipped


def fetch_bytes(url):
    request=Request(url,headers={'User-Agent':'Mozilla/5.0','Accept':'application/rss+xml,application/xml,text/xml'})
    with md.opener().open(request,timeout=12) as response:
        raw=response.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise NewsError('RSS內容過大')
    return raw


def fetch_news(at=None, get_bytes=None):
    at=at or md.now_tw()
    get=get_bytes or fetch_bytes
    rows=[];statuses=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs=[pool.submit(get,s['feed']) for s in SOURCES]
        for source,job in zip(SOURCES,jobs):
            try:
                items,skipped=parse_feed(job.result(),source,at)
                rows.extend(items)
                statuses.append(dict(source=source['name'],ok=True,count=len(items),skipped=skipped))
            except Exception:
                statuses.append(dict(source=source['name'],ok=False,count=0,skipped=0))
    unique=[];seen_urls=set();seen_titles=set()
    for row in sorted(rows,key=lambda r:r['published'],reverse=True):
        title=re.sub(r'\s+','',row['title']).casefold()
        if row['url'] in seen_urls or title in seen_titles:continue
        seen_urls.add(row['url']);seen_titles.add(title);unique.append(row)
    return dict(items=unique,retrieved=at,statuses=statuses)


def filter_news(items, at, days=3, source='全部來源', category='全部主題', query=''):
    start=at.date()-timedelta(days=days-1)
    query=query.strip().casefold()
    return [r for r in items if start<=r['published'].date()<=at.date()
            and (source=='全部來源' or r['source']==source)
            and (category=='全部主題' or r['topic']==category)
            and (not query or query in r['title'].casefold())]
