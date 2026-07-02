# -*- coding: utf-8 -*-
"""대시보드 순수 로직 (Streamlit/plotly 비의존, 테스트 가능)."""
import pandas as pd

THRESHOLDS = {
    "roas_drop_pct": -30.0,    # ROAS 전일 대비 % 이하이면 급락
    "cost_spike_pct": 50.0,    # 비용 전일 대비 % 이상이면 급증
    "match_fail_pct": 5.0,     # 조인 매칭 실패율 초과 시 경보
    "low_volume_purchase": 1,  # 구매(af) 이하이면 소량 → 순위 제외
}


def _safe_div(a, b):
    if b is None or b == 0 or pd.isna(b):
        return None
    return a / b


def apply_filters(df, start=None, end=None, channels=None, campaigns=None, groups=None):
    out = df
    if start is not None:
        out = out[out["일"] >= pd.Timestamp(start)]
    if end is not None:
        out = out[out["일"] <= pd.Timestamp(end)]
    if channels:
        out = out[out["채널"].isin(channels)]
    if campaigns:
        out = out[out["캠페인"].isin(campaigns)]
    if groups:
        out = out[out["그룹"].isin(groups)]
    return out


def agg_metrics(df):
    노출 = df["노출"].sum()
    클릭 = df["클릭"].sum()
    비용 = df["비용"].sum()
    구매_af = df["구매_af"].sum()
    매출_af = df["구매매출_af"].sum()
    return {
        "노출": 노출, "클릭": 클릭, "비용": 비용,
        "구매_af": 구매_af, "매출_af": 매출_af,
        "ROAS_AF": _safe_div(매출_af * 100.0, 비용),
        "CTR": _safe_div(클릭 * 100.0, 노출),
        "CPC": _safe_div(비용, 클릭),
        "CPA_구매_af": _safe_div(비용, 구매_af),
    }


def daily_metrics(df):
    rows = []
    for day, g in df.groupby("일"):
        m = agg_metrics(g)
        m["일"] = day
        rows.append(m)
    if not rows:
        return pd.DataFrame(columns=["일", "노출", "클릭", "비용", "구매_af", "매출_af",
                                     "ROAS_AF", "CTR", "CPC", "CPA_구매_af"])
    return pd.DataFrame(rows).sort_values("일").reset_index(drop=True)


def _pct_change(base, cur):
    if base is None or cur is None or pd.isna(base) or pd.isna(cur) or base == 0:
        return None
    return (cur - base) / base * 100.0


def compute_deltas(daily, metric):
    if len(daily) == 0 or metric not in daily.columns:
        return {"value": None, "vs_prev_pct": None, "vs_7d_avg_pct": None}
    value = daily.iloc[-1][metric]
    vs_prev = None
    vs_7d = None
    if len(daily) >= 2:
        vs_prev = _pct_change(daily.iloc[-2][metric], value)
        window = daily.iloc[-8:-1][metric]  # 직전 최대 7일
        vs_7d = _pct_change(window.mean(), value)
    return {"value": value, "vs_prev_pct": vs_prev, "vs_7d_avg_pct": vs_7d}


def join_match_fail_rate(df):
    if len(df) == 0:
        return 0.0
    miss = df["구매매출_af"].isna().sum()
    return miss / len(df) * 100.0


def low_volume_creatives(df, threshold=None):
    thr = THRESHOLDS["low_volume_purchase"] if threshold is None else threshold
    agg = df.groupby("소재", as_index=False)["구매_af"].sum()
    return agg[agg["구매_af"] <= thr]["소재"].tolist()


def dod_change_by(df, dim, metric):
    result = {}
    for val, g in df.groupby(dim):
        daily = daily_metrics(g)
        if len(daily) >= 2:
            result[val] = _pct_change(daily.iloc[-2][metric], daily.iloc[-1][metric])
    return result


def detect_flags(df, thresholds=None):
    t = thresholds or THRESHOLDS
    flags = []
    fail = join_match_fail_rate(df)
    if fail > t["match_fail_pct"]:
        flags.append({"type": "match_fail", "severity": "high",
                      "message": f"조인 매칭 실패율 {fail:.1f}% (기준 {t['match_fail_pct']}%)"})
    for ch, pct in dod_change_by(df, "채널", "ROAS_AF").items():
        if pct is not None and pct <= t["roas_drop_pct"]:
            flags.append({"type": "roas_drop", "severity": "high",
                          "message": f"[{ch}] ROAS 전일 대비 {pct:.0f}%"})
    for ch, pct in dod_change_by(df, "채널", "비용").items():
        if pct is not None and pct >= t["cost_spike_pct"]:
            flags.append({"type": "cost_spike", "severity": "mid",
                          "message": f"[{ch}] 비용 전일 대비 +{pct:.0f}%"})
    low = low_volume_creatives(df, t["low_volume_purchase"])
    if low:
        flags.append({"type": "low_volume", "severity": "info",
                      "message": f"구매 {t['low_volume_purchase']}건 이하 소재 {len(low)}개 (순위 제외)"})
    return flags


def detect_fatigue(df, min_points=3):
    fatigued = []
    for cr, g in df.groupby("소재"):
        daily = daily_metrics(g).dropna(subset=["ROAS_AF"])
        if len(daily) < min_points:
            continue
        recent = daily["ROAS_AF"].tail(min_points).tolist()
        if all(recent[i] > recent[i + 1] for i in range(len(recent) - 1)):
            fatigued.append(cr)
    return fatigued


def rank_creatives(df, threshold=None):
    thr = THRESHOLDS["low_volume_purchase"] if threshold is None else threshold
    rows = []
    for cr, g in df.groupby("소재"):
        m = agg_metrics(g)
        m["소재"] = cr
        rows.append(m)
    agg = pd.DataFrame(rows)
    if agg.empty:
        return agg, agg
    ranked = agg[agg["구매_af"] > thr].sort_values("ROAS_AF", ascending=False).reset_index(drop=True)
    excluded = agg[agg["구매_af"] <= thr].reset_index(drop=True)
    return ranked, excluded
