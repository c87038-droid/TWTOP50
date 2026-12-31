"""台股市值前 50 大手機網頁。部署：Streamlit Community Cloud，入口 app.py。"""
from __future__ import annotations

from datetime import datetime
from html import escape
import threading
import time
import hashlib
import os
from concurrent.futures import ThreadPoolExecutor

import streamlit as st

import market_data as md

st.set_page_config(
    page_title="台股市值前50大｜手機排行榜",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# 雙檔版本驗證：即使 GitHub 只更新 app.py，仍能顯示可理解的錯誤，而非 ImportError。
WEB_BUILD = "20270101-R57-FUND-PLATFORM-GOLD"
EXPECTED_DATA_BUILD = "20261110-R22-MOBILE-FAST"
REQUIRED = (
    "TOP", "CANDIDATES", "HistoryStore", "MisClient", "apply_mis", "csv_bytes",
    "dec_str", "enrich", "fetch_official", "fetch_pe_snapshot", "attach_pe",
    "is_after_close", "is_session", "now_tw",
    "fetch_official_index", "fetch_live_index", "resolve_index", "quote_quality", "index_quality", "fetch_backup_intraday", "apply_backup_quotes", "retain_verified_quotes", "fetch_licensed_snapshots", "merge_licensed_quotes",
)
missing = [name for name in REQUIRED if not hasattr(md, name)]
if not missing and getattr(md, "DATA_BUILD", None) != EXPECTED_DATA_BUILD:
    st.error("資料核心版本不符，請同步上傳 R27 更新包的全部程式檔。")
    st.info("請將 R27 ZIP 中的五個 Python 檔與 requirements.txt 一起上傳到 GitHub 根目錄並 Commit changes。")
    st.stop()
if missing:
    st.error("GitHub 上的 app.py 與 market_data.py 不是同一個版本，網站暫時無法啟動。")
    st.markdown("**修復方法：**請把修正版的 `app.py` 和 `market_data.py` 兩個檔案一起覆蓋到 GitHub 資料庫的最外層，再按 `Commit changes`。")
    st.code("market_data.py 缺少：" + ", ".join(missing), language="text")
    st.stop()

(TOP, CANDIDATES, HistoryStore, MisClient, apply_mis, csv_bytes,
 dec_str, enrich, fetch_official, fetch_pe_snapshot, attach_pe,
 is_after_close, is_session, now_tw,
 fetch_official_index, fetch_live_index, resolve_index, quote_quality, index_quality, fetch_backup_intraday, apply_backup_quotes, retain_verified_quotes, fetch_licensed_snapshots, merge_licensed_quotes) = tuple(getattr(md, name) for name in REQUIRED)

st.markdown("""
<style>


/* R35: Real navigation buttons, scoped to the main menu. */
.st-key-main_navigation {padding:18px;margin:16px 0 10px;background:#FFFFFF;border:1px solid #D5EBEC;border-radius:12px}
.st-key-main_navigation h3 {color:#087987 !important;font-size:23px !important;border-left:4px solid #C7A56A;padding-left:10px}
.st-key-main_navigation [data-testid="stCaptionContainer"] p {color:#49656D !important}
.st-key-main_navigation [data-testid="stHorizontalBlock"] {display:grid !important;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px !important}
.st-key-main_navigation [data-testid="stColumn"] {width:auto !important;min-width:0 !important}
.st-key-main_navigation [data-testid="stButton"] button {
    width:100%;min-height:82px;padding:14px 12px;
    border:1px solid #8BBBC3 !important;border-radius:12px;
    background:linear-gradient(180deg,#FFFFFF,#E0F0F2);color:#205B69;
    box-shadow:0 3px 0 #8AB2B9,0 6px 12px #17384219,inset 0 1px 0 #FFFFFF;
    transition:transform .12s,box-shadow .12s,background .12s;
}
.st-key-main_navigation [data-testid="stButton"] button p {font-size:18px !important;font-weight:800 !important;line-height:1.45;white-space:normal;color:inherit !important}
.st-key-main_navigation [data-testid="stButton"] button:hover {transform:translateY(-2px);background:#E7F5F6;border-color:#69B5C3 !important;box-shadow:0 4px 0 #8AB2B9,0 7px 13px #17384224}
.st-key-main_navigation [data-testid="stButton"] button[kind="primary"] {background:linear-gradient(180deg,#087987,#166677);color:#FFFFFF;border-color:#D5B777 !important;box-shadow:0 4px 0 #14535E,0 7px 13px #17384224,inset 0 -2px 0 #D5B777,inset 0 1px 0 #FFFFFF65}
.st-key-main_navigation [data-testid="stButton"] button[kind="primary"]:hover {background:#166677;color:#FFFFFF}
.st-key-main_navigation [data-testid="stButton"] button:active {transform:translateY(3px);box-shadow:0 1px 0 #537D85,inset 0 2px 5px #17384225}
.st-key-main_navigation [data-testid="stButton"] button:focus-visible {outline:3px solid #E0A000;outline-offset:4px}
@media(max-width:980px){.st-key-main_navigation [data-testid="stHorizontalBlock"] {grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:560px){
 .st-key-main_navigation {padding:14px 10px 18px}
 .st-key-main_navigation [data-testid="stHorizontalBlock"] {gap:12px 8px !important}
 .st-key-main_navigation [data-testid="stButton"] button {min-height:86px;padding:10px 7px}
 .st-key-main_navigation [data-testid="stButton"] button p {font-size:16px !important}
}

.stApp {background:#F4F9FA}
[data-testid="stHeader"] {background:#F4F9FA}
.stApp h1,.stApp h2,.stApp h3 {color:#173842}
.stApp [data-testid="stCaptionContainer"] p {color:#49656D}
.stApp [data-testid="stMarkdownContainer"] a {color:#205B69}
.stApp [data-testid="stButton"]:not(.st-key-main_navigation *) button[kind="secondary"]:not(:disabled),
.stApp [data-testid="stDownloadButton"] button:not(:disabled) {background:linear-gradient(180deg,#FFFFFF,#E0F0F2);border-color:#8BBBC3;color:#205B69}
.stApp [data-testid="stButton"]:not(.st-key-main_navigation *) button[kind="secondary"]:not(:disabled):hover,
.stApp [data-testid="stDownloadButton"] button:not(:disabled):hover {background:#E0F0F2;border-color:#69B5C3;color:#173842}
.stApp [data-testid="stMetricValue"] {color:#173842}


/* R40 institutional ranking table */
.inst-table-wrap{overflow-x:auto;margin:14px 0;border:1px solid #D5EBEC;border-radius:10px;background:#fff}
.inst-table{width:100%;min-width:860px;border-collapse:collapse;font-size:20px;color:#173842}
.inst-table th{background:#087987;color:#fff;font-size:18px;font-weight:750;padding:13px 14px;text-align:right;white-space:nowrap}
.inst-table td{padding:12px 14px;border-bottom:1px solid #DCECEE;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.inst-table tbody tr:nth-child(even){background:#F4FAFB}.inst-table tbody tr:hover{background:#EEF7F8}
.inst-table tbody tr:last-child td{border-bottom:0}
.inst-table th:first-child,.inst-table td:first-child{text-align:center;width:56px;color:inherit}
.inst-table th:nth-child(2),.inst-table td:nth-child(2){text-align:left}
.inst-table .inst-rank{font-weight:800;color:#205B69}.inst-table .inst-name{font-size:22px;font-weight:800}
.inst-code{display:inline-block;min-width:54px;margin-right:10px;color:#205B69;font-size:19px}
.inst-table .inst-total{font-weight:850;font-size:22px}.inst-table .inst-buy{color:#c61919}.inst-table .inst-sell{color:#006b3c}
@media(max-width:560px){.inst-table{min-width:760px;font-size:18px}.inst-table th{font-size:16px;padding:11px 10px}.inst-table td{padding:11px 10px}.inst-table .inst-name,.inst-table .inst-total{font-size:20px}.inst-code{font-size:18px;min-width:44px;margin-right:6px}}

/* R42 dividend history */
.dividend-scroll{overflow-x:auto;margin:14px 0;border:1px solid #D5EBEC;border-radius:10px;background:#fff}
.dividend-table{border-collapse:collapse;width:100%;min-width:790px;font-size:21px;color:#173842}
.dividend-table th{background:#087987;color:#fff;font-size:18px;padding:14px;text-align:right;white-space:nowrap}
.dividend-table td{padding:13px 14px;text-align:right;border-bottom:1px solid #DCECEE;white-space:nowrap;font-variant-numeric:tabular-nums}
.dividend-table th:first-child,.dividend-table td:first-child{text-align:left;font-weight:750}
.dividend-table tr:nth-child(even){background:#F4FAFB}.dividend-table .dividend-total{color:#205B69;font-weight:850}
.dividend-table .dividend-note{font-size:16px;text-align:left;white-space:normal;min-width:210px}
.dividend-detail{font-size:18px;min-width:1120px}
@media(max-width:560px){.dividend-table{font-size:19px}.dividend-table th{font-size:16px}.dividend-table td{padding:11px}}

#MainMenu, footer {visibility:hidden}
.block-container {max-width: 1500px; padding-top: calc(5rem + env(safe-area-inset-top, 0px)) !important; padding-bottom: 3rem}
h1,h2,h3 {font-family:system-ui,'Microsoft JhengHei',sans-serif}
.board-title {font-size:clamp(25px,3vw,36px);font-weight:850;color:#FFFFFF;letter-spacing:-.6px;background:linear-gradient(110deg,#087987,#238E9C);padding:17px 20px;border-radius:16px;border-bottom:3px solid #D5B777}
.board-subtitle {color:#49656D;font-size:14px;margin-top:3px}
.summarybar {display:flex;gap:10px;flex-wrap:wrap;margin:12px 0}
.summarybox {flex:1;min-width:135px;border:1px solid #DCECEE;background:#ffffff;border-radius:13px;padding:12px}
.summarybox .metric-label {display:block;color:#49656D;font-size:13px;margin-bottom:5px}
.summarybox .metric-value {font-weight:800;font-size:21px;color:#173842}
.index-card {padding:16px 20px;margin:14px 0 12px;border-radius:16px;background:linear-gradient(145deg,#D7F4F7,#B8E4EB);color:#083E57;border:2px solid #69B5C3;border-top:4px solid #C7A56A;box-shadow:0 3px 9px #18576620}
.index-title {font-size:15px;font-weight:700;letter-spacing:.4px;color:#124D61}
.index-main {display:flex;flex-wrap:wrap;align-items:baseline;gap:12px;margin-top:4px}
.index-level {font-size:clamp(32px,6.3vw,48px);line-height:1.25;font-weight:850;white-space:nowrap;letter-spacing:-.8px;font-variant-numeric:tabular-nums}
.index-move {font-size:clamp(18px,3.6vw,24px);line-height:1.4;font-weight:800;white-space:nowrap;font-variant-numeric:tabular-nums}
.index-up {color:#D60000}.index-down {color:#006B3C}.index-flat {color:#124D61}
.index-note {font-size:12px;color:#124D61;margin-top:8px;line-height:1.6}
@media(max-width:560px){.index-card{padding:14px 12px}.index-main{gap:6px 13px}.index-level{font-size:34px}.index-move{font-size:20px}}

.board-note {color:#49656D;font-size:13px;margin:8px 0 13px;line-height:1.65}
.stock-list {display:flex;flex-direction:column;gap:7px}
.stock-row {display:grid;grid-template-columns:42px minmax(125px,1.1fr) minmax(115px,.82fr) minmax(105px,.80fr) minmax(153px,1fr) minmax(90px,.72fr) minmax(250px,1.9fr) minmax(165px,1.25fr);gap:10px;align-items:center;background:#fff;border:1px solid #D5EBEC;border-left:5px solid #44B5BF;border-radius:12px;padding:11px 9px;box-shadow:0 1px 3px #08798710;font-size:14px;color:#173842}
.stock-head {font-size:12px;font-weight:700;color:#FFFFFF;background:#087987;border-left-color:#C7A56A;box-shadow:none}
.stock-row .rank {font-size:19px;font-weight:800;text-align:center;color:#205B69}
.stock-row .identity-line {display:flex;align-items:center;gap:7px;flex-wrap:wrap}
.stock-row .stock-code {font-size:15px;line-height:1.3;font-weight:850;color:#205B69;background:#E6F6F7;border:1px solid #8BBBC3;padding:3px 7px;border-radius:7px;white-space:nowrap;font-variant-numeric:tabular-nums}
.stock-row .stock-market {font-size:12px;color:#49656D;margin-top:4px}
.stock-row .stock-name {font-size:17px;font-weight:780;line-height:1.3;color:#173842}
.stock-row .price-value {font-size:20px;font-weight:850;white-space:nowrap}
.stock-row .change {font-size:13px;white-space:nowrap;margin-top:3px}
.stock-row .pe-inline {font-size:13px;color:#49656D;font-weight:600;margin-top:4px;white-space:nowrap}
.stock-row .pe-inline strong {font-size:16px;color:#205B69;font-weight:850}
.stock-row .cap {font-weight:700;white-space:nowrap}
.stock-row .cap-label {font-size:12px;color:#49656D;margin-top:3px}
.stock-row .ma {font-size:12px;line-height:1.85;display:flex;gap:10px;flex-wrap:wrap}
.stock-row .ma strong {font-size:13px;color:#205B69}
.stock-row .info {font-size:11px;color:#49656D;line-height:1.5}
.stock-row .flag {font-size:12px;font-weight:750;line-height:1.5}
.stock-row .warn {font-size:12px;font-weight:800;line-height:1.45}
.stock-row.limit-up {background:#D60000;border-left-color:#8C0000;border-color:#B50000}
.stock-row.limit-down {background:#e4f7eb;border-left-color:#159768}
.stock-row.ma-half:not(.limit-up):not(.limit-down) {background:#fff6d7;border-left-color:#d99a10}
.stock-row.ma-year:not(.limit-up):not(.limit-down) {background:#f4eaff;border-left-color:#865bc7}
.stock-row.ma-both:not(.limit-up):not(.limit-down) {background:#ffe0cf;border-left-color:#d8682b}
.stock-row .up {color:#c5293f}.stock-row .down{color:#068157}
.stock-row .warn {color:#935419}
.stock-row.ma-year .warn {color:#6940a6}
.stock-row.ma-both .warn {color:#983d1a}
.stock-row .plain {color:#49656D}
@media(max-width:1040px) {
.stock-head {display:none}
.stock-row {grid-template-columns:37px minmax(125px,1.25fr) minmax(90px,.9fr) minmax(100px,.9fr);grid-template-areas:"rank identity price cap" "rank flags flags pe" "ma ma ma ma" "quote quote quote quote";column-gap:9px;row-gap:4px}
.stock-row .rank{grid-area:rank}.stock-row .identity{grid-area:identity}.stock-row .price{grid-area:price}.stock-row .cap{grid-area:cap}
.stock-row .flags{grid-area:flags}.stock-row .pe-inline{grid-area:pe}.stock-row .ma{grid-area:ma}.stock-row .info{grid-area:quote}
.stock-row .ma {display:flex;gap:12px;flex-wrap:wrap;padding-top:5px;border-top:1px solid #D5EBEC;margin-top:4px}
.stock-row .flags{display:flex;gap:10px;flex-wrap:wrap}
.stock-row .pe-inline{font-size:11px;letter-spacing:-.2px}
.stock-row .pe-inline strong{font-size:13px}
}
@media(max-width:560px) {
.block-container {padding-left:11px;padding-right:11px}
.stock-row {grid-template-columns:30px minmax(80px,1fr) 95px;grid-template-areas:"rank identity price" "rank identity cap" "flags flags pe" "ma ma ma" "quote quote quote";padding:10px 8px;gap:5px}
.stock-row .rank{font-size:17px}.stock-row .stock-name {font-size:16px}
.stock-row .stock-code{font-size:15px;padding:3px 6px}
.stock-row .identity-line{gap:5px}
.stock-row .price-value{font-size:20px}.stock-row .price,.stock-row .cap{text-align:right}
.stock-row .cap{font-size:12px}.stock-row .cap-label{display:inline;margin-left:5px}
.stock-row .ma{font-size:12px;gap:8px;justify-content:space-between}
.stock-row .info{font-size:11px}
.summarybox {min-width:105px;padding:9px}.summarybox .metric-value{font-size:17px}
}

/* R9 大字體：保留 R8 行情、排名、本益比、均線演算法；以 CSS 改善閱讀性。 */
.board-title {font-size:clamp(30px,3.3vw,43px);line-height:1.25}
.board-subtitle {font-size:16px;line-height:1.65}
.summarybox .metric-label {font-size:15px}
.summarybox .metric-value {font-size:24px}
.index-title {font-size:18px}
.index-level {font-size:clamp(38px,6.4vw,57px)}
.index-move {font-size:clamp(21px,3.8vw,30px)}
.index-note {font-size:14px;line-height:1.65}
.board-note {font-size:15px;line-height:1.7}
.stock-row {font-size:16px;line-height:1.55;min-width:0;padding:14px 12px;row-gap:10px}
.stock-head {font-size:14px}
.stock-row .identity {min-width:0}
.stock-row .rank {font-size:22px}
.stock-row .stock-code {font-size:18px;padding:5px 8px}
.stock-row .stock-name {font-size:20px}
.stock-row .stock-market {font-size:14px}
.stock-row .price-value {font-size:25px}
.stock-row .change {font-size:15px}
.stock-row .pe-inline {font-size:15px}
.stock-row .pe-inline strong {font-size:18px}
.stock-row .cap {font-size:17px}
.stock-row .cap-label {font-size:14px}
.stock-row .ma {font-size:15px;line-height:1.8}
.stock-row .ma strong {font-size:15px}
.stock-row .info {font-size:13px;line-height:1.65;overflow-wrap:anywhere}
.stock-row .flag, .stock-row .warn {font-size:15px;line-height:1.6}
@media (max-width:1040px) {
  .stock-row {row-gap:9px}
  .stock-row .pe-inline {font-size:15px;letter-spacing:normal}
  .stock-row .pe-inline strong {font-size:18px}
}
@media (max-width:560px) {
  .block-container {padding-left:10px;padding-right:10px}
  .board-title {font-size:29px}
  .board-subtitle {font-size:15px}
  .index-card {padding:15px 12px}
  .index-level {font-size:36px}
  .index-move {font-size:21px;white-space:normal}
  .index-note {font-size:13px}
  .summarybox {min-width:calc(50% - 6px);padding:11px}
  .summarybox .metric-label {font-size:14px}
  .summarybox .metric-value {font-size:19px;overflow-wrap:anywhere}
  .stock-row {
    grid-template-columns:30px minmax(0,1fr) minmax(112px,auto);
    grid-template-areas:"rank identity price" "rank identity cap" "flags flags pe" "ma ma ma" "quote quote quote";
    gap:8px 7px;padding:13px 10px
  }
  .stock-row .rank {font-size:20px}
  .stock-row .identity {overflow-wrap:anywhere}
  .stock-row .stock-name {font-size:19px}
  .stock-row .stock-code {font-size:17px;padding:4px 7px}
  .stock-row .identity-line {gap:6px}
  .stock-row .price-value {font-size:23px}
  .stock-row .change {font-size:14px;white-space:normal}
  .stock-row .pe-inline {font-size:14px;white-space:normal}
  .stock-row .pe-inline strong {font-size:16px}
  .stock-row .cap {font-size:15px}
  .stock-row .cap-label {font-size:12px}
  .stock-row .ma {font-size:15px;justify-content:flex-start;gap:4px 15px;flex-wrap:wrap}
  .stock-row .ma strong {font-size:15px}
  .stock-row .flag, .stock-row .warn {font-size:15px}
  .stock-row .info {font-size:13px}
  .board-note {font-size:14px}
}

/* R10 稍加大字體：約 8–12%；不修改前 50 名、行情、本益比、均線或下載邏輯。 */
.board-title {font-size:clamp(32px,3.6vw,46px)}
.board-subtitle {font-size:17px}
.index-title {font-size:20px}
.index-level {font-size:clamp(41px,6.6vw,62px)}
.index-move {font-size:clamp(23px,3.9vw,32px)}
.index-note {font-size:15px}
.summarybox .metric-label {font-size:16px}
.summarybox .metric-value {font-size:26px}
.board-note {font-size:16px}
.stock-row {font-size:17px;padding:15px 12px;line-height:1.56}
.stock-head {font-size:15px}
.stock-row .rank {font-size:24px}
.stock-row .stock-code {font-size:20px}
.stock-row .stock-name {font-size:22px}
.stock-row .stock-market {font-size:15px}
.stock-row .price-value {font-size:27px}
.stock-row .change {font-size:16px}
.stock-row .pe-inline {font-size:16px}
.stock-row .pe-inline strong {font-size:20px}
.stock-row .cap {font-size:18px}
.stock-row .cap-label {font-size:15px}
.stock-row .ma {font-size:17px}
.stock-row .ma strong {font-size:17px}
.stock-row .flag, .stock-row .warn {font-size:17px}
.stock-row .info {font-size:14px}
div[data-testid="stButton"] button, div[data-testid="stDownloadButton"] button {font-size:17px}
@media (max-width:1040px){
 .stock-row .pe-inline {font-size:16px}
 .stock-row .pe-inline strong {font-size:19px}
}
@media (max-width:560px){
 .board-title {font-size:31px}
 .board-subtitle {font-size:16px}
 .index-level {font-size:39px}
 .index-move {font-size:23px}
 .index-note {font-size:14px}
 .summarybox .metric-label {font-size:15px}
 .summarybox .metric-value {font-size:21px}
 .stock-row {padding:14px 10px;gap:8px 6px}
 .stock-row .rank {font-size:21px}
 .stock-row .stock-name {font-size:21px}
 .stock-row .stock-code {font-size:18px}
 .stock-row .price-value {font-size:25px}
 .stock-row .change {font-size:15px}
 .stock-row .pe-inline {font-size:15px}
 .stock-row .pe-inline strong {font-size:18px}
 .stock-row .cap {font-size:16px}
 .stock-row .cap-label {font-size:13px}
 .stock-row .ma, .stock-row .ma strong {font-size:16px}
 .stock-row .flag, .stock-row .warn {font-size:16px}
 .stock-row .info {font-size:14px}
 .board-note {font-size:15px}
}


/* R11 排版優化：只有寬度／高度／間距；沿用 R10 所有字體大小與字型。 */
*, *::before, *::after {box-sizing:border-box}
.stock-list {width:100%;max-width:100%;gap:8px}
.stock-row {width:100%;max-width:100%;height:auto;min-height:0;box-sizing:border-box;overflow:visible;align-items:center}
.stock-row > div {min-width:0}
.stock-row .identity-line {max-width:100%}
.stock-row .stock-name {overflow-wrap:anywhere}
.stock-row .price, .stock-row .cap {min-width:0}
.stock-row .price-value {font-variant-numeric:tabular-nums}
.stock-row .ma span {white-space:nowrap;max-width:100%}
.summarybar {width:100%;max-width:100%}
.summarybox {min-width:0;height:auto}
.index-card {width:100%;max-width:100%;height:auto}
.index-main {min-width:0}
@media (min-width:1041px) {
  .stock-row:not(.stock-head) {grid-template-columns:35px minmax(135px,1.25fr) minmax(125px,1fr) minmax(110px,.75fr) minmax(125px,1fr) minmax(90px,.72fr) minmax(225px,1.6fr) minmax(145px,1.15fr);gap:9px;padding:12px 10px}
  .stock-head {grid-template-columns:35px minmax(135px,1.25fr) minmax(125px,1fr) minmax(110px,.75fr) minmax(125px,1fr) minmax(90px,.72fr) minmax(225px,1.6fr) minmax(145px,1.15fr);gap:9px;padding:10px}
}
@media (min-width:561px) and (max-width:1040px) {
  .stock-row {grid-template-columns:36px minmax(0,1.25fr) minmax(115px,.85fr) minmax(112px,.8fr);column-gap:10px;row-gap:6px;padding:11px 12px}
  .stock-row .ma {margin-top:3px;padding-top:4px;row-gap:3px}
  .stock-row .flags {gap:6px 12px}
}
@media (max-width:560px) {
  .block-container {width:100%;max-width:100%;padding-left:8px;padding-right:8px}
  .stock-list {gap:7px}
  .stock-row {
    grid-template-columns:29px minmax(0,1fr) minmax(104px,max-content);
    grid-template-areas:
      "rank identity price"
      "rank identity cap"
      "flags flags pe"
      "ma ma ma"
      "quote quote quote";
    column-gap:7px;row-gap:5px;
    padding:10px 9px;
    border-radius:11px;
    align-items:start;
  }
  .stock-row .rank {align-self:start}
  .stock-row .identity-line {gap:4px 6px;align-content:start}
  .stock-row .stock-market {margin-top:2px}
  .stock-row .price,.stock-row .cap {justify-self:end;text-align:right;max-width:100%}
  .stock-row .change,.stock-row .pe-inline,.stock-row .cap-label {margin-top:2px}
  .stock-row .cap-label {margin-left:4px}
  .stock-row .flags {display:flex;gap:2px 12px;align-items:center;flex-wrap:wrap}
  .stock-row .ma {display:flex;gap:3px 14px;justify-content:flex-start;align-items:center;flex-wrap:wrap;padding-top:5px;margin-top:1px;border-top:1px solid #D5EBEC}
  .stock-row .info {margin-top:1px;overflow-wrap:anywhere}
  .summarybar {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px;margin:9px 0}
  .summarybox {width:100%;min-width:0;padding:9px 10px}
  .index-card {padding:12px 13px;margin:10px 0}
  .index-main {gap:4px 10px}
  .board-note {margin:6px 0 9px}
}
@media (max-width:345px) {
  .block-container {padding-left:6px;padding-right:6px}
  .stock-row {
    grid-template-columns:27px minmax(0,1fr) minmax(0,1fr);
    grid-template-areas:
      "rank identity identity"
      "price price cap"
      "flags flags pe"
      "ma ma ma"
      "quote quote quote";
    padding:9px 8px;
    column-gap:6px;row-gap:5px;
  }
  .stock-row .price {justify-self:start;text-align:left}
  .stock-row .cap {justify-self:end;text-align:right}
  .stock-row .cap-label {display:block;margin-left:0}
  .stock-row .ma {column-gap:12px}
}

/* R20：本益比是獨立欄，位於漲跌停／警示右側；不更動字型字級。 */
.stock-row .pe-inline {min-width:0;max-width:100%;overflow-wrap:normal;line-height:1.5}
@media (max-width:1040px) {
  .stock-row .pe-inline {align-self:center;justify-self:end;margin-top:0;text-align:right}
}
@media (max-width:560px) {
  .stock-row .pe-inline {align-self:start;white-space:normal;overflow-wrap:anywhere}
}
/* R13 短期均線標示：字型、字級維持 R12；只增加顏色及底色。 */
.stock-row .ma span.ma5-hit {background:#e0ecff;border:1px solid #98baf3;color:#164b99;border-radius:7px;padding:1px 6px;font-weight:800}
.stock-row .ma span.ma20-hit {background:#dff8ee;border:1px solid #87cbb7;color:#086855;border-radius:7px;padding:1px 6px;font-weight:800}
.stock-row .ma span.ma5-hit strong {color:#164b99}
.stock-row .ma span.ma20-hit strong {color:#086855}
.stock-row.ma-short5:not(.limit-up):not(.limit-down):not(.ma-half):not(.ma-year):not(.ma-both) {border-left-color:#4b83c9;background:#f0f6ff}
.stock-row.ma-short20:not(.limit-up):not(.limit-down):not(.ma-half):not(.ma-year):not(.ma-both) {border-left-color:#28a38c;background:#edfdf7}
.stock-row .warn {overflow-wrap:anywhere}

/* R23：漲停採正紅色底搭配白字；不更動字型、字級、欄寬與資料流程。 */
.stock-row.limit-up {background:#D60000;border-color:#B50000;border-left-color:#8C0000;color:#FFFFFF}
.stock-row.limit-up .rank,
.stock-row.limit-up .stock-name,
.stock-row.limit-up .stock-market,
.stock-row.limit-up .price-value,
.stock-row.limit-up .change,
.stock-row.limit-up .cap,
.stock-row.limit-up .cap-label,
.stock-row.limit-up .flag,
.stock-row.limit-up .warn,
.stock-row.limit-up .pe-inline,
.stock-row.limit-up .pe-inline strong,
.stock-row.limit-up .ma,
.stock-row.limit-up .ma strong,
.stock-row.limit-up .info {color:#FFFFFF}
.stock-row.limit-up .stock-code {background:#9F0000;color:#FFFFFF;border-color:#FFFFFF88}
.stock-row.limit-up .ma {border-top-color:#FFFFFF88}
.stock-row.limit-up .ma span.ma5-hit {background:#E0ECFF;color:#164B99;border-color:#98BAF3}
.stock-row.limit-up .ma span.ma5-hit strong {color:#164B99}
.stock-row.limit-up .ma span.ma20-hit {background:#DFF8EE;color:#086855;border-color:#87CBB7}
.stock-row.limit-up .ma span.ma20-hit strong {color:#086855}

/* R24：僅調整顏色，維持手機原有字型、字級、欄高、欄寬與行情計算。
   大盤上漲 #D60000 / 下跌 #006B3C，在淺色底上呈現，避免深色卡片對比不足。 */
.index-move.index-up {color:#D60000;background:#FFF8F8;border-radius:8px;padding:2px 9px}
.index-move.index-down {color:#006B3C;background:#F5FFF9;border-radius:8px;padding:2px 9px}
/* 跌停整列深綠色、白字；漲停整列仍是原有正紅色。 */
.stock-row.limit-down {background:#006B3C;border-color:#00512E;border-left-color:#003A22;color:#FFFFFF}
.stock-row.limit-down .rank,
.stock-row.limit-down .stock-name,
.stock-row.limit-down .stock-market,
.stock-row.limit-down .price-value,
.stock-row.limit-down .change,
.stock-row.limit-down .cap,
.stock-row.limit-down .cap-label,
.stock-row.limit-down .flag,
.stock-row.limit-down .warn,
.stock-row.limit-down .pe-inline,
.stock-row.limit-down .pe-inline strong,
.stock-row.limit-down .ma,
.stock-row.limit-down .ma strong,
.stock-row.limit-down .info,
.stock-row.limit-down .up,
.stock-row.limit-down .down,
.stock-row.limit-down .plain {color:#FFFFFF}
.stock-row.limit-down .stock-code {background:#004629;color:#FFFFFF;border-color:#FFFFFF88}
.stock-row.limit-down .ma {border-top-color:#FFFFFF88}
/* 保留5日與20日線獨立警示底色，文字需有足夠對比。 */
.stock-row.limit-down .ma span.ma5-hit {background:#E0ECFF;color:#164B99;border-color:#98BAF3}
.stock-row.limit-down .ma span.ma5-hit strong {color:#164B99}
.stock-row.limit-down .ma span.ma20-hit {background:#DFF8EE;color:#086855;border-color:#87CBB7}
.stock-row.limit-down .ma span.ma20-hit strong {color:#086855}
/* R25：只調整手機版漲跌停整張卡片的飽和底色。
   用 !important 避免前版樣式、瀏覽器主題或額外狀態樣式蓋掉底色。
   字體、欄寬與任何行情計算均不更動。 */
.stock-row.limit-up {
  background: #FF0000 !important; background-image: none !important;
  border-color: #B80000 !important; border-left-color: #890000 !important;
}
.stock-row.limit-down {
  background: #006400 !important; background-image: none !important;
  border-color: #004B00 !important; border-left-color: #003800 !important;
}
.stock-row.limit-up,
.stock-row.limit-down,
.stock-row.limit-up :is(.rank,.stock-name,.stock-market,.price-value,.change,.cap,.cap-label,.flag,.warn,.pe-inline,.pe-inline strong,.ma,.ma strong,.info,.up,.down,.plain),
.stock-row.limit-down :is(.rank,.stock-name,.stock-market,.price-value,.change,.cap,.cap-label,.flag,.warn,.pe-inline,.pe-inline strong,.ma,.ma strong,.info,.up,.down,.plain) {
  color: #FFFFFF !important;
}
.stock-row.limit-up .stock-code {background:#AE0000 !important;color:#FFFFFF !important;border-color:#FFFFFFAA !important}
.stock-row.limit-down .stock-code {background:#004500 !important;color:#FFFFFF !important;border-color:#FFFFFFAA !important}
.stock-row.limit-up .ma,.stock-row.limit-down .ma {border-top-color:#FFFFFF88 !important}
/* 短均線警示小標籤保持原有淺底與深字，以利辨識。 */
.stock-row:is(.limit-up,.limit-down) .ma .ma5-hit,
.stock-row:is(.limit-up,.limit-down) .ma .ma5-hit strong {color:#164B99 !important}
.stock-row:is(.limit-up,.limit-down) .ma .ma20-hit,
.stock-row:is(.limit-up,.limit-down) .ma .ma20-hit strong {color:#086855 !important}

/* R26：最後一道色彩保護，確保手機卡片整張顯示正紅／深綠，而非粉紅或淺綠。
   不改字型、字級、格線、排行及報價邏輯。 */
.stock-row[data-card-status="limit-up"] {
  background:#FF0000 !important; background-color:#FF0000 !important;
  background-image:none !important; border-color:#B00000 !important;
}
.stock-row[data-card-status="limit-down"] {
  background:#006400 !important; background-color:#006400 !important;
  background-image:none !important; border-color:#004B00 !important;
}
.stock-row[data-card-status="limit-up"] :is(.rank,.stock-name,.stock-market,.price-value,.change,.cap,.cap-label,.flag,.warn,.pe-inline,.pe-inline strong,.ma,.ma strong,.info,.up,.down,.plain),
.stock-row[data-card-status="limit-down"] :is(.rank,.stock-name,.stock-market,.price-value,.change,.cap,.cap-label,.flag,.warn,.pe-inline,.pe-inline strong,.ma,.ma strong,.info,.up,.down,.plain) {
  color:#FFFFFF !important;
}
/* 紅／綠卡片上的小標籤也不再保留淡粉／淺綠色塊。 */
.stock-row[data-card-status="limit-up"] :is(.stock-code,.ma .ma5-hit,.ma .ma20-hit),
.stock-row[data-card-status="limit-down"] :is(.stock-code,.ma .ma5-hit,.ma .ma20-hit) {
  background:transparent !important; background-image:none !important;
  color:#FFFFFF !important; border-color:#FFFFFFAA !important;
}
.stock-row[data-card-status="limit-up"] :is(.ma .ma5-hit strong,.ma .ma20-hit strong),
.stock-row[data-card-status="limit-down"] :is(.ma .ma5-hit strong,.ma .ma20-hit strong) {
  color:#FFFFFF !important;
}
.stock-row[data-card-status="limit-up"] .ma,
.stock-row[data-card-status="limit-down"] .ma { border-top-color:#FFFFFF88 !important; }
</style>
""", unsafe_allow_html=True)


def get_licensed_key():
    """Keys belong only in Streamlit Secrets; do not paste into GitHub."""
    key = os.environ.get('FUGLE_API_KEY', '').strip()
    if key: return key
    try:
        return str(st.secrets.get('FUGLE_API_KEY', '')).strip()
    except Exception:
        return ''


class AsyncQuoteFeed:
    """Background I/O with last-good snapshots; never block a fragment rerun.

    A completed fetch updates the in-memory snapshot; pending / failed jobs
    preserve existing values but do not change their *source timestamps*.
    """
    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=7, thread_name_prefix="top50-mobile")
        self.lock = threading.RLock()
        self.slots = {}

    def request(self, name, fetcher, ttl=15, retry=30):
        now = time.monotonic()
        with self.lock:
            slot = self.slots.setdefault(name, {
                "value": None, "future": None, "completed": 0.0,
                "checked": 0.0, "error": "", "duration": None,
            })
            future = slot["future"]
            if future is not None and future.done():
                slot["future"] = None
                slot["checked"] = now
                try:
                    payload, elapsed = future.result()
                    slot["value"] = payload
                    slot["completed"] = now
                    slot["duration"] = elapsed
                    slot["error"] = ""
                except Exception as exc:
                    slot["error"] = str(exc)[:125]
            if slot["future"] is None:
                interval = ttl if slot["completed"] >= slot["checked"] and slot["completed"] else retry
                if not slot["checked"] or (now-slot["checked"] >= interval):
                    def run():
                        started = time.monotonic()
                        return fetcher(), time.monotonic()-started
                    slot["future"] = self.pool.submit(run)
                    slot["checked"] = now
            return slot["value"], slot["future"] is not None, slot["error"]

    def invalidate(self):
        with self.lock:
            for slot in self.slots.values():
                slot["completed"] = 0
                slot["checked"] = 0

    def summary(self):
        with self.lock:
            entries=[]
            for key, slot in self.slots.items():
                state = "抓取中" if slot["future"] is not None else "已取得" if slot["value"] is not None else "尚未取得"
                if slot["error"]:
                    state += "／失敗：" + slot["error"][:75]
                if slot["duration"] is not None:
                    state += f"（上次成功耗時 {slot['duration']:.1f} 秒）"
                entries.append(f"{key}：{state}")
            return entries


