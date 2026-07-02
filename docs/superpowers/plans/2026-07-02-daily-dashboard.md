# 데일리 퍼포먼스 대시보드 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 기존 `app.py`(Streamlit)를 A+B 합본 구조(데일리 브리핑 / 채널 / 소재 / 상세 4탭)로 개편하고, 재사용·테스트 가능한 순수 로직을 `dashboard_logic.py`로 분리한다.

**Architecture:** 순수 데이터 로직(필터·집계·델타·플래그·피로도·순위)을 `dashboard_logic.py`에 두고 pytest로 단위 테스트한다. `app.py`는 그 로직을 호출해 4개 탭을 그리는 Streamlit UI 껍데기만 담당한다. 데이터 로드/조인은 기존 `pipeline.py`(DuckDB)를 그대로 사용한다.

**Tech Stack:** Python 3.13, Streamlit, pandas, plotly, DuckDB(기존), pytest(신규, 테스트용).

## Global Constraints

- 실행 파이썬: `C:\Users\MADUP\AppData\Local\Programs\Python\Python313\python.exe` (PATH에 없을 수 있음 → `python -m ...` 형태로 호출)
- ROAS는 **AF 실측 기준 고정**: `ROAS_AF = 구매매출_af 합 ÷ 비용 합 × 100`. 매체 ROAS는 참고 표기만.
- 분모 0 → `None` 반환 (에러/무한대 금지).
- 소량 데이터: **구매(af) 1건 이하 소재는 ROAS 순위에서 제외** (표시는 하되 별도).
- 이상 플래그 기본 임계치: ROAS 전일比 −30% 이하 / 비용 전일比 +50% 이상 / 조인 매칭 실패율 5% 초과 / 구매 ≤ 1.
- 데이터가 하루치뿐이어도 앱이 깨지지 않아야 한다(델타·추세·플래그는 "비교 기준 없음" 처리).
- 조인 실패 판정: `pipeline.build()`는 LEFT JOIN이라 미매칭 채널 행의 `구매매출_af`가 NaN → 이 비율로 매칭 실패율 계산.
- 컬럼명·소재/그룹 표기는 `CLAUDE.md`, `docs/naming-convention.md` 준수.
- **git**: 이 폴더는 git 저장소가 아니다. Task 0에서 `git init`을 하면 이후 커밋 단계가 동작한다. git을 쓰지 않으려면 각 태스크의 **Step: Commit**을 건너뛰어도 된다(플랜의 나머지는 그대로 유효).

---

## File Structure

- Create: `dashboard_logic.py` — 순수 함수 + `THRESHOLDS` 상수. Streamlit/plotly import 없음(테스트 용이).
- Create: `tests/test_dashboard_logic.py` — pytest 단위 테스트.
- Create: `tests/conftest.py` — 공용 픽스처(합성 DataFrame).
- Modify: `app.py` — 4탭 구조로 전면 재작성. `dashboard_logic`의 함수 호출 + plotly 렌더.
- 변경 없음: `pipeline.py`, `export_roas.py`, `run_dashboard.bat`.

---

## Task 0: 환경 준비 (pytest 설치 + 테스트 폴더 + git 선택)

**Files:**
- Create: `tests/__init__.py` (빈 파일)

- [ ] **Step 1: pytest 설치**

Run:
```bash
python -m pip install --quiet pytest
```
Expected: 에러 없이 종료(설치 완료).

- [ ] **Step 2: pytest 동작 확인**

Run:
```bash
python -m pytest --version
```
Expected: `pytest 8.x.x` 형태 버전 출력.

- [ ] **Step 3: 테스트 폴더 생성**

`tests/__init__.py`를 빈 내용으로 생성.

- [ ] **Step 4: (선택) git 초기화**

git으로 커밋을 남기려면:
```bash
git init
git add -A
git commit -m "chore: snapshot before dashboard rework"
```
Expected: 초기 커밋 생성. (git 미사용 시 이 스텝과 이후 모든 Commit 스텝 생략)

---

## Task 1: THRESHOLDS 상수 + apply_filters

**Files:**
- Create: `dashboard_logic.py`
- Test: `tests/test_dashboard_logic.py`
- Create: `tests/conftest.py`

**Interfaces:**
- Produces:
  - `THRESHOLDS: dict` — 키: `roas_drop_pct`(-30.0), `cost_spike_pct`(50.0), `match_fail_pct`(5.0), `low_volume_purchase`(1)
  - `apply_filters(df, start=None, end=None, channels=None, campaigns=None, groups=None) -> pd.DataFrame`
  - `_safe_div(a, b) -> float | None`

