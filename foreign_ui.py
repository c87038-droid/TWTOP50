"""Single-date and interval foreign net-buy rankings."""
from datetime import date, timedelta
from html import escape
import streamlit as st
import market_data as md
import institutional_rank as ir
import foreign_rank as fr


@st.cache_data(ttl=900,max_entries=128,show_spinner=False)
def cached_day(day):
    return fr.project_snapshot(ir.fetch_snapshot(day,latest=False))


@st.cache_data(ttl=900,max_entries=2,show_spinner=False)
def cached_latest(today):
    return fr.project_snapshot(ir.fetch_snapshot(today,latest=True))


@st.cache_data(ttl=900,max_entries=36,show_spinner=False)
def cached_month(month, calendar_day):
    return fr.fetch_month_days(month)


def render():
    st.subheader('🌏 外資買超前20名')
    st.caption('上市＋上櫃普通股合併排名｜不限市值前50大｜採官方「外資及陸資（不含外資自營商）」淨買超股數。')
    st.caption('單日依當日外資淨買超排序；區間先將每一交易日買超與賣超相抵加總，再取淨買超前20名。不是連續買超條件。')
    today=md.now_tw().date()
    mode=st.radio('查詢方式',['單日','日期區間'],horizontal=True,key='foreign_mode')
    latest=st.checkbox('使用最近已公布交易日',value=False,key='foreign_latest') if mode=='單日' else False
    with st.form('foreign_query_form'):
        if mode=='單日':
            selected=st.date_input('查詢日期',value=today,min_value=date(2007,4,20),max_value=today,
                                   disabled=latest,key='foreign_selected_day')
            start=end=today if latest else selected
        else:
            a,b=st.columns(2)
            start=a.date_input('起始日期（含）',value=today-timedelta(days=7),min_value=date(2007,4,20),max_value=today,key='foreign_start')
            end=b.date_input('截止日期（含）',value=today,min_value=date(2007,4,20),max_value=today,key='foreign_end')
            st.caption('依官方已完成收盤的交易日加總，休市日不計。區間越長，首次讀取時間越長；缺少任一應有交易日日報時，暫不產生排行。')
        a,b=st.columns(2)
        query=a.form_submit_button('🔍 查詢外資買超前20名',use_container_width=True)
        refresh=b.form_submit_button('🔄 更新官方資料',use_container_width=True)
    st.markdown('[證交所三大法人日報](https://www.twse.com.tw/zh/trading/foreign/t86.html)　｜　[櫃買中心法人明細](https://www.tpex.org.tw/zh-tw/mainboard/trading/major-institutional/detail/day.html)')
    if query or refresh:
        st.session_state.pop('foreign_result',None)
        st.session_state.pop('foreign_request',None)
        try:
            fr.validate_interval(start,end)
        except ir.RankingError as exc:
            st.error(str(exc));return
        if refresh:
            cached_day.clear();cached_latest.clear();cached_month.clear()
        progress=None
        try:
            with st.spinner('讀取外資日報並計算排名…'):
                if mode=='單日':
                    snapshot=cached_latest(today) if latest else cached_day(selected)
                    result=fr.aggregate_foreign([snapshot],[snapshot['day']])
                    result.update(requested_start=start,requested_end=end)
                else:
                    progress=st.progress(0,text='核對官方交易日…')
                    def on_day(done,total,day):
                        progress.progress(done/total,text=f'已讀取 {done}/{total} 個交易日：{day}')
                    result=fr.fetch_range(start,end,day_fetcher=cached_day,
                                         month_fetcher=lambda m:cached_month(m,today.isoformat()),progress=on_day)
            st.session_state['foreign_result']=result
            st.session_state['foreign_request']=dict(mode=mode,latest=latest)
        except ir.RankingError as exc:
            st.error(str(exc))
            st.info('請稍後按「更新官方資料」，或改查已公布日報的日期。')
            return
        except Exception:
            st.error('官方日報尚未齊備或暫時無法讀取，請稍後更新或調整查詢日期。')
            return
        finally:
            if progress is not None:progress.empty()
    result=st.session_state.get('foreign_result')
    request=st.session_state.get('foreign_request')
    if not result or request!={'mode':mode,'latest':latest}:
        st.info('請選擇日期或日期區間，再按「查詢外資買超前20名」。')
        return
    days=result['days'];rows=result['rows']
    if mode=='單日' and latest and days[-1]!=today:
        st.info(f'目前使用最近已取得的共同交易日 {days[-1]}，與今天日期不同；可能休市或今日法人日報尚未齊備。')
    a,b,c=st.columns(3)
    a.metric('實際首交易日',days[0].isoformat())
    b.metric('實際末交易日',days[-1].isoformat())
    c.metric('加總交易日',f'{len(days)} 日')
    st.caption(f"查詢範圍：{result['requested_start']} ～ {result['requested_end']}（含起迄日）｜查詢完成：{result['retrieved']:%Y-%m-%d %H:%M:%S}（台灣）。本頁為盤後資料，非盤中即時買賣超。")
    if mode=='日期區間' and result['requested_end']==today and days[-1]<today:
        st.info(f'目前尚未收錄今日官方收盤資料，這次實際加總截至 {days[-1]}；交易日清單可在下方查看。')
    with st.expander('實際加總日期與官方資料來源'):
        st.write('、'.join(d.isoformat() for d in days))
        for day in days:
            links=[f"[{s['market']}日報]({s['url']})" for s in result['sources'] if s['day']==day]
            st.markdown(f"{day}："+'　｜　'.join(links))
    search=st.text_input('在本榜前20名中搜尋',placeholder='股票代號或名稱',key='foreign_search').strip().casefold()
    visible=[r for r in rows if not search or search in (r['code']+r['name']).casefold()]
    st.download_button('⬇️ 下載完整外資買超前20名 CSV',fr.csv_bytes(result),
                       f"外資買超前20名_{result['requested_start']}_{result['requested_end']}.csv",'text/csv',
                       key='foreign_csv',use_container_width=True)
    st.caption('單位：張（1張＝1,000股）；搜尋不改變原排名及CSV內容。不足20檔時依實際符合數量顯示。')
    if not rows:
        st.info('此日期／區間沒有淨買超大於0的普通股，不以零買賣超股票補足20名。');return
    if not visible:
        st.info('本榜前20名中沒有符合搜尋文字的股票。');return
    label='外資買超（張）' if mode=='單日' else '累計外資買超（張）'
    body=[]
    for r in visible:
        body.append(f'<tr class="inst-row"><td class="inst-rank">{r["rank"]:02d}</td>'
                    f'<td class="inst-name"><span class="inst-code">{escape(r["code"])}</span>{escape(r["name"])}</td>'
                    f'<td>{escape(r["market"])}</td><td class="inst-total inst-buy">{ir.lots(r["foreign"])}</td>'
                    f'<td>{r["reported_days"]}／{len(days)}</td></tr>')
    header='<thead><tr><th scope="col">排名</th><th scope="col">股票代號／名稱</th><th scope="col">市場</th><th scope="col">'+label+'</th><th scope="col">有資料日數</th></tr></thead>'
    st.markdown('<div class="inst-table-wrap" role="region" aria-label="外資買超前20名" tabindex="0"><table class="inst-table">'+header+'<tbody>'+''.join(body)+'</tbody></table></div>',unsafe_allow_html=True)
    st.caption('有資料日數為該股在各交易日日報出現的日數；停牌、新掛牌或市場轉換可能不足區間日數。手機可左右滑動查看完整欄位。')
