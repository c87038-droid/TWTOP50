"""Daily-updating financial headlines for the personal TOP50 site."""
from datetime import timedelta
from html import escape
import streamlit as st
import market_data as md
import market_news as mn


@st.cache_data(ttl=900, max_entries=4, show_spinner=False)
def cached_news(calendar_day):
    # calendar_day makes a new Taiwan date bypass yesterday's cache immediately.
    return mn.fetch_news()


@st.fragment(run_every='15m')
def render():
    st.subheader('📰 股市焦點新聞')
    st.caption('台股、大盤法人、產業個股與國際財經｜依媒體發布時間由新到舊排列。')
    st.markdown('''<style>
.news-list{list-style:none;padding:0;margin:14px 0;border:1px solid #c2dcdf;border-radius:12px;overflow:hidden;background:#fff}
.news-row{display:flex;gap:16px;padding:17px 18px;border-bottom:1px solid #d5ebec;align-items:flex-start}
.news-row:last-child{border-bottom:0}.news-row:nth-child(even){background:#edf6f7}
.news-number{min-width:30px;color:#087987;font-size:21px;font-weight:850;line-height:1.5}
.news-content{min-width:0;flex:1}.news-title{font-size:22px;font-weight:750;color:#173842!important;text-decoration:none!important;line-height:1.6;overflow-wrap:anywhere}
.news-title:hover{color:#087987!important;text-decoration:underline!important}.news-meta{color:#49656d;font-size:15px;margin-top:7px;line-height:1.6}
.news-tag{color:#205b69;background:#e0eff1;border-radius:5px;padding:2px 7px;margin-left:8px;white-space:nowrap}
@media(max-width:560px){.news-row{padding:14px 12px;gap:9px}.news-title{font-size:20px}.news-meta{font-size:14px}.news-number{font-size:19px;min-width:25px}}
</style>''', unsafe_allow_html=True)
    st.caption('每天開啟時自動讀取；頁面開著時每15分鐘重新查詢。新聞隨媒體更新，網站關閉或休眠時不在背景持續執行。')
    if st.button('🔄 立即更新新聞', key='news_refresh', use_container_width=True):
        cached_news.clear()
        st.rerun()
    columns=st.columns(2)
    for column,source in zip(columns,mn.SOURCES):
        with column:st.link_button(source['name']+'新聞首頁',source['home'],use_container_width=True)
    at=md.now_tw()
    try:
        with st.spinner('讀取股市新聞…'):
            attempt=cached_news(at.date().isoformat())
    except Exception:
        attempt=dict(items=[],retrieved=at,statuses=[dict(source=s['name'],ok=False,count=0,skipped=0) for s in mn.SOURCES])
    result=attempt
    failed=[s['source'] for s in attempt['statuses'] if not s['ok']]
    if failed:
        st.warning('暫時無法更新：'+'、'.join(failed)+'。可稍後手動更新，或點上方新聞首頁。')
    if result['items']:
        st.session_state['news_last_success']=result
    elif failed:
        previous=st.session_state.get('news_last_success')
        if previous and at-previous['retrieved']<timedelta(days=7):
            result=previous
            st.warning(f"本次未取得可顯示新聞，以下沿用上次成功讀取資料（{previous['retrieved']:%Y-%m-%d %H:%M}），不是本次更新結果。")
    st.caption(f"本次查詢時間：{attempt['retrieved']:%Y-%m-%d %H:%M:%S}（台灣）｜以下資料取得時間：{result['retrieved']:%Y-%m-%d %H:%M:%S}。查詢時間與新聞發布時間不同。")
    with st.expander('新聞來源更新狀態'):
        for status in attempt['statuses']:
            label='成功' if status['ok'] else '未取得資料'
            st.write(f"{status['source']}：{label}，本次可驗證{status['count']}則。")
            if status['skipped']:st.caption(f"略過{status['skipped']}則日期或連結無法驗證的項目。")
    if not result['items']:
        st.info('目前未取得可顯示的新聞，請稍後更新或直接開啟新聞來源網站。')
        return
    newest=max(r['published'] for r in result['items'])
    st.caption(f'最新收錄新聞發布時間：{newest:%Y-%m-%d %H:%M}（台灣）。RSS僅提供各媒體近期部分新聞，並非完整歷史新聞庫。')
    if at-newest>timedelta(hours=24):
        st.warning('最新收錄新聞已超過24小時，請注意資料日期；媒體可能尚無新稿或來源尚未更新。')
    elif newest.date()<at.date():
        st.info('目前尚未收錄今日新聞，以下保留原發布日期，供查看最近市場消息。')
    a,b,c=st.columns(3)
    window=a.selectbox('新聞期間',['近3日','今日','近7日'],key='news_window')
    source=b.selectbox('新聞來源',['全部來源']+[s['name'] for s in mn.SOURCES],key='news_source')
    category=c.selectbox('新聞主題',['全部主題']+list(mn.TOPICS),key='news_topic')
    query=st.text_input('搜尋新聞標題',placeholder='例如台積電、外資、股利、AI',key='news_query')
    count=st.selectbox('最多顯示則數',[20,10,30],key='news_count')
    days={'今日':1,'近3日':3,'近7日':7}[window]
    filtered=mn.filter_news(result['items'],at,days=days,source=source,category=category,query=query)
    visible=filtered[:count]
    st.caption(f'符合條件{len(filtered)}則，顯示{len(visible)}則；主題依標題關鍵字分類，未進行人工重要性評選。')
    if not visible:
        st.info('目前收錄新聞中沒有符合條件的項目，可改選近3日／近7日，或清除搜尋條件。')
        return
    rows=[]
    for i,row in enumerate(visible,1):
        rows.append(f'<li class="news-row"><span class="news-number">{i:02d}</span><div class="news-content">'
                    f'<a class="news-title" href="{escape(row["url"],quote=True)}" target="_blank" rel="noopener noreferrer">{escape(row["title"])}</a>'
                    f'<div class="news-meta">{row["published"]:%Y-%m-%d %H:%M} · {escape(row["source"])}'
                    f'<span class="news-tag">{escape(row["topic"])}</span></div></div></li>')
    st.markdown('<ol class="news-list" aria-label="股市焦點新聞">'+''.join(rows)+'</ol>',unsafe_allow_html=True)
    st.caption('點標題另開原文閱讀。新聞標題及文章權利屬各媒體，本頁提供標題、來源、發布時間與原文連結；內容請以原文及公司公告為準。')
