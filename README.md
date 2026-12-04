# SEWS · Streamlit ICU 대시보드

Figma Sepsis 화면 기준 연구용 대시보드

- **기본 모드** · 합성 데이터 데모
- **API 모드** · Backend 연동 및 실제 모델 점수 조회

## 실행

Python 3.11 · Frontend 폴더에서 실행 · 프로젝트 테마 적용

```bash
cd Frontend
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

- 기본 주소 · http://127.0.0.1:8501
- 환경변수 · `.env.example` 참고 · 셸에서 직접 설정
- 데모 의존성 · Backend·모델 파일 불필요

## 구현 기능

- **통합 모니터** · 환자·위험도·미확인 경보 집계 · 검색·담당자·위험 단계 필터 · 자동 갱신 시 행 순서 유지
- **환자 상세** · 최근 24시간 점수 및 관측 추세 · SOFA 구성요소 · SHAP Waterfall · 관련 원본 관측과 결측
- **모델 보정** · API 모드에서 Validation Reliability Diagram, Brier, ECE 보정 전후 비교
- **경보 이력** · 기간·환자·담당자·확인 상태 필터 · 발생 당시 점수와 XAI 근거 · 확인자·확인 시각 · 상세 진입 시 환자별 전체 기간
- **경보 이력 작성** · API 모드 환자 상세 → 경보 내용 입력 → 선택 평가·조치 입력 → 서버 저장 → 환자별 경보 이력
- **경보 확인·조치 기록** · 경보별 확인·입력 검증·서버 저장 · 저장 후 재조회 · 결과 불명 시 같은 키·본문으로 재시도 · 새로고침 시 경보·기록 복원
- **조회 상태** · 등록 환자 없음 · 검색 결과 없음 · 서버 연결 실패 · 응답 형식 오류 · 저장소 장애 · 모델 미준비 · 수동 목록 갱신 시 연결 상태 확인

- **데모 데이터** · 합성 환자 24명 · 합성 경보 4건 · 합성 예측 설명 · 확인·기록 세션 내 저장 · 재접속 시 초기화
- **점수 표시** · 연구용 모델 점수 · 발생 확률·진단과 구분 · 과거 점수 곡선 · 미래 평가 구간

## 실제 API 연결

- 준비 절차 · Backend README 참고
- 기본 모델 · v2-16 Personal XGBoost · `AI/dist/sews-v2-16-inference.zip`
- 검증 재생 DB · `Backend/data/sews-live-replay.sqlite`
- 환자 데이터 적재 · `import_cli.py`
- 검증 환자 12명 재생 · [시연 가이드](https://github.com/Sepis-SEWS/Backend/blob/main/DEMO.md)
- 자동 갱신 주기 · `SEWS_REFRESH_SECONDS` (기본 30초, 시연 권장 2초)

1. Backend 실행 · http://127.0.0.1:8000
2. 모델 상태 확인 · http://127.0.0.1:8000/health · `model=v2-16`, `model_ready=true`
3. Frontend API 모드 실행

```bash
cd Frontend
export SEWS_MODE=api
export API_BASE_URL=http://127.0.0.1:8000
# 서버가 요구하는 경우에만, Backend와 같은 값
# export SEWS_API_TOKEN='로컬-개발용-토큰'
.venv/bin/streamlit run app.py
```

- 상태 조회 · `/health` · 서버 응답·저장소·모델 상태
- 데이터 조회 · `/patients` · `/patients/{id}` · `/alerts` · 모델 미준비 시 저장된 데이터 조회
- 경보 생성·기록 · 관측 적재 시 모델 경보 생성 · 환자 상세에서 수동 이력 작성 · 모델 경보·수동 작성 구분
- 인증·세션 · 프로토타입 서버 토큰 · Backend 작성자 지정 · 환자·초안·토큰 전역 캐시 제외
- 후속 범위 · 사용자별 로그인·권한 연동 · 입원 건 통합 이력
- API 스키마 · [계약서](docs/API_CONTRACT.md)

## 구조 설계

### 시스템 흐름

```text
브라우저 ↔ Streamlit 서버 ↔ FastAPI ↔ AI 모델·DB
             화면·세션       추론·경보·영구 저장
