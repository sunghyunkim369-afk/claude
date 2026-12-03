# tradecompass

무역, 물류 뉴스 기반 섹터 노출도 정보 큐레이션 앱 (FastAPI + React)

종목 매수·매도 추천이 아니라 뉴스 흐름 참고자료다. 화면 아래에 "뉴스 흐름 참고자료이며 투자 권유가 아닙니다." 고지가 항상 보인다.
스택: FastAPI + React(Vite) + PostgreSQL 16, 단일 Docker 컨테이너(FastAPI가 `/api`와 `/` 프론트 정적 파일을 함께 서빙). 스키마·엔드포인트·인수 기준은 `docs/contract.md`, 다음 주로 넘기는 것은 `docs/handover.md`에 있다.

## 로컬 실행

앱은 `.env` 파일을 **자동으로 읽지 않는다.** 아래 환경변수를 셸에 직접 준다(값은 `.env.example` 참고, 비밀값은 커밋하지 않는다). 환경변수 전체 목록과 비밀 여부는 `docs/handover.md` 1장.

1. **DB 켜기** (저장소 루트, `.env`에 `POSTGRES_*` 필요): `docker compose up -d`
2. **테이블·샘플 데이터 넣기** (`backend` 폴더, 아래 "개발용 샘플 데이터 적재" 참고): `python -m app.dev_seed`
3. **백엔드** (`backend` 폴더): `DATABASE_URL`(호스트는 `127.0.0.1`, Windows에서 `localhost`는 접속마다 약 20초 걸린다), `JWT_SECRET_KEY`(32자 이상), `COOKIE_SECURE=false`(로컬은 http라서)를 주고 `python -m uvicorn app.main:create_app --factory --port 8000`
   - PowerShell 예: `$env:DATABASE_URL="postgresql://사용자:비밀번호@127.0.0.1:5432/DB이름"; $env:JWT_SECRET_KEY="…"; $env:COOKIE_SECURE="false"`
4. **프론트** (`frontend` 폴더, 처음 한 번 `npm ci`): `npm run dev` → http://127.0.0.1:5173 (`/api`는 8000으로 프록시한다)
5. **테스트**: `backend`에서 `python -m pytest`(네트워크·LLM 없이 통과해야 한다), `frontend`에서 `npm test`, `npm run lint`, `npm run build`

Python은 3.11(conda 환경 `tradecompass`)을 쓴다. 가입·로그인을 화면에서 해 보려면 백엔드와 프론트를 함께 띄운다.

화면 경로: `/`(홈) · `/issues/:id`(이슈 상세) · `/sectors/:code`(섹터 상세와 종목 정렬 결과) · `/login` · `/register` · `/settings`(관심 섹터, 로그인 필요). 종목 시드(`backend/seeds/stocks.json`·`stock_metrics_sample.json`)는 백엔드가 시작할 때 자동으로 들어가지만(`INIT_DB_ON_START`), 수치가 **합성 표본**이라 기본은 숨겨져 섹터 상세가 "시세 데이터 준비 중"으로 보인다. 로컬에서 종목 패널을 보려면 백엔드에 `STOCK_SAMPLE_VISIBLE=true`를 준다(화면에 "샘플 데이터" 배지가 붙는다).

## 배치 실행 (뉴스 수집 -> 태깅 -> 점수·Top10 -> 요약)

`backend` 폴더에서 `python -m app.batch` 를 실행한다. 기준일을 정하려면 `--date 2026-09-19` 를 붙이고, 생략하면 실행 시점의 KST 오늘이다. 성공하면 종료 상태 0, 실패하면 0이 아닌 값이다. `DATABASE_URL`, `LLM_MODEL`, `ANTHROPIC_API_KEY`, `LLM_TONE_MAX_CALLS_PER_RUN`, `SCORE_WEIGHT_*` 는 환경변수에서 읽으며(`.env` 파일을 자동으로 읽지는 않는다), 시드(이슈·키워드)를 먼저 적재해 두어야 한다. 같은 기준일로 다시 실행해도 행이 늘지 않는다. 마지막 7단계에서 Top10 이슈별 요약과 오늘 전체 요약(daily)을 미리 만들어 저장하며(`LLM_MODEL`·`ANTHROPIC_API_KEY`가 있을 때만, 호출 상한 `LLM_MAX_CALLS_PER_RUN` 기본 30, 톤 상한과 별개), 요약 단계가 실패하거나 건너뛰어도 앞 단계 결과와 종료 상태는 바뀌지 않는다. 조회 API(`/api/issues/top10`, `/api/issues/{id}/summary`)는 저장된 값만 읽는다.

## 개발용 샘플 데이터 적재 (로컬 전용)

크롤러 없이 Top10을 만들어 볼 수 있게, 합성 샘플 기사(`backend/seeds/sample_articles.json`, 106건)를 로컬 DB에 넣는다. `backend` 폴더에서 로컬 DB를 켠 뒤(`docker compose up -d`) `DATABASE_URL`을 환경변수로 주고 `python -m app.dev_seed` 를 실행한다. 테이블이 없으면 만들고, 사전 시드를 적재한 뒤 배치의 1~6단계를 돌려 기사·태그·점수·Top10을 만든다. 네트워크와 LLM은 쓰지 않으며(환경에 키가 있어도 무시), 여러 번 실행해도 행이 늘지 않는다. **`DATABASE_URL`의 호스트가 localhost/127.0.0.1/::1이 아니면 운영 DB 보호를 위해 거부한다.** 샘플 기사는 이 프로젝트를 위해 지어낸 제목이고 출처명은 `샘플(개발용)`이라 실제 언론사·기사가 아니다(C5).
