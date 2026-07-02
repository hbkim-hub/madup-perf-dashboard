# -*- coding: utf-8 -*-
"""
데이터 전처리 파이프라인 (DuckDB 엔진)
- data/channel/*.csv, data/appsflyer/*.csv 를 폴더째 SQL 글로빙 → 대용량 확장 대비
- 채널명 매핑(구글=googleadwords_int 등) 적용
- 날짜/채널/캠페인/그룹/소재 기준으로 조인
- 파생지표(CTR, CPC, CPM, CPA, ROAS) 계산
조인/집계 SQL 원문은 join.sql 에 있습니다 (이 파일과 동일 로직).
새 날짜 파일을 폴더에 넣으면, 다시 실행할 때 자동으로 전부 반영됩니다.
"""
from pathlib import Path
import duckdb
import pandas as pd

BASE_DIR = Path(__file__).parent

JOIN_KEYS = ["일", "채널", "캠페인", "그룹", "소재"]


def _glob_for(source: str) -> str:
    """data/<source>/ 에 CSV가 있으면 그걸, 없으면 sample_data/<source>/ 로 폴백.
    → 로컬은 실데이터(data/), 외부 배포는 실데이터가 .gitignore로 빠져
      합성 샘플(sample_data/)로 자동 동작한다."""
    real = BASE_DIR / "data" / source
    if list(real.glob("*.csv")):
        return (real / "*.csv").as_posix()
    return (BASE_DIR / "sample_data" / source / "*.csv").as_posix()

# 새 채널이 생기면 여기에 한 줄만 추가하세요 (appsflyer 미디어소스 → channel 채널명)
MEDIA_SOURCE_TO_CHANNEL = {
    "googleadwords_int": "구글",
    "naver_search": "네이버",
    "Facebook Ads": "메타",
}


def _mapping_case() -> str:
    """MEDIA_SOURCE_TO_CHANNEL 딕셔너리를 SQL CASE 문으로 변환."""
    whens = "\n        ".join(
        f"WHEN '{src}' THEN '{ch}'" for src, ch in MEDIA_SOURCE_TO_CHANNEL.items()
    )
    return f"CASE \"미디어소스\"\n        {whens}\n        ELSE \"미디어소스\" END"


def connect() -> duckdb.DuckDBPyConnection:
    """채널/앱스플라이어/조인/채널ROAS 뷰가 준비된 DuckDB 커넥션을 반환."""
    con = duckdb.connect()  # 인메모리
    channel_glob = _glob_for("channel")
    appsflyer_glob = _glob_for("appsflyer")
    con.execute(f"""
        CREATE OR REPLACE VIEW channel AS
        SELECT * FROM read_csv_auto('{channel_glob}', header=true, union_by_name=true);

        CREATE OR REPLACE VIEW appsflyer AS
        SELECT *, {_mapping_case()} AS "채널"
        FROM read_csv_auto('{appsflyer_glob}', header=true, union_by_name=true);

        CREATE OR REPLACE VIEW joined AS
        SELECT
            c."일", c."채널", c."채널분류", c."캠페인", c."캠페인목적", c."그룹", c."소재",
            c."노출", c."클릭", c."비용", c."회원가입", c."구매", c."구매매출",
            a."클릭"    AS "클릭_af",
            a."회원가입" AS "회원가입_af",
            a."구매"    AS "구매_af",
            a."구매매출" AS "구매매출_af",
            ROUND(c."클릭"    * 100.0 / NULLIF(c."노출", 0), 2)  AS "CTR",
            ROUND(c."비용"           / NULLIF(c."클릭", 0), 0)    AS "CPC",
            ROUND(c."비용"    * 1000.0/ NULLIF(c."노출", 0), 0)   AS "CPM",
            ROUND(c."비용"           / NULLIF(c."회원가입", 0), 0) AS "CPA_가입",
            ROUND(c."비용"           / NULLIF(c."구매", 0), 0)    AS "CPA_구매",
            ROUND(c."구매매출" * 100.0/ NULLIF(c."비용", 0), 1)   AS "ROAS"
        FROM channel c
        LEFT JOIN appsflyer a
            ON  c."일"=a."일" AND c."채널"=a."채널" AND c."캠페인"=a."캠페인"
            AND c."그룹"=a."그룹" AND c."소재"=a."소재";

        CREATE OR REPLACE VIEW channel_roas AS
        SELECT
            "채널",
            SUM("노출") AS "노출", SUM("클릭") AS "클릭", SUM("비용") AS "비용",
            SUM("구매매출") AS "구매매출_매체", SUM("구매매출_af") AS "구매매출_AF",
            SUM("구매") AS "구매_매체",
            ROUND(SUM("구매매출")   * 100.0 / NULLIF(SUM("비용"),0), 1) AS "ROAS_매체(%)",
            ROUND(SUM("구매매출_af") * 100.0 / NULLIF(SUM("비용"),0), 1) AS "ROAS_AF(%)"
        FROM joined GROUP BY "채널" ORDER BY "ROAS_AF(%)" DESC;
    """)
    return con


def build() -> pd.DataFrame:
    """조인+파생지표 완료된 상세 데이터프레임 (대시보드용)."""
    con = connect()
    df = con.execute("SELECT * FROM joined").df()
    con.close()
    if not df.empty:
        df["일"] = pd.to_datetime(df["일"], errors="coerce")
        for c in ["노출", "클릭", "비용", "회원가입", "구매", "구매매출"]:
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)
    return df


def channel_roas() -> pd.DataFrame:
    """채널별 ROAS 집계 데이터프레임."""
    con = connect()
    df = con.execute("SELECT * FROM channel_roas").df()
    con.close()
    return df


if __name__ == "__main__":
    df = build()
    print(f"통합 행수: {len(df)}  (엔진: DuckDB)")
    print(f"기간: {df['일'].min()} ~ {df['일'].max()}")
    print("\n=== 채널별 ROAS ===")
    print(channel_roas().to_string(index=False))