```

- **Frontend** · 화면 렌더링 · 필터 · 환자 선택 · 입력 초안 · API 응답 검증
- **Backend** · 인증·권한 · 환자 조회 · 모델 추론 · 위험 판정 · 경보 생성 · 기록 저장
- **Streamlit 데이터 접근** · Backend HTTP API

### 화면 구성

| 화면 | 주요 영역 |
|---|---|
| 공통 프레임 | 사이드바(SEWS · ICU-A · 연결 상태 · Team.중증예상센터) · 데모 표시 |
| 통합 모니터 | 요약 카드 → 경보 배너 → 검색·필터 → 환자 표 → 선택 환자 요약 |
| 환자 상세 | 위험 점수 → 24시간 추세 → 생체·검사 / 기여도 → 경보 확인·기록 |
| 경보 이력 | 기간·상태 필터 → 경보 목록 → 선택 경보 → 평가·조치 이력 |

### 모듈 구성

```text
app.py                 공통 진입점·명시적 페이지 등록
config.py / state.py   환경 설정·세션 상태·조회 무효화
views/                 통합 모니터·환자 상세·경보 이력 조합
components/            공통 프레임·표·카드·차트·폼
services/              Gateway·HTTP 어댑터·세션별 데모·멱등 쓰기
domain/                Pydantic 계약·점수 및 시각 표시 변환
ui/                    Figma 토큰·자체 CSS
tests/                 API·불변식·쓰기·AppTest
```

```text
app → views → components           화면 조립
         └→ services → domain      데이터 접근·계약 검증
               ├→ API Gateway      실제 서버
               └→ Demo Gateway     세션별 합성 데이터
```

### 상태·갱신·저장

| 항목 | 관리 기준 |
|---|---|
| 내비게이션 | `st.Page` · `st.navigation` · URL의 가명 환자/경보 ID로 상세 및 이력 복원 |
| UI 상태 | `st.session_state` · 목록 선택 · 필터 · 경보별 초안 |
| 조회 | 세션별 결과 보관 · 수동 갱신 · 선택적 30초 `st.fragment` |
| 목록 | ID 기반 선택 · 자동 갱신 중 순서 고정 · 수동 갱신 시 재정렬 |
| 입력 | `st.form` · 자동 갱신 영역 분리 · 실패 시 제출 초안 유지 |
| 저장 | 경보 확인 → 폼 검증 → 멱등 키 전송 → 성공 응답 → 재조회 |
| 오류 | 과거 데이터 표시 · 접근 거부 시 결과 제거 · API→데모 자동 대체 금지 |
| 데이터 표현 | null≠0 · 점수≠확률 · 관측/예측 시각 분리 · 결측 곡선 연결 금지 |

### 디자인·확장

- **기본 검수** · 1920×1080 · 브라우저 최대화 · 확대율 100%
- **보조 검수** · 창 너비 1440px·1024px
- **1200px 이하** · 모니터 필터 줄바꿈 · 상세 관측·설명 패널 세로 배치
- **환자 표** · 병상/ID·위험 상태·모델 점수·경보 우선 배치 · 간결 보기

## 검증

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
ruff check .
```

- **자동 테스트** · API 응답 검증 · URL 복원 · 경보 확인·조치 제출·재시도 · 데모 세션 격리
- **브라우저 검수** · 1920×1080 표·차트·폼 · 1440px·1024px 핵심 열·저장 버튼
- **실제 API 검수** · 임시 DB · 환자 목록 → 상세 → 경보 확인 → 조치 저장 → 같은 URL 새로고침 → 기록 확인
