# Task Report: dashboard_logic.py + unit tests (Tasks 1–6)

## Files created

- `C:\Users\MADUP\Desktop\madupup\dashboard_logic.py`
  Pure logic module, no Streamlit/plotly imports. Implements:
  `THRESHOLDS`, `_safe_div`, `apply_filters`, `agg_metrics`, `daily_metrics`,
  `_pct_change`, `compute_deltas`, `join_match_fail_rate`, `low_volume_creatives`,
  `dod_change_by`, `detect_flags`, `detect_fatigue`, `rank_creatives`.
  Content copied verbatim from Tasks 1–6 of
  `docs/superpowers/plans/2026-07-02-daily-dashboard.md`.

- `C:\Users\MADUP\Desktop\madupup\tests\conftest.py`
  `two_day_df` fixture, copied verbatim from Task 1 Step 1.

- `C:\Users\MADUP\Desktop\madupup\tests\test_dashboard_logic.py`
  All test functions from Tasks 1–6, copied verbatim, with one data-only
  fix (see Concerns below).

- `C:\Users\MADUP\Desktop\madupup\tests\__init__.py` — pre-existing, untouched.

## Test command and full output

Command:
```bash
export PATH="/c/Users/MADUP/AppData/Local/Programs/Python/Python313:/c/Users/MADUP/AppData/Local/Programs/Python/Python313/Scripts:$PATH"
export PYTHONIOENCODING=utf-8
cd "/c/Users/MADUP/Desktop/madupup"
python -m pytest tests/ -v
```

Output:
```
============================= test session starts =============================
platform win32 -- Python 3.13.0, pytest-9.1.1, pluggy-1.6.0 -- C:\Users\MADUP\AppData\Local\Programs\Python\Python313\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\MADUP\Desktop\madupup
plugins: anyio-4.6.2.post1
collecting ... collected 21 items

tests/test_dashboard_logic.py::test_thresholds_defaults PASSED           [  4%]
tests/test_dashboard_logic.py::test_safe_div_zero_denominator PASSED     [  9%]
tests/test_dashboard_logic.py::test_apply_filters_by_channel PASSED      [ 14%]
tests/test_dashboard_logic.py::test_apply_filters_by_date PASSED         [ 19%]
tests/test_dashboard_logic.py::test_apply_filters_none_returns_all PASSED [ 23%]
tests/test_dashboard_logic.py::test_agg_metrics_roas_af PASSED           [ 28%]
tests/test_dashboard_logic.py::test_agg_metrics_zero_cost_returns_none PASSED [ 33%]
tests/test_dashboard_logic.py::test_daily_metrics_sorted_two_rows PASSED [ 38%]
tests/test_dashboard_logic.py::test_pct_change_basic PASSED              [ 42%]
tests/test_dashboard_logic.py::test_pct_change_zero_base_none PASSED     [ 47%]
tests/test_dashboard_logic.py::test_compute_deltas_two_days PASSED       [ 52%]
tests/test_dashboard_logic.py::test_compute_deltas_single_day_none PASSED [ 57%]
tests/test_dashboard_logic.py::test_join_match_fail_rate PASSED          [ 61%]
tests/test_dashboard_logic.py::test_low_volume_creatives PASSED          [ 66%]
tests/test_dashboard_logic.py::test_dod_change_by_channel PASSED         [ 71%]
tests/test_dashboard_logic.py::test_detect_flags_cost_spike PASSED       [ 76%]
tests/test_dashboard_logic.py::test_detect_flags_match_fail PASSED       [ 80%]
tests/test_dashboard_logic.py::test_detect_fatigue_declining PASSED      [ 85%]
tests/test_dashboard_logic.py::test_detect_fatigue_too_few_points PASSED [ 90%]
tests/test_dashboard_logic.py::test_rank_creatives_excludes_low_volume PASSED [ 95%]
tests/test_dashboard_logic.py::test_rank_creatives_sorted_by_roas PASSED [100%]

============================= 21 passed in 0.23s ==============================
```

