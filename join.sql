-- ============================================================
-- 채널 x 앱스플라이어 조인 (DuckDB)
-- 조인 기준: 일 / 채널 / 캠페인 / 그룹 / 소재
-- data/channel/*.csv, data/appsflyer/*.csv 를 폴더째 글로빙 → 대용량 확장 대비
-- ============================================================

-- 1) 채널 로우 (매체 집행 기준: 노출/비용 보유)
CREATE OR REPLACE VIEW channel AS
SELECT * FROM read_csv_auto('data/channel/*.csv', header = true, union_by_name = true);

-- 2) 앱스플라이어 로우 (앱 실측) + 미디어소스 → 채널명 매핑
CREATE OR REPLACE VIEW appsflyer AS
SELECT
    *,
    CASE "미디어소스"
        WHEN 'googleadwords_int' THEN '구글'
        WHEN 'naver_search'      THEN '네이버'
        WHEN 'Facebook Ads'      THEN '메타'
        ELSE "미디어소스"
    END AS "채널"
FROM read_csv_auto('data/appsflyer/*.csv', header = true, union_by_name = true);

-- 3) 조인 + 파생지표 (LEFT JOIN: 채널 집행 기준)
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
    ON  c."일"     = a."일"
    AND c."채널"   = a."채널"
    AND c."캠페인" = a."캠페인"
    AND c."그룹"   = a."그룹"
    AND c."소재"   = a."소재";

-- 4) 채널별 ROAS 집계
CREATE OR REPLACE VIEW channel_roas AS
SELECT
    "채널",
    SUM("노출")     AS "노출",
    SUM("클릭")     AS "클릭",
    SUM("비용")     AS "비용",
    SUM("구매매출")   AS "구매매출_매체",
    SUM("구매매출_af") AS "구매매출_AF",
    SUM("구매")     AS "구매_매체",
    ROUND(SUM("구매매출")   * 100.0 / NULLIF(SUM("비용"), 0), 1) AS "ROAS_매체(%)",
    ROUND(SUM("구매매출_af") * 100.0 / NULLIF(SUM("비용"), 0), 1) AS "ROAS_AF(%)"
FROM joined
GROUP BY "채널"
ORDER BY "ROAS_AF(%)" DESC;