- [ ] **Step 1: 공용 픽스처 작성**

`tests/conftest.py`:
```python
import pandas as pd
import pytest


@pytest.fixture
def two_day_df():
    """2일치 합성 데이터. 채널 2개(구글/네이버), 소재 2개."""
    rows = [
        # 일, 채널, 캠페인, 그룹, 소재, 노출, 클릭, 비용, 구매_af, 구매매출_af, ROAS_AF
        ("2025-01-01", "구글", "GGL_CMP_01_A", "논타겟", "IMG_a_겨울_S_v1", 1000, 100, 10000, 10, 30000, None),
        ("2025-01-01", "네이버", "NVR_CMP_01_A", "논타겟", "IMG_b_겨울_S_v1", 500, 50, 5000, 5, 25000, None),
        ("2025-01-02", "구글", "GGL_CMP_01_A", "논타겟", "IMG_a_겨울_S_v1", 1200, 120, 20000, 3, 6000, None),
        ("2025-01-02", "네이버", "NVR_CMP_01_A", "논타겟", "IMG_b_겨울_S_v1", 600, 60, 5200, 6, 30000, None),
    ]
    cols = ["일", "채널", "캠페인", "그룹", "소재", "노출", "클릭", "비용", "구매_af", "구매매출_af", "ROAS_AF"]
    df = pd.DataFrame(rows, columns=cols)
    df["일"] = pd.to_datetime(df["일"])
    return df
```

- [ ] **Step 2: 실패하는 테스트 작성**

`tests/test_dashboard_logic.py`:
```python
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
```

- [ ] **Step 3: 실패 확인**

Run:
```bash
python -m pytest tests/test_dashboard_logic.py -v
```
Expected: FAIL — `ModuleNotFoundError: No module named 'dashboard_logic'`

- [ ] **Step 4: 최소 구현**

`dashboard_logic.py`:
```python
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
```

- [ ] **Step 5: 통과 확인**

Run:
```bash
python -m pytest tests/test_dashboard_logic.py -v
```
Expected: 5 passed.

- [ ] **Step 6: Commit**

```bash
git add dashboard_logic.py tests/
git commit -m "feat(dashboard): THRESHOLDS + apply_filters with tests"
```

---

## Task 2: agg_metrics + daily_metrics

**Files:**
- Modify: `dashboard_logic.py`
- Test: `tests/test_dashboard_logic.py`

**Interfaces:**
- Consumes: `_safe_div`
- Produces:
  - `agg_metrics(df) -> dict` — 키: `노출, 클릭, 비용, 구매_af, 매출_af, ROAS_AF, CTR, CPC, CPA_구매_af`. 분모 0이면 해당 지표 `None`. NaN은 합산에서 제외(pandas sum 기본).
  - `daily_metrics(df) -> pd.DataFrame` — `일`로 그룹, 일자 오름차순. 컬럼: `일` + agg_metrics 키들.

- [ ] **Step 1: 실패하는 테스트 작성 (파일 하단에 추가)**

```python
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
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/test_dashboard_logic.py -k "agg_metrics or daily_metrics" -v`
Expected: FAIL — `AttributeError: module 'dashboard_logic' has no attribute 'agg_metrics'`

- [ ] **Step 3: 최소 구현 (dashboard_logic.py에 추가)**

```python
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
```

- [ ] **Step 4: 통과 확인**

Run: `python -m pytest tests/test_dashboard_logic.py -v`
Expected: 8 passed.

- [ ] **Step 5: Commit**

```bash
git add dashboard_logic.py tests/test_dashboard_logic.py
git commit -m "feat(dashboard): agg_metrics + daily_metrics"
```

---

## Task 3: compute_deltas (vs 전일 / vs 7일 평균)

**Files:**
- Modify: `dashboard_logic.py`
- Test: `tests/test_dashboard_logic.py`

**Interfaces:**
- Consumes: `daily_metrics`
- Produces:
  - `_pct_change(base, cur) -> float | None`
  - `compute_deltas(daily, metric) -> dict` — 키: `value, vs_prev_pct, vs_7d_avg_pct`. daily 1행이면 두 델타 `None`. base가 0/NaN/None이면 `None`.

- [ ] **Step 1: 실패하는 테스트 작성**