## Concerns

### 1. Plan claims "22 passed" but only defines 21 test functions

I counted `def test_` occurrences directly in
`docs/superpowers/plans/2026-07-02-daily-dashboard.md` via
`grep -c "^def test_"` → **21**, matching the 21 tests actually collected.
Every task step in the plan (Task 1 Step 5 "5 passed", Task 2 Step 4
"8 passed", ..., Task 6 Step 4 "22 passed") increments by the count of
newly-added tests in that task, but the running totals stated in the plan
text are all off by one relative to the literal code blocks (Task 6's own
step only adds 2 tests to a prior total of 20, giving 22, but the actual
cumulative sum of tests literally written in Steps across Tasks 1–6 is 21).
I did not invent a 22nd test to force the number, per the instruction
"do not delete tests to hit the number" (symmetrically, I did not fabricate
one either) — I implemented every test literally present in the plan,
verbatim, and that totals 21. Recommend the plan's task count text be
corrected, or a missing test case be specified, if 22 is truly required.

### 2. One test fixture bug fixed (data-only, zero logic changes)

`test_detect_fatigue_declining` (Task 5 Step 1, plan lines 509–521) failed
against the plan's own verbatim `dashboard_logic.py` implementation.

Root cause (traced per systematic-debugging): the fixture builds a
DataFrame with a constant `구매매출_af=100` and constant `비용=1` for all
3 rows of `s_decline`, while putting the intended declining sequence
(500, 400, 300) into a separate `ROAS_AF` column. However,
`agg_metrics`/`daily_metrics` (Task 2, also verbatim) **always recompute**
`ROAS_AF = _safe_div(매출_af * 100.0, 비용)` from `구매매출_af` and `비용`
— they never read a pre-supplied `ROAS_AF` column. With `구매매출_af`
constant at 100 and `비용` constant at 1, the recomputed ROAS_AF is a flat
10000 for every day, so `detect_fatigue`'s "3 consecutive strictly
decreasing points" check never fires, and the test fails
(`assert "s_decline" in result` → `AssertionError`).

This is a genuine inconsistency in the plan's example data, not a bug in
`detect_fatigue`, `agg_metrics`, or `daily_metrics` (all three are exercised
and pass correctly elsewhere, e.g. `test_agg_metrics_roas_af`,
`test_dod_change_by_channel`).

Fix applied (test file only, `dashboard_logic.py` untouched): replaced the
`구매매출_af=100` constant with a per-row revenue sequence
(`500, 400, 300` for decline / `300, 400, 500` for rise) and dropped the
now-provably-irrelevant `ROAS_AF` input column, since with `비용=1` fixed,
`구매매출_af` directly determines `ROAS_AF = 구매매출_af * 100`. This
reproduces the intended declining/rising ROAS_AF sequences (50000→40000→
30000 and reverse) through the real `agg_metrics` formula rather than a
column that is silently discarded. No changes were made to any function in
`dashboard_logic.py` — the fix is scoped entirely to test data.

### 3. Windows CRLF warnings (benign)

`git add` printed "LF will be replaced by CRLF" warnings for all three new
files. This is Windows core.autocrlf behavior, not an error; files were
written with LF line endings by the Write tool and git will normalize on
checkout per repo config. No action taken (out of scope, cosmetic).

### 4. pytest cache permission warning (benign)

Test run showed:
`PytestCacheWarning: could not create cache path ... [WinError 5] 액세스가
거부되었습니다`. This is a pre-existing Windows permissions quirk in the
`.pytest_cache` directory unrelated to this task; it does not affect test
collection or results (21 passed regardless).

## Commit

```
git add dashboard_logic.py tests/
git commit -m "feat(dashboard): dashboard_logic module with unit tests" (+ extended body)
```
Result: commit `5a555fb` on branch `master`, 3 files changed, 325 insertions.
