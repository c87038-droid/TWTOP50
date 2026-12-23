"""Large-text dividend history view."""
from html import escape
import streamlit as st
import dividend_policy as dp


@st.cache_data(ttl=3600, max_entries=128, show_spinner=False)
def cached_policy(code):
    return dp.fetch_policy(code)


@st.cache_data(ttl=86400, max_entries=1, show_spinner=False)
def cached_directory():
    return dp.fetch_company_directory()


def year_label(year):
    return f'{year}（民國{year-1911}年）'


def render():
    st.subheader('💰 歷年股利政策')
    st.caption('上市／上櫃普通股｜查詢歷年現金股利、股票股利及除權息明細。')
    try:
        directory = cached_directory()
    except Exception:
        directory = {'stocks': [], 'warnings': ['股票名稱名單暫無法取得；可改輸入股票代號。']}
    stocks = directory['stocks']
    names = {r['code']: r['name'] for r in stocks}
    for warning in directory['warnings']:
        st.caption(warning)
    if directory['warnings'] and st.button('🔄 更新股票名稱名單', key='dividend_directory_refresh', use_container_width=True):
        cached_directory.clear()
        st.rerun()
    with st.form('dividend_query_form'):
        entered = st.text_input('股票代號或名稱', value=st.session_state.get('dividend_query','2330'),
                                placeholder='例如2330、台積電、鴻海、環球晶；也可輸入部分名稱', key='dividend_code_input').strip()
        submitted = st.form_submit_button('🔍 查詢歷年股利', use_container_width=True)
    if submitted:
        st.session_state.pop('dividend_pending_matches', None)
        query = dp.normalized_query(entered)
        try:
            if query.isascii() and query.isdigit() and len(query) == 4:
                st.session_state['dividend_query'] = dp.valid_code(query)
            else:
                matches = dp.match_companies(entered, stocks)
                if not matches:
                    st.error('找不到符合的股票名稱。請輸入其他名稱或4碼普通股代號。' if not directory['warnings'] else '公司名稱名單尚未齊備或沒有符合項目，請改輸入股票代號，或稍後重試。')
                    return
                if len(matches) == 1:
                    st.session_state['dividend_query'] = matches[0]['code']
                else:
                    st.session_state['dividend_pending_matches'] = matches
        except dp.DividendError as exc:
            st.error(str(exc))
            return
    pending = st.session_state.get('dividend_pending_matches')
    if pending:
        lookup = {r['code']: r for r in pending}
        selected = st.selectbox('有多檔符合，請選擇股票', list(lookup),
                                format_func=lambda c: f"{c} {lookup[c]['name']}（{lookup[c]['market']}）",
                                key='dividend_company_match')
        if st.button('查看這檔股票', key='dividend_confirm_company', use_container_width=True):
            st.session_state['dividend_query'] = selected
            st.session_state.pop('dividend_pending_matches', None)
        else:
            st.info('請選擇股票後，按「查看這檔股票」。')
            return
    code = st.session_state.setdefault('dividend_query', '2330')
    selected_stock = next((r for r in stocks if r['code'] == code), {})
    link_identity = f"{code} {names.get(code, '')}".strip()
    st.markdown(f'#### 🔗 {escape(link_identity)}｜股利政策查詢連結')
    links = dp.external_dividend_links(code, selected_stock.get('market', ''))
    for column, (label, url) in zip(st.columns(2), links):
        with column:
            st.link_button(label, url, use_container_width=True)
    st.caption('站內資料尚未更新或查不到時，可點上方按鈕另開該檔股票的股利頁面；配發金額與日期請以公司最新公告為準。')
    span = st.selectbox('顯示年度', ['近10個年度', '近5個年度', '全部年度'], key='dividend_span')
    if st.button('🔄 重新讀取股利資料', key='dividend_refresh', use_container_width=True):
        cached_policy.clear()
        cached_directory.clear()
        st.rerun()
    st.markdown('[公開資訊觀測站：核對公司公告](https://mops.twse.com.tw/mops/#/web/home)　｜　[FinMind：股利資料說明](https://finmind.github.io/tutor/TaiwanMarket/Fundamental/#taiwanstockdividend)')
    try:
        with st.spinner('讀取歷年股利政策…'):
            result = cached_policy(code)
    except Exception:
        st.error('暫時無法取得股利資料，可能是來源連線異常或查詢額度限制。可先點上方Yahoo或Goodinfo連結查看該檔股利，或至公開資訊觀測站核對公告。')
        return
    name = names.get(code) or result.get('name', '')
    if not name:
        try:
            name = dp.fetch_public_policy(code).get('name', '')
        except Exception:
            pass
    display_name = name or '名稱暫無法取得'
    basis_label = '除權息年度' if result.get('basis') == 'ex_date' else '股利所屬年度'
    if result.get('notice'):
        st.warning(result['notice'])
    st.markdown(f"[本次股利資料來源]({result['source']})")
    st.markdown(f'### {escape(code)} {escape(display_name)}')
    announced = max((r['announced'] for r in result['rows']),default='')
    st.caption(f"資料來源：{result['source_name']}｜查詢完成時間：{result['retrieved']:%Y-%m-%d %H:%M:%S}（台灣）；最新收錄公告日：{announced or '未提供'}。")
    st.info(f'本次按「{basis_label}」彙整，同年多次配發合計已收錄紀錄。未收錄年度不視為零股利；不同資料來源的年度口徑不混用。')
    st.caption('股票股利以配股面額（元／股）列示，不是現金入帳或市場價值；合計僅為兩類配發額相加。公告政策不代表已發放，最新年度可能尚未公告完整。')
    if not result['rows']:
        st.warning('來源目前沒有這檔股票的股利政策紀錄；可能尚未收錄或代號不適用，不代表歷年皆未配息。')
        return
    known_years = [r['year'] for r in result['rows'] if r['year'] is not None]
    lower = None
    if span != '全部年度' and known_years:
        lower = max(known_years) - (10 if span.startswith('近10') else 5) + 1
        st.caption(f'以最新收錄的{basis_label}向前計算，顯示{lower}年至{max(known_years)}年；期別無法辨識的資料另保留於明細。')
    rows = [r for r in result['rows'] if lower is None or r['year'] is None or r['year'] >= lower]
    annual = dp.annual_summary(rows)
    st.download_button('⬇️ 下載本頁股利明細 CSV', dp.csv_bytes(rows, name=name),
                       f'{code}_歷年股利政策.csv', 'text/csv', key='dividend_csv', use_container_width=True)
    st.markdown(f'#### {escape(code)} {escape(display_name)}｜各年度已收錄股利')
    if annual:
        body = []
        for r in annual:
            body.append(f'<tr><td>{year_label(r["year"])}</td><td>{dp.display(r["cash"])}</td>'
                        f'<td>{dp.display(r["stock"])}</td><td class="dividend-total">{dp.display(r["total"])}</td>'
                        f'<td class="dividend-note">{escape(r["note"])}</td></tr>')
        header='<thead><tr><th scope="col">年度（彙整口徑見上方）</th><th scope="col">現金股利</th><th scope="col">股票股利</th><th scope="col">合計配發額</th><th scope="col">收錄狀態</th></tr></thead>'
        st.markdown('<div class="dividend-scroll" role="region" aria-label="歷年股利年度彙整" tabindex="0"><table class="dividend-table">'+header+'<tbody>'+''.join(body)+'</tbody></table></div>', unsafe_allow_html=True)
    else:
        st.warning('來源未提供可辨識的所屬年度，請查看以下逐筆明細。')
    st.caption('金額單位：元／股。畫面最多顯示小數4位，CSV保留來源精度；「—」表示金額缺漏或期別重疊，未當作0。手機可左右滑動查看欄位。')
    with st.expander(f'📅 {code} {display_name}｜各期配發及除權息明細', expanded=True):
        body=[]
        for r in rows:
            body.append(f'<tr><td>{escape(r["period"])}</td><td>{dp.display(r["cash"])}</td><td>{dp.display(r["stock"])}</td>'
                        f'<td>{r["cash_ex"] or "—"}</td><td>{r["stock_ex"] or "—"}</td><td>{r["payment"] or "—"}</td>'
                        f'<td>{r["base"]}</td><td>{r["announced"] or "—"}</td></tr>')
        header='<thead><tr><th scope="col">來源所屬年／期</th><th scope="col">現金股利</th><th scope="col">股票股利</th><th scope="col">除息日</th><th scope="col">除權日</th><th scope="col">現金發放日</th><th scope="col">分派基準日</th><th scope="col">公告日</th></tr></thead>'
        st.markdown('<div class="dividend-scroll" role="region" aria-label="股利配發明細" tabindex="0"><table class="dividend-table dividend-detail">'+header+'<tbody>'+''.join(body)+'</tbody></table></div>', unsafe_allow_html=True)
    st.caption('僅顯示本次來源實際收錄的歷史，不保證完整；缺少的發放日、分派基準日或公告日以「—」顯示。除權息及發放日期可能異動，請以公司最新公告為準。')
