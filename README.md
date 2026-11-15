# SEWS · Streamlit ICU 대시보드

Figma Sepsis 화면을 기준으로 구현한 연구용 대시보드다. 통합 모니터, 환자 상세, 경보 확인 및 평가·조치 기록을 제공한다. 환경변수를 주지 않으면 **합성 데이터 데모 모드**로 실행된다. 실제 모델 점수를 보려면 Backend를 먼저 켠 뒤 API 모드로 실행한다.

## 실행

Python 3.11 기준. Frontend 폴더에서 실행해야 프로젝트 테마 설정을 읽는다.

```bash
cd Frontend
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

기본 주소는 http://127.0.0.1:8501 이다. `.env.example`은 참고 파일이며 자동으로 로드하지 않는다. 데모 모드는 백엔드·모델 파일이 없어도 된다.

## 구현 기능

- **통합 모니터:** 전체 환자·고위험·주의·미확인 경보 집계, 검색·위험 단계·담당자·미확인 필터, ID 기반 환자 선택, 관측 미리보기, 페이지 조회.
- **환자 상세:** 모델 점수, 관측·예측 시각, 과거 24시간 점수·생체/검사 차트, 결측 표시, 설명 기여도, SOFA 계산 불가 사유.
- **경보 이력:** 기간·환자·담당·확인 상태 필터, 발생 당시 점수, 확인자·시각, 평가·조치 이력.
- **확인·기록:** 명시적 확인, 평가/조치 폼 검증, 저장 실패 시 초안 유지, 결과 불명 요청의 동일 키·본문 재시도, 성공 후 재조회.
- **세션·갱신:** 페이지 이동 시 검색 조건 유지, 세션별 데모 저장소, 선택적인 30초 모니터 자동 갱신, 목록 순서 고정, 간결 보기.

데모는 24명의 합성 환자와 4건의 합성 경보로 시작한다. 확인·기록은 해당 브라우저 세션의 가상 저장이며 재접속 시 유지되지 않는다. 합성 설명은 실제 SHAP와 구분해 표시한다. 미래 점수 곡선은 생성하지 않는다. 점수는 발생 확률이나 진단을 뜻하지 않는다.

## 실제 API 연결

필요 파일은 Backend README를 따른다. `AI/models/lstm_full_pw10_best.pt`, `lstm_preprocessing_stats.json`이 있어야 모델이 로드되고, 대시보드 환자는 `import_cli.py`로 넣은 뒤에만 나타난다.

1. Backend를 http://127.0.0.1:8000 에서 실행한다.
2. http://127.0.0.1:8000/health 에서 `model_ready=true`를 확인한다.
3. Frontend에서 API 모드를 켠다.

```bash
cd Frontend
export SEWS_MODE=api
export API_BASE_URL=http://127.0.0.1:8000
# 서버가 요구하는 경우에만, Backend와 같은 값
# export SEWS_API_TOKEN='로컬-개발용-토큰'
.venv/bin/streamlit run app.py
```

사이드바 **서버 연결 정상**이면 백엔드와 붙은 상태다. API 주소 누락이나 연결 오류는 오류로 표시하며 데모로 자동 전환하지 않는다. `/health`, `/patients`, `/patients/{id}`, `/alerts`, 확인·기록 쓰기 API가 필요하다. `/predict`를 UI 재실행마다 호출하지 않는다. API 스키마는 [계약서](docs/API_CONTRACT.md)를 따른다.

현재 토큰 설정은 제한된 프로토타입 배포용 서버 자격정보다. 사용자별 로그인·권한별 세션 연결은 아직 없고 작성자는 Backend가 결정한다. 환자·초안·토큰은 전역 Streamlit 캐시에 보관하지 않는다.

## 구조 설계

### 시스템 흐름

```text
브라우저 ↔ Streamlit 서버 ↔ FastAPI ↔ AI 모델·DB
             화면·세션       추론·경보·영구 저장
```

- **Frontend:** 화면 렌더링 · 필터 · 환자 선택 · 입력 초안 · API 응답 검증
- **Backend:** 인증·권한 · 환자 조회 · 모델 추론 · 위험 판정 · 경보 생성 · 기록 저장
- **접근 경계:** Streamlit → HTTP API · 모델 파일·원본 데이터·DB 직접 접근 없음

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
| 내비게이션 | `st.Page` · `st.navigation` · 명시적 화면 전환 |
| UI 상태 | `st.session_state` · 환자/경보 ID · 필터 · 경보별 초안 |
| 조회 | 세션별 결과 보관 · 수동 갱신 · 선택적 30초 `st.fragment` |
| 목록 | ID 기반 선택 · 자동 갱신 중 순서 고정 · 수동 갱신 시 재정렬 |
| 입력 | `st.form` · 자동 갱신 영역 분리 · 실패 시 제출 초안 유지 |
| 저장 | 경보 확인 → 폼 검증 → 멱등 키 전송 → 성공 응답 → 재조회 |
| 오류 | 과거 데이터 표시 · 접근 거부 시 결과 제거 · API→데모 자동 대체 금지 |
| 데이터 표현 | null≠0 · 점수≠확률 · 관측/예측 시각 분리 · 결측 곡선 연결 금지 |

### 디자인·확장

- **디자인:** Figma 색상·간격 토큰 · Streamlit 기본 위젯 · Plotly 차트 · 공통 카드
- **간결 보기:** 표 열 축소 · 보조 패널 세로 배치 · 태블릿 대응
- **후속 범위:** 담당자 변경 · 경보 종료 · 모델 운영 · 사용자별 인증 연동

## 검증

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
ruff check .
```

2026-10-30 / Python 3.11.17 기준 **34개 테스트 통과**, Ruff 및 diff 공백 검사 통과. AppTest에서 필터·선택·상세 이동·확인·폼 검증·저장·재시도·두 세션 격리를 확인했고 실제 로컬 서버의 `/_stcore/health`가 `ok`를 반환했다.

브라우저 연결이 제공되지 않고 Chrome 접근이 시간 초과되어 **1440/1024px 시각 비교, 실제 표 행 클릭, 30초 타이머, WebSocket 재연결은 아직 수동 검증이 필요**하다. 기본 위젯·시스템 sans-serif로 구현했으므로 Figma의 고정 폭·폰트·복합 표 셀과 차이가 있다. 간결 보기를 켜면 표 열을 줄이고 상세 보조 패널을 세로로 배치한다.

자동 테스트는 MockTransport·세션 데모 기준이다. 실제 모델 점수는 Backend API 모드에서 수동 확인한다. 사용자별 인증·접근 제어는 아직 없다.