@st.cache_resource(show_spinner=False)
def quote_feed():
    return AsyncQuoteFeed()


def get_licensed_today():
    key = get_licensed_key()
    if not key:
        return {}, None, []
    digest = hashlib.sha256(key.encode()).hexdigest()[:12]
    result, pending, error = quote_feed().request(
        "授權行情_" + digest, lambda: fetch_licensed_snapshots(key), ttl=15, retry=45)
    if result is not None:
        return result
    return {}, None, ["授權行情" + ("連線中" if pending else ": " + error)]


def index_card(at):
    """獨立顯示大盤：排行／本益比即使出錯也不影響大盤資訊。"""
    close = live = None
    issues = []
    feed = quote_feed()
    close, waiting_close, error_close = feed.request(
        "大盤_官方收盤", fetch_official_index,
        ttl=120 if is_after_close(at) else 1800, retry=35)
    if error_close:
        issues.append("官方收盤來源：" + error_close[:90])
    # 盤中獨立查詢，慢速官方資料不會擋住大盤或個股畫面。
    if is_session(at):
        live, waiting_live, error_live = feed.request(
            "大盤_盤中", fetch_live_index, ttl=15, retry=25)
        if error_live:
            issues.append("盤中來源：" + error_live[:90])
    status = resolve_index(close, live, at)
    if get_licensed_key() and is_session(at):
        _, licensed_index, license_warnings = get_licensed_today()
        if licensed_index and licensed_index['day'] == at.date():
            # Prefer verified current-session index over old official close.
            if not (close and close['day'] == at.date()):
                status = licensed_index
        elif is_session(at):
            issues.extend(license_warnings[:2])
    if not status:
        st.warning("加權指數正在背景讀取；資料尚未取得時不會顯示猜測值。" + ("；".join(issues)[:160] if issues else ""))
        return
    delta = status["delta"]
    pct = status["pct"]
    colour = "index-up" if delta is not None and delta > 0 else "index-down" if delta is not None and delta < 0 else "index-flat"
    mark = "▲" if delta is not None and delta > 0 else "▼" if delta is not None and delta < 0 else "—"
    movement = f"{mark} {abs(delta):,.2f} 點" if delta is not None else "漲跌待確認"
    percent = f"{pct:+.2f}%" if pct is not None else "—"
    index_label, index_age, _index_valid, index_recent = index_quality(status, at)
    stamp = f"{status['day']:%Y-%m-%d} {status['time']}"
    st.markdown(f"""<section class="index-card" aria-label="台股加權股價指數">
    <div class="index-title">🇹🇼 台股加權指數（TAIEX）</div>
    <div class="index-main"><span class="index-level">{status['value']:,.2f}</span>
    <span class="index-move {colour}">{movement}　{percent}</span></div>
    <div class="index-note">{escape(index_label)} · {escape(stamp)} · {escape(status['source'])} · 台灣時間</div>
    </section>""", unsafe_allow_html=True)
    if is_after_close(at) and close and close["day"] < at.date():
        st.warning(f"盤後官方加權指數尚未同步至 {at:%Y-%m-%d}；目前顯示 {close['day']} 的歷史收盤，並非今日收盤。若今天休市，則此資料可能就是最近交易日收盤。")
    if is_session(at) and not index_recent:
        st.error(f"⚠ 大盤指數不是已驗證的20分鐘內行情：{index_label}。畫面查詢時間不等於指數報價時間。")
    if issues and is_session(at):
        st.warning("大盤行情查詢診斷：" + "；".join(issues)[:420])
    if issues and close and (not live or close["day"] < at.date()) and is_session(at):
        st.caption("⚠️ 盤中大盤來源若只有前一交易日資料，會顯示歷史收盤；不能當成今天的指數。")


