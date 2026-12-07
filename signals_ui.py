"""Screening and research pages; explicit user-triggered data requests."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta
import csv
import io
import pandas as pd
import streamlit as st
import market_data as md
import stock_signals as ss

@st.cache_data(ttl=1800, show_spinner=False)
def daily(symbol, cutoff):
    return ss.fetch_bars(symbol,cutoff)

@st.cache_data(ttl=900, show_spinner=False)
def report(market, day):
    return ss.fetch_institutions(market,day)

@st.cache_data(ttl=600, show_spinner=False)
def universe():
    return md.fetch_official()

def cutoff_for(row, official):
    d = official['listed_date' if row['market']=='上市' else 'otc_date']
    today = md.now_tw().date()
    # Today's Yahoo daily bar may still be provisional before official EOD publication.
    if d >= today and md.now_tw().hour < 16:
        d = today-timedelta(days=1)
    return d

def download(label, records, name, key):
    frame = pd.DataFrame(records)
    st.download_button(label,frame.to_csv(index=False).encode('utf-8-sig'),name,'text/csv',key=key)

def render(page, state):
    st.subheader('🔎 強勢股篩選' if page=='強勢股篩選' else '📊 買賣訊號回測')
    st.caption('R27 · 日線研究工具｜範圍：目前正式收盤市值前50名（上市＋上櫃）')
    with st.expander('計算規則與資料來源', expanded=False):
        st.write('多頭排列：MA5 > MA20 > MA60 > MA120 > MA240。突破季線／年線：前日收盤≤前日MA60／240，當日收盤>當日MA60／240。量比＝當日成交股數÷前20交易日平均成交股數（不含當日）。')
        st.write('法人連買：選定法人最近N個股票交易日每日淨買超>0股。任何一天缺漏均列為資料不足。法人條件僅供當日篩選，不使用今日法人資料回填歷史回測。')
        st.write('日K：Yahoo Finance，使用來源拆股調整後的歷史價格，不含現金股利；日K須達官方收盤截止日，否則列為過期。16:00前保守排除當日。資料源修訂及公司行動可能造成歷史差異。')
        st.write('回測：收盤訊號→下一筆交易日開盤；買進以整股數模擬，未模擬漲跌停排隊、流動性與零股撮合。收盤跌破指定均線賣出；手續費雙邊、賣出交易稅及雙邊滑價均計入。期末持股按收盤估值，不強制平倉。')
        st.write('目前TOP50是事後選定範圍，個股回測具有存活者偏差，不能視為歷史TOP50策略績效；結果為條件模擬，不代表未來報酬。')
    official = state.get('last_official')
    if official is None:
        try:
            with st.spinner('讀取官方收盤名單…'):
                official = universe()
        except Exception as exc:
            st.error('名單讀取失敗：'+str(exc)[:200])
            return
    rows = official['records'][:50]
    st.caption(f"名單日期：上市 {official['listed_date']}／上櫃 {official['otc_date']}。查詢時間：{md.now_tw():%Y-%m-%d %H:%M}（台灣）")
    ratio = st.number_input('放量門檻（前20日均量的倍數）',min_value=1.0,max_value=10.0,value=1.5,step=.1,key='sig_ratio')
    choices = list(ss.LABELS) if page=='強勢股篩選' else ['bull','break60','break240','volume']
    selected = st.multiselect('篩選／買進條件',choices,default=['bull','volume'],format_func=lambda k:ss.LABELS[k],key='sig_conditions_'+page)
    mode = st.radio('條件組合',['全部符合','任一符合'],horizontal=True,key='sig_mode_'+page)
    if not selected:
        st.info('請至少選一個條件。')
        return
    if page=='強勢股篩選':
        screening(rows,official,ratio,selected,mode)
    else:
        testing(rows,official,ratio,selected,mode)

def screening(rows,official,ratio,selected,mode):
    kind = st.selectbox('法人類別',['total','foreign','trust','dealer'],format_func=lambda k:dict(total='三大法人合計',foreign='外資及陸資（不含外資自營商）',trust='投信',dealer='自營商合計')[k])
    n = st.number_input('法人連續買超交易日數',2,10,3)
    uploaded = st.file_uploader('選用：匯入法人CSV（自動來源無法使用時）',type=['csv'])
    template = 'date,market,code,foreign,trust,dealer,total\n'
    st.download_button('下載法人CSV欄位範本',template.encode('utf-8-sig'),'institution_template.csv','text/csv')
    st.caption('CSV日期為YYYY-MM-DD，數值單位為股；foreign不含外資自營商，dealer含自行買賣及避險。需填實際交易資料，不提供示範行情。')
    if st.button('執行強勢股篩選',type='primary'):
        reports, errors, results, histories = {}, [], [], {}
        if uploaded:
            try: reports = ss.read_institution_csv(uploaded.getvalue())
            except Exception as exc:
                st.error('CSV格式錯誤：'+str(exc)); return
        progress = st.progress(0,text='讀取50檔已收盤日K…')
        with ThreadPoolExecutor(max_workers=4) as pool:
            tasks = {pool.submit(daily,md.symbol_for(r),cutoff_for(r,official)):r for r in rows}
            for done, fut in enumerate(as_completed(tasks),1):
                r=tasks[fut]
                try:
                    bars=fut.result()
                    histories[r['code']]=bars
                except Exception as exc: errors.append(r['code']+' '+str(exc)[:160])
                progress.progress(done/len(rows),text=f'已檢查 {done}/{len(rows)} 檔')
        needed=set()
        if 'institution' in selected:
            for r in rows:
                bars=histories.get(r['code'],[])
                if bars:
                    needed.update((r['market'],b['day']) for b in bars[-n:])
            progress.progress(0,text='讀取官方法人日報…')
            with ThreadPoolExecutor(max_workers=3) as pool:
                tasks={pool.submit(report,m,d):(m,d) for m,d in needed if (m,d) not in reports}
                for done,fut in enumerate(as_completed(tasks),1):
                    key=tasks[fut]
                    try: reports[key]=fut.result()
                    except Exception as exc: errors.append(f'{key[0]} {key[1]} 法人：{str(exc)[:120]}')
                    progress.progress(done/max(len(tasks),1),text='讀取官方法人日報…')
        for r in rows:
            bars=histories.get(r['code'])
            f=ss.features(bars,ratio)[-1] if bars else {}
            latest = bars[-1]['day'] if bars else None
            # Calendar may end on a weekend; official cutoffs may precede today.
            expected=official['listed_date' if r['market']=='上市' else 'otc_date']
            if expected>cutoff_for(r,official):
                expected=None  # Today's deliberately excluded bar: allow prior date, label it.
            stale = latest is None or (expected is not None and latest!=expected) or (expected is None and (cutoff_for(r,official)-latest).days>7)
            f['institution']=ss.institutional_signal(reports,r['market'],r['code'],[b['day'] for b in bars] if bars else [],n,kind) if 'institution' in selected else None
            if stale:
                for k in ss.LABELS:f[k]=None
            result={'代號':r['code'],'名稱':r['name'],'市場':r['market'],'訊號日期':str(latest or '—'),'收盤價':f.get('close'),'量比':round(f['volume_ratio'],2) if f.get('volume_ratio') is not None else None,'狀態':'日K缺漏／過期' if stale else ('條件資料不足' if any(f.get(k) is None for k in selected) else '可判讀'),'符合':ss.match(f,selected,mode)}
            result.update({ss.LABELS[k]:('✓' if f.get(k) is True else '—' if f.get(k) is None else '否') for k in ss.LABELS})
            results.append(result)
        st.session_state['sig_result']={'rows':results,'errors':errors,'parameters':str(([ss.LABELS[k] for k in selected],mode,ratio,kind,n)), 'at':str(md.now_tw())}
        progress.empty()
    saved=st.session_state.get('sig_result')
    if saved:
        st.caption('上次執行：'+saved['at']+'；參數：'+saved['parameters']+'。調整條件後請重新執行。')
        allrows=saved['rows']; hits=[r for r in allrows if r['符合']]
        st.metric('符合條件',f'{len(hits)} / {len(allrows)}')
        st.dataframe(pd.DataFrame(hits),use_container_width=True,hide_index=True)
        with st.expander('完整50檔判讀與資料缺漏'):
            st.dataframe(pd.DataFrame(allrows),use_container_width=True,hide_index=True)
            for error in saved['errors']:st.caption(error)
        download('下載完整篩選結果',allrows,'台股強勢篩選.csv','screen_csv')

def testing(rows,official,ratio,selected,mode):
    r=st.selectbox('回測股票',rows,format_func=lambda r:r['code']+' '+r['name'])
    cutoff=cutoff_for(r,official)
    cols=st.columns(2)
    start=cols[0].date_input('開始日期',cutoff-timedelta(days=365),key='bt_start')
    end=cols[1].date_input('結束日期',cutoff,max_value=cutoff,key='bt_end')
    sell=st.selectbox('賣出條件：收盤跌破均線',[20,60,240],format_func=lambda n:f'MA{n}')
    cols=st.columns(2)
    cash=cols[0].number_input('初始資金（元）',min_value=10000,value=1000000,step=10000)
    fee=cols[1].number_input('單邊手續費（%）',0.,5.,.1425,.01,format='%.4f')
    cols=st.columns(2)
    tax=cols[0].number_input('賣出交易稅（%）',0.,5.,.3,.01)
    slip=cols[1].number_input('單邊滑價（%）',0.,5.,.05,.01)
    st.caption('預設費率為模擬假設，可依實際券商調整。回測不含現金股利、借貸成本與最低手續費；未模擬漲跌停無法成交。')
    if st.button('執行訊號回測',type='primary'):
        try:
            with st.spinner('讀取歷史日K並計算…'):
                bars=daily(md.symbol_for(r),cutoff)
                if bars[-1]['day'] < end-timedelta(days=7):
                    raise ValueError('日K明顯過期，請先確認資料來源')
                first=next((i for i,b in enumerate(bars) if b['day']>=start),len(bars))
                warmup=max([240 if k in ('bull','break240') else 60 if k=='break60' else 20 for k in selected])
                if first<warmup:raise ValueError(f'開始日前至少需要{warmup}筆暖身日K，請縮短回測期間')
                result=ss.backtest(bars,start,end,selected,sell,ratio,float(cash),fee/100,tax/100,slip/100,mode)
            st.session_state['bt_result']=(result,f"{r['code']} {r['name']}｜{start}～{end}｜{[ss.LABELS[k] for k in selected]} {mode}｜跌破MA{sell}賣出｜量比{ratio}｜費{fee}% 稅{tax}% 滑價{slip}%｜本金{cash}")
        except Exception as exc:st.error('無法完成回測：'+str(exc))
    saved=st.session_state.get('bt_result')
    if saved:
        result,description=saved
        st.caption('上次執行參數：'+description+'。調整後請重新執行。')
        cols=st.columns(3)
        cols[0].metric('總報酬（含未實現）',f"{result['return_pct']:.2f}%")
        cols[1].metric('最大回撤',f"{result['drawdown_pct']:.2f}%")
        cols[2].metric('已平倉交易／勝率',f"{len(result['trades'])}筆／"+(f"{result['win_pct']:.1f}%" if result['win_pct'] is not None else '—'))
        frame=pd.DataFrame(result['equity']).set_index('日期')
        st.line_chart(frame)
        st.caption(f"實際計算區間：{result['equity'][0]['日期']}～{result['equity'][-1]['日期']}；交易單位：整股。")
        if result['open_position']:st.info(f"期末仍持有 {result['open_position']['qty']} 股；未計入已平倉勝率，權益含其收盤市值。")
        if result['pending']:st.caption('期末尚有未成交訊號，不會用期末收盤價假裝成交。')
        if result['trades']:
            st.dataframe(pd.DataFrame(result['trades']),use_container_width=True,hide_index=True)
            download('下載交易明細',result['trades'],'訊號回測交易.csv','bt_trades')
        else:st.info('所選條件與期間沒有已平倉交易。')
        download('下載每日權益',result['equity'],'訊號回測權益.csv','bt_equity')
