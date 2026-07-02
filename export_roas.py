# -*- coding: utf-8 -*-
"""
채널 x 앱스플라이어 조인 → 채널별 ROAS → 파일 저장 (DuckDB 엔진)
조인 기준: 일 / 채널 / 캠페인 / 그룹 / 소재
출력:
  output/channel_roas.csv    채널별 ROAS 요약 (엑셀 없이 열람)
  output/channel_roas.xlsx   요약 + 조인상세 2시트
  output/joined.csv          조인 상세 (사람이 읽는 공유용 CSV)
  output/joined.parquet      조인 상세 (대용량 확장 대비 컬럼형 저장)
"""
from pathlib import Path
import pandas as pd
import pipeline

OUT_DIR = Path(__file__).parent / "output"
OUT_DIR.mkdir(exist_ok=True)

con = pipeline.connect()

# 1) 채널별 ROAS + 합계 행 (SQL: GROUPING SETS 로 소계+합계 한 번에)
channel_roas = con.execute("""
    SELECT
        COALESCE("채널", '합계') AS "채널",
        SUM("노출") AS "노출", SUM("클릭") AS "클릭", SUM("비용") AS "비용",
        SUM("구매매출") AS "구매매출_매체", SUM("구매매출_af") AS "구매매출_AF",
        SUM("구매") AS "구매_매체",
        ROUND(SUM("구매매출")   * 100.0 / NULLIF(SUM("비용"),0), 1) AS "ROAS_매체(%)",
        ROUND(SUM("구매매출_af") * 100.0 / NULLIF(SUM("비용"),0), 1) AS "ROAS_AF(%)"
    FROM joined
    GROUP BY GROUPING SETS (("채널"), ())
    ORDER BY ("채널" IS NULL), "ROAS_AF(%)" DESC
""").df()

# 2) 조인 상세 → Parquet(대용량) + CSV(사람이 읽는 공유용) 둘 다 기록
parquet_path = (OUT_DIR / "joined.parquet").as_posix()
joined_csv_path = (OUT_DIR / "joined.csv").as_posix()
con.execute(f"COPY (SELECT * FROM joined) TO '{parquet_path}' (FORMAT PARQUET)")
# HEADER + UTF-8 BOM → 엑셀/VSCode에서 한글 안 깨짐
con.execute(
    f"COPY (SELECT * FROM joined) TO '{joined_csv_path}' "
    f"(FORMAT CSV, HEADER, DELIMITER ',')"
)

detail = con.execute("SELECT * FROM joined").df()
con.close()

# DuckDB CSV는 BOM을 안 붙이므로, 엑셀 한글 대비 UTF-8 BOM을 앞에 추가
with open(joined_csv_path, "rb") as fp:
    _raw = fp.read()
if not _raw.startswith(b"\xef\xbb\xbf"):
    with open(joined_csv_path, "wb") as fp:
        fp.write(b"\xef\xbb\xbf" + _raw)

# 3) CSV + XLSX 저장
csv_path = OUT_DIR / "channel_roas.csv"
xlsx_path = OUT_DIR / "channel_roas.xlsx"
channel_roas.to_csv(csv_path, index=False, encoding="utf-8-sig")
with pd.ExcelWriter(xlsx_path, engine="openpyxl") as w:
    channel_roas.to_excel(w, sheet_name="채널별ROAS", index=False)
    detail.to_excel(w, sheet_name="조인상세", index=False)

print("=== 채널별 ROAS (DuckDB) ===")
print(channel_roas.to_string(index=False))
print(f"\n저장 완료:\n  {csv_path}\n  {xlsx_path}\n  {OUT_DIR / 'joined.csv'}\n  {OUT_DIR / 'joined.parquet'}")