@st.cache_resource(show_spinner=False)
def resources():
    return {"hist": HistoryStore(), "lock": threading.Lock(),
            "last_official": None, "last_top50": None, "last_top50_at": None,
            "last_pe_map": {}, "last_verified_quotes": {}}


def build_board(state, at):
    warnings = []
    feed = quote_feed()
    # 正式收盤資料比盤中報價慢，而且只在盤後變動：獨立背景更新。
    official_ttl = 150 if is_after_close(at) else (1800 if is_session(at) else 3600)
    official, waiting_official, error_official = feed.request(
        "全市場_官方收盤_" + str(at.date()), fetch_official,
        ttl=official_ttl, retry=45)
    if official is not None:
        with state["lock"]:
            state["last_official"] = official
    else:
        with state["lock"]:
            official = state["last_official"]
        if official is None:
            raise RuntimeError("正在背景讀取全市場正式收盤資料，尚未取得可顯示的名單。請保持網頁開啟；" +
                               ("連線異常：" + error_official if error_official else "來源讀取中"))
    if error_official:
        warnings.append("官方全市場資料暫時未成功更新：" + error_official + "；已明確保留原始行情日期。")

    for issue in official.get("source_errors", []):
        warnings.append("⚠ 指定日期來源：" + issue)
    base = official["records"]
    if not official["synchronized"]:
        warnings.append("上市／上櫃官方收盤日期尚未同步，目前為跨日期參考排名，非正式收盤排名。")
    mode = ("最近取得的官方收盤（歷史資料）" if official["synchronized"] and
            max(official["listed_date"], official["otc_date"]) < at.date() else
            "正式收盤價" if official["synchronized"] else "日期未同步參考價")
    fresh = 0
    universe = base
    last_date = max(official["listed_date"], official["otc_date"])
    # 盤中：用免費 MIS / 備援行情；盤後：一律回到 TWSE+TPEx 官方收盤資料。
    if is_session(at):
        candidates = base[:CANDIDATES]
        # 200檔盤中報價獨立在背景取回；每15秒可啟動新一輪，
        # 不等待慢速官方 / 本益比 / 備援抓取，也不因網路卡住而凍結網頁。
        messages_pack, waiting_mis, error_mis = feed.request(
            "個股_MIS_" + str(at.date()),
            lambda snapshot=[dict(r) for r in candidates]: MisClient().fetch(snapshot),
            ttl=15, retry=25)
        if messages_pack is not None:
            messages, partial_errors = messages_pack
            universe, fresh = apply_mis(candidates, messages, at)
            if partial_errors:
                warnings.append(f"MIS 有 {len(partial_errors)} 組失敗，其餘成功報價已採用。" + "；".join(partial_errors[:2]))
            if fresh:
                mode = "盤中已取得成交價估算（請看成交時間）"
        else:
            warnings.append("MIS 盤中報價正在背景抓取；目前顯示的舊價格仍以原始交易時間為準。")
        if error_mis:
            warnings.append("MIS 報價查詢失敗：" + error_mis)
        # Avoid showing a yesterday close with an apparently new refresh time.
        # Backup is a delayed minute feed: never describe it as exchange live ticks.
        if fresh < 20:
            backup, waiting_backup, backup_error = feed.request(
                "個股_備援分鐘行情_" + str(at.date()),
                lambda snapshot=[dict(r) for r in candidates[:60]], when=at: fetch_backup_intraday(
                    snapshot, when, max_symbols=60),
                ttl=180, retry=90)
            if backup is not None:
                universe, backup_count = apply_backup_quotes(universe, backup, at)
                if backup_count:
                    mode = "盤中備援分鐘行情（可能延遲）"
                    warnings.append(f"MIS 報價不足，已引用 {backup_count} 檔帶時間戳記的備援分鐘行情。")
            if backup_error:
                warnings.append("備援分鐘行情來源連線失敗：" + backup_error)
        if get_licensed_key():
            live_quotes, licensed_index, licensed_warnings = get_licensed_today()
            universe, count_licensed = merge_licensed_quotes(universe, live_quotes, at)
            if count_licensed:
                mode = '授權盤中行情快照' if is_session(at) else '授權盤後行情參考'
            else:
                warnings.append('授權來源未取得今天的有效股價，不能視為已成功更新。')
            warnings.extend(licensed_warnings[:2])
        with state["lock"]:
            universe = retain_verified_quotes(universe, state["last_verified_quotes"], at)
        fresh = sum(r["quote_day"] == at.date() and r.get("source") in
                    ("今日最新成交", "備援分鐘行情（可能延遲）", "授權行情快照（富果）") for r in universe)

    if is_after_close(at) and last_date < at.date():
        mode = f"盤後等待今日正式收盤（目前 {last_date} 歷史收盤）"
        warnings.append("盤後不使用盤中最後成交價替代正式收盤。若今天有開市，請等證交所與櫃買中心資料同步後再按『立即重新整理』。")
    elif is_after_close(at) and not official["synchronized"]:
        warnings.append("盤後上市與上櫃官方收盤日期不同，現在是跨日參考名單，不是正式前50名。")
    top = universe[:TOP]
    if len(top) < TOP:
        raise RuntimeError(f"本次有效股票只有 {len(top)} 檔，不足 50。")
    pe_result, pe_waiting, pe_error = feed.request(
        "本益比_官方", fetch_pe_snapshot, ttl=1800, retry=90)
    if pe_result is not None:
        pe_map, pe_warnings = pe_result
        if pe_map:
            with state["lock"]:
                state["last_pe_map"].update(pe_map)
        warnings.extend(pe_warnings)
    if pe_error:
        warnings.append("本益比來源稍後重試：" + pe_error)
    with state["lock"]:
        valuation = dict(state["last_pe_map"])
    rows = enrich(attach_pe(top, valuation), state["hist"])
    with state["lock"]:
        state["last_top50"] = rows
        state["last_top50_at"] = at
    return rows, official, mode, fresh, warnings, at


