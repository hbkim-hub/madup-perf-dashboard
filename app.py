# -*- coding: utf-8 -*-
"""
채널 x 앱스플라이어 통합 마케팅 대시보드
실행:  run_dashboard.bat  (더블클릭)  또는
       python -m streamlit run app.py
새 날짜 파일을 폴더에 넣고 브라우저에서 'R' 또는 새로고침하면 자동 반영됩니다.
"""
import streamlit as st
import pandas as pd
import plotly.express as px

import pipeline

st.set_page_config(page_title="마케팅 통합 대시보드", page_icon="📊", layout="wide")


@st.cache_data(ttl=60)
def load():
    return pipeline.build()


# ── 데이터 로드 ─────────────────────────────────────────────
df = load()
if df.empty:
    st.error("데이터가 없습니다. 폴더에 *_channel.csv 파일을 넣어주세요.")
    st.stop()

st.title("📊 마케팅 통합 대시보드")
c1, c2, c3 = st.columns([2, 2, 1])
c1.caption(f"기간: {df['일'].min():%Y-%m-%d} ~ {df['일'].max():%Y-%m-%d}")
c2.caption(f"총 {len(df):,} 행 · 파일 자동 통합")
if c3.button("🔄 데이터 새로고침"):
    st.cache_data.clear()
    st.rerun()

# ── 사이드바 필터 ───────────────────────────────────────────
st.sidebar.header("필터")
dmin, dmax = df["일"].min().date(), df["일"].max().date()
date_range = st.sidebar.date_input("날짜", (dmin, dmax), min_value=dmin, max_value=dmax)


def _multiselect(label, col):
    opts = sorted(df[col].dropna().unique().tolist())
    return st.sidebar.multiselect(label, opts, default=opts)


sel_channel = _multiselect("채널", "채널")
sel_campaign = _multiselect("캠페인", "캠페인")
sel_group = _multiselect("그룹", "그룹")

# ── 필터 적용 ──────────────────────────────────────────────
f = df.copy()
if isinstance(date_range, (list, tuple)) and len(date_range) == 2:
    start, end = pd.to_datetime(date_range[0]), pd.to_datetime(date_range[1])
    f = f[(f["일"] >= start) & (f["일"] <= end)]
f = f[f["채널"].isin(sel_channel) & f["캠페인"].isin(sel_campaign) & f["그룹"].isin(sel_group)]

if f.empty:
    st.warning("선택한 조건에 해당하는 데이터가 없습니다.")
    st.stop()


# ── KPI 카드 ───────────────────────────────────────────────
def agg_metrics(d):
    imp, clk, cost = d["노출"].sum(), d["클릭"].sum(), d["비용"].sum()
    signup, purch, rev = d["회원가입"].sum(), d["구매"].sum(), d["구매매출"].sum()
    return {
        "노출": imp, "클릭": clk, "비용": cost, "회원가입": signup,
        "구매": purch, "구매매출": rev,
        "CTR": clk / imp * 100 if imp else 0,
        "CPC": cost / clk if clk else 0,
        "CPA_구매": cost / purch if purch else 0,
        "ROAS": rev / cost * 100 if cost else 0,
    }


m = agg_metrics(f)
k = st.columns(5)
k[0].metric("총 비용", f"₩{m['비용']:,.0f}")
k[1].metric("총 구매매출", f"₩{m['구매매출']:,.0f}")
k[2].metric("ROAS", f"{m['ROAS']:,.0f}%")
k[3].metric("구매 CPA", f"₩{m['CPA_구매']:,.0f}")
k[4].metric("CTR", f"{m['CTR']:.2f}%")
k2 = st.columns(5)
k2[0].metric("노출", f"{m['노출']:,.0f}")
k2[1].metric("클릭", f"{m['클릭']:,.0f}")
k2[2].metric("회원가입", f"{m['회원가입']:,.0f}")
k2[3].metric("구매", f"{m['구매']:,.0f}")
k2[4].metric("CPC", f"₩{m['CPC']:,.0f}")

st.divider()

# ── 탭 구성 ────────────────────────────────────────────────
tab1, tab2, tab3, tab4 = st.tabs(["📈 추세", "🏆 채널·캠페인", "🎨 소재 분석", "📋 상세 데이터"])

with tab1:
    daily = f.groupby("일").apply(lambda d: pd.Series(agg_metrics(d))).reset_index()
    if len(daily) <= 1:
        st.info("추세 그래프는 날짜가 2일 이상일 때 의미가 있습니다. (현재 데이터는 하루)")
    metric_pick = st.selectbox("지표 선택", ["비용", "구매매출", "ROAS", "클릭", "노출", "구매", "CTR", "CPC"])
    fig = px.line(daily, x="일", y=metric_pick, markers=True, title=f"일별 {metric_pick} 추세")
    st.plotly_chart(fig, use_container_width=True)

with tab2:
    colA, colB = st.columns(2)
    ch_agg = f.groupby("채널").apply(lambda d: pd.Series(agg_metrics(d))).reset_index()
    figc = px.bar(ch_agg, x="채널", y="비용", color="채널", title="채널별 비용")
    colA.plotly_chart(figc, use_container_width=True)
    figr = px.bar(ch_agg, x="채널", y="ROAS", color="채널", title="채널별 ROAS(%)")
    colB.plotly_chart(figr, use_container_width=True)

    cmp_agg = f.groupby("캠페인").apply(lambda d: pd.Series(agg_metrics(d))).reset_index()
    cmp_agg = cmp_agg.sort_values("구매매출", ascending=False)
    figcmp = px.bar(cmp_agg, x="캠페인", y=["비용", "구매매출"], barmode="group",
                    title="캠페인별 비용 vs 구매매출")
    st.plotly_chart(figcmp, use_container_width=True)

with tab3:
    cr_agg = f.groupby("소재").apply(lambda d: pd.Series(agg_metrics(d))).reset_index()
    figsc = px.scatter(cr_agg, x="비용", y="구매매출", size="구매", color="ROAS",
                       hover_name="소재", title="소재별 효율 (버블=구매수, 색=ROAS)",
                       color_continuous_scale="RdYlGn")
    st.plotly_chart(figsc, use_container_width=True)
    st.subheader("소재 성과 순위 (ROAS 기준)")
    show = cr_agg.sort_values("ROAS", ascending=False)[
        ["소재", "비용", "구매매출", "ROAS", "구매", "CPA_구매", "CTR"]]
    st.dataframe(show.style.format({
        "비용": "₩{:,.0f}", "구매매출": "₩{:,.0f}", "ROAS": "{:,.0f}%",
        "CPA_구매": "₩{:,.0f}", "CTR": "{:.2f}%"}), use_container_width=True)

with tab4:
    st.caption("필터가 적용된 전체 원본+파생지표 데이터")
    st.dataframe(f, use_container_width=True)
    st.download_button("⬇ CSV 다운로드", f.to_csv(index=False).encode("utf-8-sig"),
                       "dashboard_export.csv", "text/csv")
