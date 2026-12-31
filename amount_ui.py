"""Transaction amount ranks UI; Minimal white, graphite and champagne gold theme matching the existing TOP50 website."""
from html import escape
import streamlit as st
import market_data as md
import volume_rank as vr


@st.cache_data(ttl=900, show_spinner=False, max_entries=4)
def cached_snapshot(today):
    return vr.fetch_snapshot(today, rank_by="amount")


def render():
    st.subheader('📊 成交金額前20名')
    st.caption('上市＋上櫃普通股合併排名｜依正式收盤實際成交金額由大到小排序｜不含ETF、權證等非普通股。')
    st.markdown("""
    <style>
    .amount-table{min-width:0!important}
    .amount-table tr.vol-top50 td{background:#F6ECD7!important;border-bottom-color:#DBC59B!important}
    .amount-table tr.vol-top50 td:first-child{border-left:5px solid #BA9B5E}
    .vol-badge{display:block;width:fit-content;padding:4px 9px;margin:5px 0 0;color:#634D27;background:#EEE0C2;border:1px solid #BA9B5E;border-radius:7px;font-size:15px;font-weight:850;white-space:nowrap}
    .amount-table .inst-total{color:#303640}
    @media(max-width:760px){
      .amount-table td,.amount-table th{padding:9px 8px!important}
      .amount-table .inst-code{display:block;margin:0}
      .amount-table .inst-name{font-size:18px}
      .vol-badge{font-size:12px;padding:3px 5px}
      .amount-table{min-width:550px!important}
    }
    </style>
    """, unsafe_allow_html=True)
    today = md.now_tw().date()
    if st.button('🔄 更新成交金額排行', key='amount_refresh', use_container_width=True):
        cached_snapshot.clear()
    try:
        with st.spinner('讀取兩市場正式收盤行情與公司發行股數…'):
            result = cached_snapshot(today)
        st.session_state['amount_last'] = result
    except Exception as exc:
        result = st.session_state.get('amount_last')
        if result:
            st.warning(f'本次更新未成功，保留上次同日完整排行（資料日 {result["day"]}）。')
        else:
            st.error('暫時無法建立完整成交金額及市值排行。請稍後再更新。')
            with st.expander('讀取狀態'):
                st.text(str(exc)[:500])
            return
    rows = result['rows']
    if result['day'] != today:
        st.info(f'目前顯示最近取得的共同交易日 {result["day"]}；非今日即時成交金額。')
    hit = sum(r['cap_rank'] is not None for r in rows)
    a,b,c = st.columns(3)
    a.metric('資料交易日', str(result['day']))
    b.metric('成交金額排行', f'{len(rows)} 檔')
    c.metric('其中市值前50大', f'{hit} 檔')
    st.caption('市值排名＝資料日收盤價 × 目前可取得的官方公司發行普通股數；非盤中市值排名。')
    with st.expander('官方資料來源及交易日'):
        for market, url in result['sources'].items():
            st.markdown(f'[{market}收盤行情]({url})')
        st.markdown(f'[上市公司基本資料]({md.LISTED_SHARES_URL})　｜　[上櫃公司基本資料]({md.OTC_SHARES_URL})')
        st.caption(f'讀取完成：{result["retrieved"]:%Y-%m-%d %H:%M:%S}（台灣）｜納入普通股 {result["count"]:,} 檔。')
    a,b = st.columns([2,1])
    query = a.text_input('搜尋本榜股票', placeholder='輸入股票代號或名稱', key='amount_search').strip().casefold()
    only = b.checkbox('只顯示市值前50大', key='amount_only_top50')
    visible = [r for r in rows if (not only or r['cap_rank'] is not None)
               and (not query or query in (r['code']+r['name']).casefold())]
    st.download_button('⬇️ 下載完整成交金額前20名 CSV', vr.amount_csv_bytes(result),
                       f'成交金額前20名_{result["day"]}.csv', 'text/csv',
                       key='amount_csv', use_container_width=True)
    st.markdown('**🟨 金色標記＝市值前50大（並顯示市值名次）**')
    if not visible:
        st.info('目前沒有符合篩選條件的股票。')
        return
    html = []
    for r in visible:
        badge = f'<span class="vol-badge">★ 市值前50大・第 {r["cap_rank"]} 名</span>' if r['cap_rank'] else ''
        cls = 'vol-top50' if r['cap_rank'] else ''
        px = f'{r["price"]:,.2f}' if r['price'] is not None and r['price'] > 0 else '—'
        pct = r['pct']
        ptxt = f'{pct:+.2f}%' if pct is not None else '—'
        color = 'inst-buy' if pct is not None and pct > 0 else 'inst-sell' if pct is not None and pct < 0 else ''
        html.append(f'<tr class="{cls}"><td class="inst-rank">{r["rank"]:02d}</td>'
                    f'<td class="inst-name"><span class="inst-code">{escape(r["code"])}</span>{escape(r["name"])}{badge}</td>'
                    f'<td class="inst-total">{vr.amount_yi(r["amount"])}</td><td>{escape(r["market"])}</td>'
                    f'<td>{px}</td><td class="{color}">{ptxt}</td></tr>')
    header = '<thead><tr><th>排名</th><th>股票代號／名稱</th><th>成交金額(億元)</th><th>市場</th><th>收盤價</th><th>漲跌幅</th></tr></thead>'
    st.markdown('<div class="inst-table-wrap" role="region" aria-label="成交金額前20名" tabindex="0"><table class="inst-table amount-table">'+header+'<tbody>'+''.join(html)+'</tbody></table></div>',unsafe_allow_html=True)
    st.caption('金額採官方原始成交金額排序，表格以新臺幣億元顯示至小數第2位；CSV保留完整元數及成交量。搜尋與篩選不會改變原始排名及CSV內容。手機可左右滑動查看其餘欄位。')
