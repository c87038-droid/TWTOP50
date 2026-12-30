"""Volume ranks UI; deep navy and pale gold theme matching the existing TOP50 website."""
from html import escape
import streamlit as st
import market_data as md
import volume_rank as vr


@st.cache_data(ttl=900, show_spinner=False, max_entries=4)
def cached_snapshot(today):
    return vr.fetch_snapshot(today)


def render():
    st.subheader('📊 成交量前20名')
    st.caption('上市＋上櫃普通股合併排名｜依正式收盤成交股數由大到小排序｜不含ETF、權證等非普通股。')
    st.markdown("""
    <style>
    .volume-table{min-width:0!important}
    .volume-table tr.vol-top50 td{background:#F7F1E4!important;border-bottom-color:#D9C69E!important}
    .volume-table tr.vol-top50 td:first-child{border-left:5px solid #BDA16B}
    .vol-badge{display:block;width:fit-content;padding:4px 9px;margin:5px 0 0;color:#614B25;background:#EADAB9;border:1px solid #BDA16B;border-radius:7px;font-size:15px;font-weight:850;white-space:nowrap}
    .volume-table .inst-total{color:#355575}
    @media(max-width:760px){
      .volume-table td,.volume-table th{padding:9px 8px!important}
      .volume-table .inst-code{display:block;margin:0}
      .volume-table .inst-name{font-size:18px}
      .vol-badge{font-size:12px;padding:3px 5px}
      .volume-table{min-width:550px!important}
    }
    </style>
    """, unsafe_allow_html=True)
    today = md.now_tw().date()
    if st.button('🔄 更新成交量排行', key='volume_refresh', use_container_width=True):
        cached_snapshot.clear()
    try:
        with st.spinner('讀取兩市場正式收盤行情與公司發行股數…'):
            result = cached_snapshot(today)
        st.session_state['volume_last'] = result
    except Exception as exc:
        result = st.session_state.get('volume_last')
        if result:
            st.warning(f'本次更新未成功，保留上次同日完整排行（資料日 {result["day"]}）。')
        else:
            st.error('暫時無法建立完整成交量及市值排行。請稍後再更新。')
            with st.expander('讀取狀態'):
                st.text(str(exc)[:500])
            return
    rows = result['rows']
    if result['day'] != today:
        st.info(f'目前顯示最近取得的共同交易日 {result["day"]}；非今日即時成交量。')
    hit = sum(r['cap_rank'] is not None for r in rows)
    a,b,c = st.columns(3)
    a.metric('資料交易日', str(result['day']))
    b.metric('成交量排行', f'{len(rows)} 檔')
    c.metric('其中市值前50大', f'{hit} 檔')
    st.caption('市值排名＝收盤價 × 官方公司資料所列已發行普通股數；以同一交易日收盤價計算，並非盤中市值排名。')
    with st.expander('官方資料來源及交易日'):
        for market, url in result['sources'].items():
            st.markdown(f'[{market}收盤行情]({url})')
        st.markdown(f'[上市公司基本資料]({md.LISTED_SHARES_URL})　｜　[上櫃公司基本資料]({md.OTC_SHARES_URL})')
        st.caption(f'讀取完成：{result["retrieved"]:%Y-%m-%d %H:%M:%S}（台灣）｜納入普通股 {result["count"]:,} 檔。')
    a,b = st.columns([2,1])
    query = a.text_input('搜尋本榜股票', placeholder='輸入股票代號或名稱', key='volume_search').strip().casefold()
    only = b.checkbox('只顯示市值前50大', key='volume_only_top50')
    visible = [r for r in rows if (not only or r['cap_rank'] is not None)
               and (not query or query in (r['code']+r['name']).casefold())]
    st.download_button('⬇️ 下載完整成交量前20名 CSV', vr.csv_bytes(result),
                       f'成交量前20名_{result["day"]}.csv', 'text/csv',
                       key='volume_csv', use_container_width=True)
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
                    f'<td class="inst-total">{vr.lots(r["shares_traded"])}</td><td>{escape(r["market"])}</td>'
                    f'<td>{px}</td><td class="{color}">{ptxt}</td></tr>')
    header = '<thead><tr><th>排名</th><th>股票代號／名稱</th><th>成交量(張)</th><th>市場</th><th>收盤價</th><th>漲跌幅</th></tr></thead>'
    st.markdown('<div class="inst-table-wrap" role="region" aria-label="成交量前20名" tabindex="0"><table class="inst-table volume-table">'+header+'<tbody>'+''.join(html)+'</tbody></table></div>',unsafe_allow_html=True)
    st.caption('1張＝1,000股；保留零股對應的小數張數。搜尋與篩選不會改變原始排名及CSV內容。手機可左右滑動查看其餘欄位。')
