# -*- coding: utf-8 -*-
"""데일리 퍼포먼스 대시보드 (데일리 브리핑 / 채널 / 소재 / 상세 4탭).
실행: run_dashboard.bat  또는  python -m streamlit run app.py
"""
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

import pipeline
import dashboard_logic as dl

st.set_page_config(page_title="데일리 퍼포먼스 대시보드", page_icon="📊", layout="wide")

PRESETS = {"어제": 1, "최근 7일": 7, "최근 28일": 28, "전체": None}


@st.cache_data(ttl=60)
def load():
    return pipeline.build()


def _fmt(v, kind=""):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "-"
    if kind == "won":
        return f"₩{v:,.0f}"
    if kind == "pct":
        return f"{v:,.1f}%"
    return f"{v:,.0f}"


def _delta_str(pct):
    if pct is None:
        return None
    return f"{pct:+.0f}%"


df = load()
if df.empty:
    st.error("데이터가 없습니다. data/channel/ 에 CSV를 넣어주세요.")
    st.stop()

st.title("📊 데일리 퍼포먼스 대시보드")
n_days = df["일"].nunique()
top = st.columns([2, 2, 2, 1])
top[0].caption(f"기간: {df['일'].min():%Y-%m-%d} ~ {df['일'].max():%Y-%m-%d} ({n_days}일)")
top[1].caption("ROAS 기준: **AF 실측** (source of truth)")
top[2].caption("정확도: 정확 (원본 합산)")
if top[3].button("🔄 새로고침"):
    st.cache_data.clear()
    st.rerun()

# ── 사이드바 필터 ──
st.sidebar.header("필터")
preset = st.sidebar.radio("기간", list(PRESETS.keys()), index=1)
dmax = df["일"].max()
days = PRESETS[preset]
start = None if days is None else (dmax - pd.Timedelta(days=days - 1))


def _ms(label, col):
    opts = sorted(df[col].dropna().unique().tolist())
    return st.sidebar.multiselect(label, opts, default=opts)


sel_ch = _ms("채널", "채널")
sel_cmp = _ms("캠페인", "캠페인")
sel_grp = _ms("그룹", "그룹")

f = dl.apply_filters(df, start=start, end=dmax, channels=sel_ch, campaigns=sel_cmp, groups=sel_grp)
if f.empty:
    st.warning("선택 조건에 해당하는 데이터가 없습니다.")
    st.stop()

single_day = f["일"].nunique() < 2
daily = dl.daily_metrics(f)

tab0, tab1, tab2, tab3 = st.tabs(["🏠 데일리 브리핑", "📊 채널", "🎨 소재", "📋 상세"])

# ── 탭 0: 데일리 브리핑 ──
with tab0:
    cards = [("비용", "won"), ("매출_af", "won"), ("ROAS_AF", "pct"), ("구매_af", "num")]
    cols = st.columns(4)
    labels = {"비용": "총 비용", "매출_af": "매출(AF)", "ROAS_AF": "ROAS_AF", "구매_af": "구매(AF)"}
    for col, (key, kind) in zip(cols, cards):
        d = dl.compute_deltas(daily, key)
        col.metric(labels[key], _fmt(d["value"], kind), _delta_str(d["vs_prev_pct"]))
        col.caption(f"vs 7일평균 {_delta_str(d['vs_7d_avg_pct']) or '-'}")

    st.subheader("추세")
    if single_day:
        st.info("추세선은 데이터가 2일 이상일 때 표시됩니다. (현재 1일)")
    else:
        fig = go.Figure()
        fig.add_bar(x=daily["일"], y=daily["비용"], name="비용", yaxis="y2", opacity=0.3)
        fig.add_trace(go.Scatter(x=daily["일"], y=daily["ROAS_AF"], name="ROAS_AF", mode="lines+markers"))
        fig.update_layout(yaxis=dict(title="ROAS_AF(%)"),
                          yaxis2=dict(title="비용", overlaying="y", side="right"),
                          legend=dict(orientation="h"))
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("⚠️ 이상 플래그")
    flags = dl.detect_flags(f)
    if not flags:
        st.success("이상 없음 ✅")
    else:
        icon = {"high": "🔴", "mid": "🟠", "info": "🔵"}
        for fl in flags:
            st.write(f"{icon.get(fl['severity'], '•')} {fl['message']}")

# ── 탭 1: 채널 ──
with tab1:
    latest_day = f[f["일"] == f["일"].max()]
    ch_rows = []
    for ch, g in latest_day.groupby("채널"):
        m = dl.agg_metrics(g)
        m["채널"] = ch
        ch_rows.append(m)
    ch_df = pd.DataFrame(ch_rows)
    c = st.columns(2)
    c[0].plotly_chart(px.bar(ch_df, x="채널", y="비용", color="채널", title="채널별 비용(최신일)"),
                      use_container_width=True)
    c[1].plotly_chart(px.bar(ch_df, x="채널", y="ROAS_AF", color="채널", title="채널별 ROAS_AF(최신일)"),
                      use_container_width=True)
    if not single_day:
        ch_daily = []
        for ch, g in f.groupby("채널"):
            dd = dl.daily_metrics(g)
            dd["채널"] = ch
            ch_daily.append(dd)
        ch_daily = pd.concat(ch_daily, ignore_index=True)
        st.plotly_chart(px.line(ch_daily, x="일", y="ROAS_AF", color="채널", markers=True,
                                title="채널별 ROAS_AF 추세"), use_container_width=True)

# ── 탭 2: 소재 ──
with tab2:
    ranked, excluded = dl.rank_creatives(f)
    if not ranked.empty:
        st.plotly_chart(px.scatter(ranked, x="비용", y="매출_af", size="구매_af", color="ROAS_AF",
                                    hover_name="소재", color_continuous_scale="RdYlGn",
                                    title="소재 효율 (버블=구매, 색=ROAS_AF)"),
                        use_container_width=True)
    st.subheader("소재 순위 (ROAS_AF · 구매 1건 이하 제외)")
    st.dataframe(ranked[["소재", "비용", "매출_af", "ROAS_AF", "구매_af"]], use_container_width=True)
    if not excluded.empty:
        st.caption(f"🔵 소량 제외 소재 {len(excluded)}개 (구매 ≤ {dl.THRESHOLDS['low_volume_purchase']})")
        st.dataframe(excluded[["소재", "비용", "매출_af", "구매_af"]], use_container_width=True)
    if not single_day:
        fatigued = dl.detect_fatigue(f)
        if fatigued:
            st.warning("피로도 감지(ROAS 3시점 연속 하락): " + ", ".join(fatigued))

# ── 탭 3: 상세 ──
with tab3:
    st.dataframe(f, use_container_width=True)
    st.download_button("⬇ CSV 다운로드", f.to_csv(index=False).encode("utf-8-sig"),
                       "dashboard_export.csv", "text/csv")
