# 데일리 퍼포먼스 대시보드

채널 데이터 + 앱스플라이어 데이터를 조인·전처리해 매일 성과를 모니터링하는 Streamlit 대시보드.
엔진은 DuckDB, 의사결정 기준은 **ROAS_AF(앱스플라이어 실측)**.

## 로컬 실행
```bash
pip install -r requirements.txt
python -m streamlit run app.py
```
또는 Windows에서 `run_dashboard.bat` 더블클릭.

## 데이터 배치
- 실데이터: `data/channel/*.csv`, `data/appsflyer/*.csv` (날짜별로 계속 추가)
- 이 폴더(`data/`)는 **`.gitignore`로 제외** → 외부 저장소/배포에 올라가지 않음.
- 저장소·배포에는 합성 샘플(`sample_data/`)만 포함되며, `data/`가 비어 있으면 자동으로 `sample_data/`로 동작한다.

## 외부 공개 URL (Streamlit Community Cloud)
> ⚠️ 공개 저장소에는 **실데이터가 절대 포함되지 않는다**(위 `.gitignore` 규칙). 공개 앱은 `sample_data/`로만 동작한다.

1. GitHub에 이 저장소를 push (아래 "배포 절차" 참조)
2. https://share.streamlit.io 접속 → GitHub 로그인
3. **New app** → 이 저장소 / 브랜치 `main` / Main file `app.py` 선택 → Deploy
4. 몇 분 뒤 `https://<앱이름>.streamlit.app` 공개 URL 발급

## 구조
```
app.py               Streamlit UI (데일리 브리핑/채널/소재/상세 4탭)
dashboard_logic.py   순수 로직(필터·집계·델타·플래그·피로도·순위) + 단위 테스트 대상
pipeline.py          DuckDB 조인·전처리 (data/ 없으면 sample_data/ 폴백)
join.sql             조인 SQL 원문
export_roas.py       조인 결과 + 채널 ROAS 저장(csv/xlsx/parquet)
sample_data/         공개용 합성 샘플 (실데이터 아님)
tests/               pytest 단위 테스트 (python -m pytest)
docs/                운영 규칙·네이밍·설계/계획 문서
```