```python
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
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/test_dashboard_logic.py -k "pct_change or compute_deltas" -v`
Expected: FAIL — `has no attribute '_pct_change'`

- [ ] **Step 3: 최소 구현**

```python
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
```

- [ ] **Step 4: 통과 확인**

Run: `python -m pytest tests/test_dashboard_logic.py -v`
Expected: 12 passed.

- [ ] **Step 5: Commit**

```bash
git add dashboard_logic.py tests/test_dashboard_logic.py
git commit -m "feat(dashboard): compute_deltas vs prev/7d"
```

---

## Task 4: 조인 실패율 + 소량 소재 + detect_flags

**Files:**
- Modify: `dashboard_logic.py`
- Test: `tests/test_dashboard_logic.py`

**Interfaces:**
- Consumes: `daily_metrics`, `_pct_change`, `THRESHOLDS`
- Produces:
  - `join_match_fail_rate(df) -> float` — `구매매출_af`가 NaN인 행 비율(%). 빈 df면 0.0.
  - `low_volume_creatives(df, threshold=None) -> list[str]` — 구매_af 합 ≤ threshold 인 소재명.
  - `dod_change_by(df, dim, metric) -> dict` — dim 값별 최신일 vs 직전일 metric % 변화(2일 미만이면 키 제외).
  - `detect_flags(df, thresholds=None) -> list[dict]` — 각 dict: `type, severity, message`.

- [ ] **Step 1: 실패하는 테스트 작성**

```python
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
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/test_dashboard_logic.py -k "join_match or low_volume or dod or detect_flags" -v`
Expected: FAIL — `has no attribute 'join_match_fail_rate'`

- [ ] **Step 3: 최소 구현**

```python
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
```

- [ ] **Step 4: 통과 확인**

Run: `python -m pytest tests/test_dashboard_logic.py -v`
Expected: 18 passed.

- [ ] **Step 5: Commit**

```bash
git add dashboard_logic.py tests/test_dashboard_logic.py
git commit -m "feat(dashboard): detect_flags + match-fail + low-volume"
```

---

## Task 5: detect_fatigue (피로도 감지)

**Files:**
- Modify: `dashboard_logic.py`
- Test: `tests/test_dashboard_logic.py`

**Interfaces:**
- Consumes: `daily_metrics`
- Produces: `detect_fatigue(df, min_points=3) -> list[str]` — ROAS_AF가 최근 `min_points`개 시점 연속 하락한 소재명. 시점 수가 `min_points` 미만인 소재는 제외.

- [ ] **Step 1: 실패하는 테스트 작성**

```python
def test_detect_fatigue_declining():
    rows = []
    for i, roas in enumerate([500, 400, 300]):  # 3일 연속 하락
        rows.append((pd.Timestamp("2025-01-01") + pd.Timedelta(days=i),
                     "s_decline", 100, roas))
    for i, roas in enumerate([300, 400, 500]):  # 상승
        rows.append((pd.Timestamp("2025-01-01") + pd.Timedelta(days=i),
                     "s_up", 100, roas))
    df = pd.DataFrame(rows, columns=["일", "소재", "구매매출_af", "ROAS_AF"])
    df["노출"] = 1; df["클릭"] = 1; df["비용"] = 1; df["구매_af"] = 5
    result = dl.detect_fatigue(df)
    assert "s_decline" in result
    assert "s_up" not in result


def test_detect_fatigue_too_few_points(two_day_df):
    # 2일치 < min_points(3) → 아무도 피로 판정 안 됨
    assert dl.detect_fatigue(two_day_df) == []
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/test_dashboard_logic.py -k fatigue -v`
Expected: FAIL — `has no attribute 'detect_fatigue'`

- [ ] **Step 3: 최소 구현**

```python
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
```

- [ ] **Step 4: 통과 확인**

Run: `python -m pytest tests/test_dashboard_logic.py -v`
Expected: 20 passed.

- [ ] **Step 5: Commit**

```bash
git add dashboard_logic.py tests/test_dashboard_logic.py
git commit -m "feat(dashboard): detect_fatigue"
```

---

## Task 6: rank_creatives (소량 제외 순위)

**Files:**
- Modify: `dashboard_logic.py`
- Test: `tests/test_dashboard_logic.py`

