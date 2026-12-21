"""UI for official institutional consecutive-buy screening."""
from html import escape
import streamlit as st
import consecutive_buy as cb
import institutional_rank as ir
import market_data as md


@st.cache_data(ttl=900, max_entries=128, show_spinner=False)
def latest_snapshot(day):
    return ir.fetch_snapshot(day, latest=True)


@st.cache_data(ttl=86400, max_entries=128, show_spinner=False)
def daily_snapshot(day):
    return ir.fetch_snapshot(day, latest=False)


@st.cache_data(ttl=900, max_entries=64, show_spinner=False)
def window_snapshot(end, count):
    return cb.fetch_window(end, count, snapshot_fetcher=daily_snapshot)


def render():
    st.subheader('📋 三大法人連續買超前20名')
    st.caption('上市＋上櫃普通股｜不限市值前50大｜採三大法人合計每日淨買超，不要求外資、投信、自營商各自都買超。')
    with st.expander('🏦 官股券商查詢（外部網站）', expanded=True):
        st.markdown('[嗨投資：八大官股買賣超](https://histock.tw/stock/broker8.aspx)　｜　[玩股網：八大公股銀行買賣超排行](https://www.wantgoo.com/stock/public-bank/buy-sell)')
        st.caption('官股部分先提供查詢連結，未納入下方排名。券商分點交易包含客戶委託，不代表國家隊實際持股；外站排行與統計口徑請以來源說明為準。')
    today = md.now_tw().date()
    a, b, c = st.columns([1, 1, 1])
    count = a.selectbox('至少連續買超交易日', [2, 3, 5, 10, 20], index=1, key='streak_count')
    specific = b.checkbox('查詢指定截止日期', key='streak_specific')
    requested = c.date_input('截止日期（台灣）', today, max_value=today,
                             disabled=not specific, key='streak_date')
    if st.button('🔄 更新連續買超名單', key='streak_refresh', use_container_width=True):
        latest_snapshot.clear()
        daily_snapshot.clear()
        window_snapshot.clear()
        st.rerun()
    st.caption(f'條件：最近 {count} 個交易日，每日三大法人合計淨買超均大於0；依這 {count} 日累計買超張數由大到小取前20名。同額依最近日買超、股票代號排序。')
    try:
        with st.spinner('比對官方交易日與每日法人買賣超…'):
            latest = daily_snapshot(requested) if specific else latest_snapshot(today)
            result = window_snapshot(latest['day'], count)
    except Exception:
        st.error('無法取得完整的連續交易日資料，暫不產生名單。請稍後更新，或改查已公布資料的截止日期。')
        st.caption('缺少任何一個交易日的日報時，系統不會跳過該日繼續計算。')
        return
    end = result['day']
    if not specific and end < today:
        st.info(f'目前使用最近已取得的共同交易日 {end}；今日可能休市或日報尚未齊備。')
    rows = result['rows']
    a, b, c = st.columns(3)
    a.metric('截止交易日', end.isoformat())
    b.metric('檢查交易日數', f'{count} 日')
    c.metric('本榜股票', f'{len(rows)} 檔')
    st.caption(f"檢查區間：{result['days'][-1]} ～ {end}｜查詢完成時間：{result['retrieved']:%Y-%m-%d %H:%M:%S}（台灣）。不足20檔時依實際符合數量顯示。")
    with st.expander('檢查交易日與官方來源'):
        st.write('、'.join(d.isoformat() for d in reversed(result['days'])))
        for source in result['sources']:
            for market, report in source['reports'].items():
                st.markdown(f"{source['day']} · {market}：[官方日報]({report['source_url']})")
    search = st.text_input('在本榜20名中搜尋', placeholder='股票代號或公司名稱', key='streak_search').strip()
    visible = [r for r in rows if not search or search.casefold() in (r['code'] + r['name']).casefold()]
    st.download_button('⬇️ 下載完整連續買超前20名 CSV', cb.csv_bytes(rows),
                       f'三大法人連續{count}日買超前20名_{end}.csv', 'text/csv',
                       key='streak_csv', use_container_width=True)
    if not rows:
        st.info(f'目前沒有股票符合最近 {count} 個交易日每日合計淨買超的條件。')
        return
    if not visible:
        st.info('本榜前20名中沒有符合搜尋文字的股票。')
        return
    body = []
    for r in visible:
        body.append(f'<tr class="inst-row"><td class="inst-rank">{r["rank"]:02d}</td>'
                    f'<td class="inst-name"><span class="inst-code">{escape(r["code"])}</span>{escape(r["name"])}</td>'
                    f'<td>{escape(r["market"])}</td><td>≥{count}日</td>'
                    f'<td class="inst-total inst-buy">{ir.lots(r["cumulative"])}</td>'
                    f'<td class="inst-buy">{ir.lots(r["total"])}</td></tr>')
    header = '<thead><tr><th scope="col">排名</th><th scope="col">股票代號／名稱</th><th scope="col">市場</th><th scope="col">連續買超</th><th scope="col">區間累計（張）</th><th scope="col">最近日（張）</th></tr></thead>'
    st.caption('手機可左右滑動查看完整欄位；搜尋不改變原排名與下載內容。')
    st.markdown('<div class="inst-table-wrap" role="region" aria-label="三大法人連續買超排名" tabindex="0"><table class="inst-table">' + header + '<tbody>' + ''.join(body) + '</tbody></table></div>', unsafe_allow_html=True)
    st.caption(f'「≥{count}日」表示已確認最近{count}個交易日連買，未往前推算完整連買天數。張數保留3位小數；本頁為盤後籌碼資訊，僅供觀察參考。')