def fmt(val, digits=2):
    return dec_str(val, digits)


def stock_html(row):
    name = escape(str(row["name"]))
    code = escape(str(row["code"]))
    market = escape(str(row["market"]))
    text_limit = escape(row["limit"] or "—")
    alert = escape(row["ma_alert"] or "—")
    change = row["pct"]
    change_class = "up" if change is not None and change > 0 else "down" if change is not None and change < 0 else "plain"
    pct = f"{change:+.2f}%" if change is not None else "—"
    delta = f"{row['delta']:+.2f}" if row["delta"] is not None else "—"
    pe = f"{fmt(row['pe'])} 倍" if row.get("pe") is not None else "—"
    pe_time = f" · 本益比基準 {row['pe_day']}" if row.get("pe_day") else ""
    css = []
    # R26: 卡片本身直接指定背景色，避免全域樣式覆蓋成淺粉紅或淺綠。
    # 「推估漲停／推估跌停」仍保留「推估」文字，但套用相應卡片顏色。
    limit_label = str(row.get("limit") or "")
    if "漲停" in limit_label:
        css.append("limit-up")
        card_style = (' style="background:#FF0000 !important;background-color:#FF0000 !important;'
                      'background-image:none !important;color:#FFFFFF !important;'
                      'border:1px solid #B00000 !important;border-left:6px solid #890000 !important"'
                      ' data-card-status="limit-up"')
    elif "跌停" in limit_label:
        css.append("limit-down")
        card_style = (' style="background:#006400 !important;background-color:#006400 !important;'
                      'background-image:none !important;color:#FFFFFF !important;'
                      'border:1px solid #004B00 !important;border-left:6px solid #003800 !important"'
                      ' data-card-status="limit-down"')
    else:
        card_style = '' 
    if row.get("ma5_alert"): css.append("ma-short5")
    if row.get("ma20_alert"): css.append("ma-short20")
    if row["half_alert"] and row["year_alert"]: css.append("ma-both")
    elif row["year_alert"]: css.append("ma-year")
    elif row["half_alert"]: css.append("ma-half")
    css = " ".join(css)
    quality_text = str(row.get("quality_status") or "尚未驗證")
    meta = escape(f"{row['quote_day']} {row['quote_time']} · {quality_text} · {row['source']} · {row['ma_state']}{pe_time}")
    return f'''<div class="stock-row {css}"{card_style}>
<div class="rank">{row['rank']}</div>
<div class="identity"><div class="identity-line"><span class="stock-code" aria-label="股票代碼 {code}">{code}</span><span class="stock-name">{name}</span></div><div class="stock-market">{market}</div></div>
<div class="price"><div class="price-value">{fmt(row['price'])}</div><div class="change {change_class}">{pct} ({delta})</div></div>
<div class="cap">{fmt(row['cap'],1)}<div class="cap-label">億元市值</div></div>
<div class="flags"><div class="flag {'up' if '漲停' in row['limit'] else 'down' if '跌停' in row['limit'] else 'plain'}">{text_limit}</div><div class="warn">{alert}</div></div>
<div class="pe-inline">本益比 <strong>{pe}</strong></div>
<div class="ma"><span class="{'ma5-hit' if row.get('ma5_alert') else ''}"><strong>{'⚠ ' if row.get('ma5_alert') else ''}5日線</strong> {fmt(row['ma5'])}</span><span class="{'ma20-hit' if row.get('ma20_alert') else ''}"><strong>{'⚠ ' if row.get('ma20_alert') else ''}20日線</strong> {fmt(row['ma20'])}</span><span><strong>季線</strong> {fmt(row['ma60'])}</span><span><strong>半年線</strong> {fmt(row['ma120'])}</span><span><strong>年線</strong> {fmt(row['ma240'])}</span></div>
<div class="info">{meta}</div>
</div>'''