**Interfaces:**
- Consumes: `agg_metrics`, `THRESHOLDS`
- Produces: `rank_creatives(df, threshold=None) -> tuple[pd.DataFrame, pd.DataFrame]` — `(ranked, excluded)`. ranked는 구매_af > threshold 인 소재를 ROAS_AF 내림차순. excluded는 구매_af ≤ threshold. 두 df 모두 컬럼: `소재` + agg_metrics 키들.

- [ ] **Step 1: 실패하는 테스트 작성**

```python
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
```

- [ ] **Step 2: 실패 확인**

Run: `python -m pytest tests/test_dashboard_logic.py -k rank_creatives -v`
Expected: FAIL — `has no attribute 'rank_creatives'`

- [ ] **Step 3: 최소 구현**

```python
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
```

- [ ] **Step 4: 통과 확인**

Run: `python -m pytest tests/test_dashboard_logic.py -v`
Expected: 22 passed.

- [ ] **Step 5: Commit**

```bash
git add dashboard_logic.py tests/test_dashboard_logic.py
git commit -m "feat(dashboard): rank_creatives with low-volume exclusion"
```

---

## Task 7: app.py 4탭 구조로 재작성 + 스모크 검증

**Files:**
- Modify: `app.py` (전면 교체)

**Interfaces:**
- Consumes: `pipeline.build`, `dashboard_logic`의 `apply_filters, agg_metrics, daily_metrics, compute_deltas, detect_flags, detect_fatigue, rank_creatives, THRESHOLDS`

- [ ] **Step 1: app.py 전면 교체**

`app.py` 전체 내용:
```python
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
```

- [ ] **Step 2: import 정상 여부 확인 (구문 오류 조기 발견)**

Run:
```bash
python -c "import ast; ast.parse(open('app.py', encoding='utf-8').read()); print('syntax OK')"
```
Expected: `syntax OK`

- [ ] **Step 3: 앱 헤드리스 기동 + HTTP 200 스모크 테스트**

Run:
```bash
python -m streamlit run app.py --server.headless true --server.port 8761 &
sleep 12
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8761
```
Expected: `200`

- [ ] **Step 4: 서버 로그에 예외 없는지 확인 후 종료**

Run:
```bash
curl -s http://localhost:8761/healthz -o /dev/null -w "health:%{http_code}\n"
pkill -f "streamlit run" || taskkill //F //IM streamlit.exe
```
Expected: 로그에 Traceback 없음. (기동 로그는 별도 확인)

- [ ] **Step 5: 전체 테스트 재실행 (회귀 확인)**

Run:
```bash
python -m pytest tests/ -v
```
Expected: 22 passed.

- [ ] **Step 6: 2일치 데이터로 실제 렌더 검증**

`data/channel/`, `data/appsflyer/`의 기존 파일을 복사해 날짜만 `2025-01-02`로 바꾼 파일을 각각 추가한 뒤 앱을 다시 기동해, 데일리 브리핑의 델타·추세선·플래그가 표시되는지 육안 확인. (검증 후 임시 파일 삭제 여부는 사용자 판단)

- [ ] **Step 7: Commit**

```bash
git add app.py
git commit -m "feat(dashboard): rebuild app.py into 4-tab briefing/channel/creative/detail"
```

---

## Self-Review 결과

**Spec coverage:**
- 탭0 브리핑(스코어카드+델타+추세+플래그) → Task 2·3·4 + Task 7 탭0 ✅
- 탭1 채널(스냅샷+추세+비중) → Task 7 탭1 ✅ (예산 비중은 비용 막대로 대체 표현)
- 탭2 소재(스캐터+순위+피로도+소량 제외) → Task 5·6 + Task 7 탭2 ✅
- 탭3 상세+다운로드 → Task 7 탭3 ✅
- 이상 플래그 임계치 4종 → Task 4 ✅
- 1일치 방어 → Task 3(델타 None) + Task 7(single_day 분기) ✅
- ROAS_AF 고정 → agg_metrics가 구매매출_af만 사용 ✅

**Placeholder scan:** 모든 스텝에 실제 코드/명령 포함. "적절한 처리" 류 표현 없음. ✅

**Type consistency:** `agg_metrics` 키(`매출_af, ROAS_AF, 구매_af` 등)를 `rank_creatives`·`daily_metrics`·app.py에서 동일 사용. `compute_deltas` 반환 키(`value, vs_prev_pct, vs_7d_avg_pct`)를 app.py에서 동일 참조. ✅

**남은 참고:** 예산 비중(점유율 파이)은 YAGNI로 비용 막대로 갈음. 필요 시 후속 태스크로 추가.
