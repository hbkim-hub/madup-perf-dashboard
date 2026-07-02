import pandas as pd
import dashboard_logic as dl


def test_thresholds_defaults():
    assert dl.THRESHOLDS["roas_drop_pct"] == -30.0
    assert dl.THRESHOLDS["cost_spike_pct"] == 50.0
    assert dl.THRESHOLDS["match_fail_pct"] == 5.0
    assert dl.THRESHOLDS["low_volume_purchase"] == 1


def test_safe_div_zero_denominator():
    assert dl._safe_div(10, 0) is None
    assert dl._safe_div(10, 2) == 5


def test_apply_filters_by_channel(two_day_df):
    out = dl.apply_filters(two_day_df, channels=["구글"])
    assert set(out["채널"].unique()) == {"구글"}


def test_apply_filters_by_date(two_day_df):
    out = dl.apply_filters(two_day_df, start="2025-01-02", end="2025-01-02")
    assert (out["일"] == pd.Timestamp("2025-01-02")).all()


def test_apply_filters_none_returns_all(two_day_df):
    out = dl.apply_filters(two_day_df)
    assert len(out) == len(two_day_df)


def test_agg_metrics_roas_af(two_day_df):
    d1 = dl.apply_filters(two_day_df, start="2025-01-01", end="2025-01-01")
    m = dl.agg_metrics(d1)
    # 매출_af=30000+25000=55000, 비용=10000+5000=15000 → ROAS_AF=366.67
    assert m["비용"] == 15000
    assert m["매출_af"] == 55000
    assert round(m["ROAS_AF"], 2) == 366.67


def test_agg_metrics_zero_cost_returns_none():
    df = pd.DataFrame({
        "노출": [0], "클릭": [0], "비용": [0], "구매_af": [0], "구매매출_af": [0.0],
    })
    m = dl.agg_metrics(df)
    assert m["ROAS_AF"] is None
    assert m["CTR"] is None


def test_daily_metrics_sorted_two_rows(two_day_df):
    daily = dl.daily_metrics(two_day_df)
    assert list(daily["일"]) == [pd.Timestamp("2025-01-01"), pd.Timestamp("2025-01-02")]
    assert len(daily) == 2


def test_pct_change_basic():
    assert dl._pct_change(100, 150) == 50.0
    assert dl._pct_change(100, 70) == -30.0


def test_pct_change_zero_base_none():
    assert dl._pct_change(0, 50) is None


def test_compute_deltas_two_days(two_day_df):
    daily = dl.daily_metrics(two_day_df)
    # day1 비용=15000, day2 비용=25200 → +68%
    res = dl.compute_deltas(daily, "비용")
    assert res["value"] == 25200
    assert round(res["vs_prev_pct"]) == 68


def test_compute_deltas_single_day_none(two_day_df):
    d1 = dl.apply_filters(two_day_df, start="2025-01-01", end="2025-01-01")
    daily = dl.daily_metrics(d1)
    res = dl.compute_deltas(daily, "비용")
    assert res["vs_prev_pct"] is None
    assert res["vs_7d_avg_pct"] is None


def test_join_match_fail_rate():
    df = pd.DataFrame({"구매매출_af": [1.0, None, None, 4.0]})
    assert dl.join_match_fail_rate(df) == 50.0


def test_low_volume_creatives(two_day_df):
    # IMG_a: 구매_af=10+3=13, IMG_b: 5+6=11 → 둘 다 1 초과 → 소량 없음
    assert dl.low_volume_creatives(two_day_df) == []
    tiny = pd.DataFrame({"소재": ["x"], "구매_af": [1]})
    assert dl.low_volume_creatives(tiny) == ["x"]


def test_dod_change_by_channel(two_day_df):
    changes = dl.dod_change_by(two_day_df, "채널", "비용")
    # 구글 비용 10000→20000 = +100%
    assert round(changes["구글"]) == 100


def test_detect_flags_cost_spike(two_day_df):
    flags = dl.detect_flags(two_day_df)
    types = [f["type"] for f in flags]
    # 구글 비용 +100% (>50) → cost_spike, 구글 ROAS 급락 → roas_drop
    assert "cost_spike" in types
    assert "roas_drop" in types


def test_detect_flags_match_fail():
    df = pd.DataFrame({
        "일": pd.to_datetime(["2025-01-01", "2025-01-01"]),
        "채널": ["구글", "구글"], "캠페인": ["c", "c"], "그룹": ["g", "g"],
        "소재": ["s1", "s2"], "노출": [1, 1], "클릭": [1, 1], "비용": [1, 1],
        "구매_af": [0, 0], "구매매출_af": [None, None], "ROAS_AF": [None, None],
    })
    flags = dl.detect_flags(df)
    assert any(f["type"] == "match_fail" for f in flags)


def test_detect_fatigue_declining():
    rows = []
    for i, revenue in enumerate([500, 400, 300]):  # 비용=1 고정 → ROAS_AF 3일 연속 하락(50000→40000→30000)
        rows.append((pd.Timestamp("2025-01-01") + pd.Timedelta(days=i),
                     "s_decline", revenue))
    for i, revenue in enumerate([300, 400, 500]):  # 상승
        rows.append((pd.Timestamp("2025-01-01") + pd.Timedelta(days=i),
                     "s_up", revenue))
    df = pd.DataFrame(rows, columns=["일", "소재", "구매매출_af"])
    df["노출"] = 1; df["클릭"] = 1; df["비용"] = 1; df["구매_af"] = 5
    result = dl.detect_fatigue(df)
    assert "s_decline" in result
    assert "s_up" not in result


def test_detect_fatigue_too_few_points(two_day_df):
    # 2일치 < min_points(3) → 아무도 피로 판정 안 됨
    assert dl.detect_fatigue(two_day_df) == []


def test_rank_creatives_excludes_low_volume():
    rows = [
        ("2025-01-01", "big", 1000, 100, 10000, 20, 60000),
        ("2025-01-01", "tiny", 100, 10, 1000, 1, 9999),  # 구매_af=1 → 제외
    ]
    cols = ["일", "소재", "노출", "클릭", "비용", "구매_af", "구매매출_af"]
    df = pd.DataFrame(rows, columns=cols)
    ranked, excluded = dl.rank_creatives(df)
    assert list(ranked["소재"]) == ["big"]
    assert list(excluded["소재"]) == ["tiny"]


def test_rank_creatives_sorted_by_roas():
    rows = [
        ("2025-01-01", "low", 1000, 100, 10000, 10, 20000),   # ROAS 200
        ("2025-01-01", "high", 1000, 100, 10000, 10, 80000),  # ROAS 800
    ]
    cols = ["일", "소재", "노출", "클릭", "비용", "구매_af", "구매매출_af"]
    df = pd.DataFrame(rows, columns=cols)
    ranked, _ = dl.rank_creatives(df)
    assert list(ranked["소재"]) == ["high", "low"]