st.markdown('<div class="board-title">📈 台股市值 TOP 50｜大盤指數＋本益比</div><div class="board-subtitle">上市＋上櫃 · 單頁 50 名 · 盤中／盤後 · 官方收盤本益比 · 五條均線 · 大盤漲跌 · 法人買超／賣超前20名 · 基金查詢平台配色＋香檳金 · 立體功能按鈕 · 半年線＋年線專頁 · 正紅／深綠卡片</div>', unsafe_allow_html=True)
st.caption("免費資料顯示｜查詢時間 ≠ 成交時間；人工交叉核對：[HiStock 台股排行](https://histock.tw/stock/rank.aspx)（不作為自動抓取來源）。")


def long_line_state(row):
    """Strictly below both MAs; unknown inputs stay unknown."""
    price, half, year = (md.numeric(row.get(k)) for k in ("price", "ma120", "ma240"))
    if any(v is None or v <= 0 for v in (price, half, year)):
        return None
    return price < half and price < year


@st.fragment(run_every="10s")
def live_board(under_long_lines=False):
    state = resources()
    at = now_tw()
    if under_long_lines:
        st.subheader("📉 跌破半年線與年線")
        st.caption("市值前50大中，股價同時低於半年線（120日）及年線（240日）的股票；相等不列入。盤中以畫面報價判斷，盤後使用官方收盤價。")
    index_card(at)
    if is_session(at):
        st.caption("🟠 盤中模式｜09:00–13:30｜優先取得最新成交價；免費來源可能延遲，須以各檔成交時間為準。")
    elif is_after_close(at):
        st.caption("🔵 盤後模式｜13:30 後只使用官方收盤資料。若尚未公布當日收盤，會顯示最近交易日與等待更新提醒。")
    else:
        st.caption("🔵 非交易時段｜顯示最近交易日官方收盤資料。")
    if get_licensed_key():
        st.caption('行情模式：已設定授權來源；以有當日交易日期的快照為優先，連線失敗會顯示原因。')
    elif is_session(at):
        st.info('免費行情查核模式：畫面每15秒嘗試查詢，並不代表股價每15秒更新；每檔價格均會標示實際資料日期和可核對的成交時間。')
    try:
        records, official, mode, fresh, warnings, grabbed_at = build_board(state, at)
        used_old = False
    except Exception as exc:
        with state["lock"]:
            prior = state["last_top50"]
            prior_at = state["last_top50_at"]
        if not prior:
            st.error(f"目前無法顯示排行榜：{exc}")
            st.info("請稍後重新整理。免費資料來源偶爾會封鎖或延遲，網站不會編造股價與均線。")
            return
        records = prior
        grabbed_at = prior_at
        official = None
        mode = "沿用上次可用排行榜"
        fresh = 0
        used_old = True
        warnings = [f"行情讀取失敗，正在顯示伺服器上一次成功資料（{grabbed_at:%Y-%m-%d %H:%M:%S}） 。原因：{str(exc)[:130]}"]

    trade_days = sorted({r["quote_day"].isoformat() for r in records})
    for r in records:
        r["quality_status"], r["quality_lag"], r["quality_dated"], r["quality_recent"] = quote_quality(r, at)
    recent_count = sum(1 for r in records if r["quality_recent"])
    dated_count = sum(1 for r in records if r["quality_dated"])
    historical_count = sum(1 for r in records if r["quote_day"] < at.date())
    carried = sum("沿用當日已取得成交" in r.get("source", "") for r in records)
    ma_ready = sum(1 for r in records if r["ma120"] is not None and r["ma240"] is not None)
    alert_count = sum(1 for r in records if r["half_alert"] or r["year_alert"] or r.get("ma5_alert") or r.get("ma20_alert"))
    limit_count = sum(1 for r in records if "漲停" in r["limit"] or "跌停" in r["limit"])
    st.markdown(
        '<div class="summarybar">'
        f'<div class="summarybox"><span class="metric-label">目前模式</span><span class="metric-value">{escape(mode)}</span></div>'
        f'<div class="summarybox"><span class="metric-label">市值排名</span><span class="metric-value">{len(records)} / 50</span></div>'
        f'<div class="summarybox"><span class="metric-label">均線警示</span><span class="metric-value">{alert_count} 檔</span></div>'
        f'<div class="summarybox"><span class="metric-label">均線已備齊</span><span class="metric-value">{ma_ready} / 50</span></div>'
        '</div>', unsafe_allow_html=True)
    valid_today = [r for r in records if r["quote_day"] == at.date() and r.get("source") in
                   ("今日最新成交", "備援分鐘行情（可能延遲）", "授權行情快照（富果）")]
    newest_time = max((r["quote_time"] for r in valid_today if r.get("quote_time")), default="無")
    st.caption(f"網頁查詢時間（不是成交時間）：{now_tw():%Y-%m-%d %H:%M:%S} · 資料交易日：{'、'.join(trade_days)} · 當日有成交時間：{dated_count}/50 · 20分鐘內報價：{recent_count}/50 · 歷史資料：{historical_count}/50 · 漲跌停／推估：{limit_count} 檔")
    if is_session(at) and recent_count < len(records):
        st.error(f"⚠ 今日仍有 {len(records)-recent_count} 檔未取得20分鐘內可驗證報價，不能把舊價視為最新。請看每檔股票最下方的行情驗證狀態。")
    if is_session(at) and not valid_today:
        st.error("本輪尚未取得今日新成交價！部分股票可能沿用今天先前已取得的價格，其餘為舊收盤資料，不能視為即時行情。")
    elif is_session(at) and newest_time != "無":
        try:
            quote_at = datetime.combine(at.date(), datetime.strptime(newest_time[:8], "%H:%M:%S").time(), tzinfo=at.tzinfo)
            if (at - quote_at).total_seconds() > 900:
                st.warning(f"行情較舊：前50名最近一筆有效成交在 {newest_time}，距目前超過15分鐘，請注意資料延遲。")
        except (ValueError, TypeError):
            pass

    for warning in warnings:
        st.warning(warning, icon="⚠️")
    with st.expander("🩺 行情來源檢查／沒有更新怎麼辦", expanded=False):
        st.write(f"網站伺服器現在時間（台灣）：{at:%Y-%m-%d %H:%M:%S}")
        st.write(f"前50名20分鐘內有效報價：{recent_count}/50；沿用當日先前報價：{carried} 檔；最近成交時間：{newest_time}")
        st.write("若20分鐘內有效報價為0/50，代表無法驗證近20分鐘成交價。免費公開來源不保證連線與更新頻率；請查看資料交易日與實際成交時間。")
        if warnings:
            st.code("\n".join(warnings[:6]), language="text")
        st.caption("背景查詢狀態（耗時是網站抓取時間，不是成交延遲）：")
        for item in quote_feed().summary():
            st.text(item)
    if under_long_lines:
        hit_count = sum(long_line_state(r) is True for r in records)
        unknown_count = sum(long_line_state(r) is None for r in records)
        a, b, c = st.columns(3)
        a.metric("同時跌破兩條均線", f"{hit_count} 檔")
        b.metric("可判讀股票", f"{len(records)-unknown_count} / {len(records)}")
        c.metric("股價／均線資料不足", f"{unknown_count} 檔")
        if unknown_count:
            st.info(f"有 {unknown_count} 檔股價或均線資料不足，暫不列入符合名單；背景日K完成後會自動重新判斷。")
    col_search, col_filter = st.columns([2, 1], gap="small")
    with col_search:
        search = st.text_input("搜尋股票", placeholder="輸入代號或公司名稱", key="long_line_search" if under_long_lines else "stock_filter")
    with col_filter:
        if under_long_lines:
            st.caption("固定條件：股價 < MA120 且股價 < MA240。列出目前在線下的股票，未限定今天剛跌破。")
            selected = "全部50名"
        else:
            selected = st.selectbox("快速篩選", ["全部50名", "≤5日線", "≤20日線", "同時≤5＋20日線", "≤半年線", "≤年線", "同時≤半年＋年線", "漲停", "跌停", "均線資料不足"], key="alert_filter")

    visible = []
    for r in records:
        if under_long_lines and long_line_state(r) is not True:
            continue
        if search and search.strip().lower() not in (r["code"]+r["name"]).lower():
            continue
        if selected == "≤5日線" and r.get("ma5_alert") is not True: continue
        if selected == "≤20日線" and r.get("ma20_alert") is not True: continue
        if selected == "同時≤5＋20日線" and not (r.get("ma5_alert") and r.get("ma20_alert")): continue
        if selected == "≤半年線" and r["half_alert"] is not True: continue
        if selected == "≤年線" and r["year_alert"] is not True: continue
        if selected == "同時≤半年＋年線" and not (r["half_alert"] and r["year_alert"]): continue
        if selected == "漲停" and "漲停" not in r["limit"]: continue
        if selected == "跌停" and "跌停" not in r["limit"]: continue
        if selected == "均線資料不足" and r["ma120"] is not None and r["ma240"] is not None: continue
        visible.append(r)

    tool1, tool2 = st.columns([1, 1], gap="small")
    with tool1:
        st.download_button("⬇️ 下載本頁符合名單 CSV" if under_long_lines else "⬇️ 下載完整 50 名 CSV",
                           data=csv_bytes(visible if under_long_lines else records, now_tw()),
                           file_name=f"{'跌破半年線與年線' if under_long_lines else '台股市值前50大'}_{now_tw():%Y%m%d_%H%M}.csv", mime="text/csv",
                           use_container_width=True, key="csv_all")
    with tool2:
        if st.button("🔄 立即重新整理", use_container_width=True, key="manual_refresh"):
            quote_feed().invalidate()
            st.rerun(scope="fragment")
    st.markdown(f'<div class="board-note">顯示 <strong>{len(visible)}</strong> 檔（完整排名固定 1～50；篩選不會重新編號）。紅色＝漲停、綠色＝跌停、藍色＝≤5日線、青綠色＝≤20日線、黃色＝≤半年線、紫色＝≤年線、橘色＝同時≤半年＋年線。<br>本益比取 TWSE／TPEx 官方最近收盤估值（非盤中即時，日期以各檔顯示為準）。均線使用 5／20／60／120／240 個交易日的未還原收盤價；盤中包含目前顯示股價作為當日價格。資料不足時顯示「—」，不會以 0 代替。</div>', unsafe_allow_html=True)

    if visible:
        header = '''<div class="stock-row stock-head"><div>名次</div><div>股票代碼／公司名稱</div><div>股價</div><div>市值</div><div>漲跌停／警示</div><div>本益比</div><div>5／20／季／半年／年線</div><div>資料時間</div></div>'''
        st.markdown('<div class="stock-list">'+header+''.join(stock_html(r) for r in visible)+'</div>', unsafe_allow_html=True)
    else:
        if under_long_lines:
            st.info("目前可判讀的股票中，沒有符合兩條均線條件與搜尋文字的股票。" if search else "目前可判讀的市值前50大股票中，沒有股價同時低於半年線與年線的股票。")
        else:
            st.info("目前沒有符合篩選條件的股票，請改選『全部50名』。")

    st.markdown('''<div class="board-note" style="margin-top:20px">
<b>資料使用說明：</b>盤中每 15 秒<strong>嘗試</strong>抓取新資料，畫面每 10 秒檢查完成結果，未必為零延遲逐筆成交；盤中從最近正式收盤市值前 200 名中估算前 50 名。
盤後優先使用 TWSE／TPEx 全市場正式收盤資料；尚未發布時會明示「待官方確認」。週末與休市日顯示最近交易日。
均線日K採 Yahoo Finance 非官方資料，可能因連線限制而短暫缺漏；漲跌停以 MIS 當日公告價優先，只有推算價會加註「推估」。
若公司虧損或來源未提供本益比，顯示「—」而非 0。網頁不會在沒有人開啟時持續接收行情；重新打開會重新查詢。非投資建議。
</div>''', unsafe_allow_html=True)



