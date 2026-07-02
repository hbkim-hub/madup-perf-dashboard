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