@st.cache_data(ttl=900, show_spinner=False, max_entries=64)
def institutional_snapshot(day, latest):
    import institutional_rank as ir
    return ir.fetch_snapshot(day, latest=latest)


@st.fragment(run_every="15m")
def show_institutional_ranking(direction):
    try:
        import institutional_rank as ir
    except ImportError:
        st.error("請將 R37 更新包的 institutional_rank.py 與 app.py 一起上傳到 GitHub 根目錄。")
        return
    heading = "三大法人買超前20名" if direction == "buy" else "三大法人賣超前20名"
    st.subheader(("📥 " if direction == "buy" else "📤 ") + heading)
    st.caption("上市＋上櫃普通股合併排名｜不限市值前50大｜依官方三大法人合計淨股數排序，1張＝1,000股。")
    today = now_tw().date()
    c1, c2, c3 = st.columns([1, 2, 1])
    specific = c1.checkbox("查詢指定日期", key="inst_specific")
    selected_day = c2.date_input("查詢日期（台灣）", today, max_value=today, disabled=not specific, key="inst_query_day")
    if c3.button("🔄 更新法人資料", use_container_width=True, key="inst_refresh"):
        institutional_snapshot.clear()
        st.rerun()
    query_day = selected_day if specific else today
    config = (query_day, not specific)
    try:
        with st.spinner("讀取證交所與櫃買中心法人日報…"):
            snapshot = institutional_snapshot(*config)
        st.session_state["inst_last_success"] = (config, snapshot)
    except Exception as exc:
        prior = st.session_state.get("inst_last_success")
        if not specific and prior and prior[0] == config:
            snapshot = prior[1]
            st.warning("本次更新失敗，沿用上次成功資料；請以以下交易日為準。原因：" + str(exc)[:240])
        else:
            st.error("暫時無法產生雙市場排行榜：" + str(exc)[:350])
            st.info("可稍後按「更新法人資料」，或改查已公布資料的交易日。")
            st.markdown("[證交所法人日報](https://www.twse.com.tw/zh/trading/foreign/t86.html)　｜　[櫃買中心法人明細](https://www.tpex.org.tw/zh-tw/mainboard/trading/major-institutional/detail/day.html)")
            return
    if snapshot["day"] < query_day and not specific:
        st.info(f"最近取得的共同交易日為 {snapshot['day']}。今日可能休市或法人日報尚未齊備；盤中顯示的是已公布的盤後資料。")
    ranked = ir.rank_stocks(snapshot, direction)
    a, b, c = st.columns(3)
    a.metric("資料交易日", snapshot["day"].isoformat())
    b.metric("上市／上櫃資料檔數", f"{len(snapshot['reports']['上市']['records'])}／{len(snapshot['reports']['上櫃']['records'])}")
    c.metric("本榜股票", f"{len(ranked)} 檔")
    st.caption(f"資料抓取時間：{snapshot['retrieved']:%Y-%m-%d %H:%M:%S}（台灣）；每15分鐘重新查詢，可手動更新。外資欄為外資及陸資，不含外資自營商；自營商含自行買賣及避險。")
    st.caption("買超榜由正淨額大到小排列；賣超榜由負淨額小到大排列。分項保留正負號，排名採官方合計；數量不是買賣金額。普通股範圍排除ETF、權證、特別股與臺灣存託憑證。")
    with st.expander("官方資料來源與日期"):
        for market, report in snapshot["reports"].items():
            st.markdown(f"**{market}** · {report['day']} · {len(report['records'])} 檔：[官方原始資料]({report['source_url']})")
        if snapshot.get("notes"):
            st.caption("最近日期未能組成同日資料，已回查最近共同交易日。")
            for note in snapshot["notes"][:4]:
                st.caption(note)
    search = st.text_input("在本榜20名中搜尋", placeholder="股票代號或公司名稱", key="inst_search_" + direction).strip()
    visible = [r for r in ranked if not search or search.casefold() in (r["code"] + r["name"]).casefold()]
    st.download_button("⬇️ 下載完整前20名 CSV", ir.csv_bytes(ranked),
                       f"{heading}_{snapshot['day']}.csv", "text/csv", key="inst_csv_" + direction,
                       use_container_width=True)
    st.caption("CSV保留原始股數及換算張數；搜尋只縮小畫面顯示，不變更前20名排行與下載內容。")
    if not ranked:
        st.info("官方資料中目前沒有符合此方向的股票，不以零買賣超補足20名。")
        return
    if not visible:
        st.info("本榜前20名中沒有符合搜尋文字的股票。")
        return
    rows = []
    for r in visible:
        net_class = "inst-buy" if r["total"] > 0 else "inst-sell"
        def signed(n):
            return ir.lots(n).replace("-", "−")
        rows.append(
            f'<tr class="inst-row"><td class="inst-rank">{r["rank"]:02d}</td>'
            f'<td class="inst-name"><span class="inst-code">{escape(r["code"])}</span>{escape(r["name"])}</td>'
            f'<td class="inst-total {net_class}">{signed(r["total"])}</td>'
            f'<td>{signed(r["foreign"])}</td><td>{signed(r["trust"])}</td>'
            f'<td>{signed(r["dealer"])}</td></tr>')
    st.caption("單位：張｜手機可左右滑動查看外資、投信及自營商明細。")
    header = '<thead><tr><th scope="col">排名</th><th scope="col">股票代號／名稱</th><th scope="col">法人合計</th><th scope="col">外資及陸資</th><th scope="col">投信</th><th scope="col">自營商</th></tr></thead>'
    st.markdown('<div class="inst-table-wrap" role="region" aria-label="' + heading + '（單位：張）" tabindex="0"><table class="inst-table">' + header + '<tbody>' + ''.join(rows) + '</tbody></table></div>', unsafe_allow_html=True)
    st.caption("張數顯示到小數第三位（1股）；正數為買超、負數為賣超。")



def select_main_page(name):
    st.session_state["main_page"] = name


MAIN_PAGES = ("市值排行", "成交金額前20名", "跌破半年線與年線", "三大法人買超前20名", "三大法人賣超前20名", "外資買超前20名", "連續買超前20名", "歷年股利政策", "股市焦點新聞")
MAIN_ICONS = ("📈", "💵", "📉", "📥", "📤", "🌏", "📋", "💰", "📰")
if st.session_state.get("main_page") not in MAIN_PAGES:
    st.session_state["main_page"] = MAIN_PAGES[0]
page = st.session_state["main_page"]
with st.container(key="main_navigation"):
    st.subheader("功能選單")
    for i, (column, name, icon) in enumerate(zip(st.columns(len(MAIN_PAGES), gap="small"), MAIN_PAGES, MAIN_ICONS)):
        with column:
            st.button(f"{icon} {name}", key=f"main_nav_button_{i}",
                      type="primary" if page == name else "secondary",
                      use_container_width=True, on_click=select_main_page, args=(name,))
    st.caption(f"目前頁面：{page}")
if page == "市值排行":
    live_board()
elif page == "成交金額前20名":
    try:
        from amount_ui import render
    except ImportError:
        st.error("請同步上傳 R51 更新包中的 volume_rank.py 與 amount_ui.py。")
    else:
        render()
elif page == "跌破半年線與年線":
    live_board(under_long_lines=True)
elif page == "三大法人買超前20名":
    show_institutional_ranking("buy")
elif page == "三大法人賣超前20名":
    show_institutional_ranking("sell")
elif page == "連續買超前20名":
    try:
        from consecutive_ui import render
    except ImportError:
        st.error("請同步上傳 R41 更新包中的 consecutive_buy.py 與 consecutive_ui.py。")
    else:
        render()
elif page == "歷年股利政策":
    try:
        from dividend_ui import render
    except ImportError:
        st.error("請同步上傳 R42 更新包中的 dividend_policy.py 與 dividend_ui.py。")
    else:
        render()

elif page == "股市焦點新聞":
    try:
        from news_ui import render
    except ImportError:
        st.error("請同步上傳 R45 更新包中的 market_news.py 與 news_ui.py。")
    else:
        render()

elif page == "外資買超前20名":
    try:
        from foreign_ui import render
    except ImportError:
        st.error("請同步上傳 R46 更新包中的 foreign_rank.py 與 foreign_ui.py。")
    else:
        render()
