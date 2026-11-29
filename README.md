# OoPs?! — 공개 전 영상 검수 도우미

영상의 발언과 화면 문구에서 사람이 다시 확인할 지점을 찾아, 원문·앞뒤 맥락·시간과 함께 보여주는 서비스다. 특정 사건을 맞히는 것보다 여러 소재의 영상에서 정상적인 리뷰와 검토할 표현을 구별하는 것이 목표다.

> 2026-11-29 · `minwook` 작업 트리 기준. STT는 Groq `whisper-large-v3`, 텍스트 판단은 `gpt-6-luna`다. 실행 중 서버와 AWS 배포 버전은 별도로 확인해야 한다.

## 현재 근황 (2026-11-29)

- **구조 정리:** 운영은 `src/main`, 실험 도구는 `src/experiment`, JUnit 검증은 `src/test`로 분리했다. 실험 전용 클래스 16개를 운영 영역에서, 도구·보조 클래스 79개를 테스트 영역에서 이동했다. 이번 분리에서는 판단 프롬프트·런타임 사전·정답 자료를 바꾸지 않았다.
- **검증:** 기본 Java **1,337건**, 현행 비공개 자료 계약 **35건**, Python 사례/사건 추가·감사·통합 91건＋역사 목록 도구 12건으로 **103건** 통과. Java 결과는 이번 소스 변경이 없어 UP-TO-DATE로 확인했고 실제 배포 JAR 분리 검사는 재실행했다. 과거 재현은 11/29 재실행에서도 **17건 중 14실패·3미실행**이다. 전체 `datasetTest` **52건 중 35통과·14실패·3미실행**과 Python 분석 서버 133건 통과는 각각 11/28, 11/22 기록이다.
- **이번 정리:** 역사 재현 17건(복원용 7·보관용 10)의 보호 자료를 유지하며 디스크 정리 후보를 **1,357파일·78.02MiB**로 확정했다. Java 생성물 990개는 별도 오프라인 재빌드와 해시가 모두 일치했다. 저장소/프로세스 수명 검사 Java 27＋Python 64건도 통과했다. 실제 삭제·이동은 없으며 약188MiB의 Python 작업 잔여물, 영상·프레임·DB·실험 결과는 보호/보류했다. [단계별 리뷰](docs/reviews/분석-파이프라인-단계별-리뷰.md)에 정확한 목록 위치·역참조 한계·복원 조건을 기록했다.
- **다음:** 목록 승인과 실행 중 사용 여부 확인 후 필요하면 생성물만 격리한다. 별도로 운영 정책·사례집·입력을 고정한 분석 품질 기준선으로 돌아간다. 디스크 정리는 메모리 누수나 판정 품질 개선을 뜻하지 않으며 규칙 후보 보충은 OFF로 유지한다.

서버 이전 설정에 `CANDIDATE_SOURCE_RELATIONS_ENABLED`, `FINAL_REVIEW_BASIS_ENABLED`, `SITUATION_FIRST_VERIFICATION_ENABLED`, `SOURCE_UNDERSTANDING_ENABLED`가 true라면 제거하거나 false로 바꿔야 한다. YAML에 남은 항목은 호환 오류 안내용이며 서버에서 이 실험을 켜는 스위치가 아니다. 기본 false로 사용하던 서버는 설정 변경이 필요 없다.

### 맥락 선택 연구 요약 — 2026-11-07 당시 기록

- **연구:** 판정에 어떤 맥락을 함께 줘야 하는지 실험했다(P0 → P1 일반 세트 → Far 도전 세트 → R2-A 구조 확장 → R2-B 의미 검색). 모두 사전 고정 규칙으로 종료했다.
  - 무작위로 고른 대상에서는 맥락이 꼭 필요한 경우가 드물었고(3/90), 모두 현재 입력(120초 읽기 페이지) 안의 가까운 맥락이었다.
  - 임베딩·재정렬 기반 의미 검색은 일부 맥락을 회수했지만 필요한 맥락 전체를 찾거나 판정을 개선한 사례는 없었다.
  - 원거리 재참조를 일부러 찾은 제한된 표본에서도 확인된 사례는 0건이었다.
- **다음:** 검색 알고리즘 고도화는 보류하고, 검토 실효성을 먼저 본다. 첫 과제는 실제 판정 모델의 **판정 품질 기준선**(현재 입력으로 판정한 결과와 기준 라벨 비교, 오판 원인 분류)이다.

정리: [맥락 선택 중간 결과](docs/experiments/맥락선택-중간결과-20261107.md) · 세부 기록: [실험 프로토콜](docs/experiments/P0-맥락선택-실험-프로토콜.md)

## 로직 변화 요약 (10/24 이후)

| 날짜 | 변경 | 운영 영향 |
|---|---|---|
| 10/25 | 무손실 읽기 페이지(계약 50): STT를 요약·병합하지 않고 시간(120초)·글자 수·JSON 크기로 묶어 후보 탐색·검증에 전달 | 적용 |
| 10/25 | 후보 예산을 타임라인 전체에 분산, 선택 후보 trace 보존 | 적용 |
| 11/05 | 개정 52: 공통 프롬프트에서 지역·가게·메뉴 전용 조항 제거. 해당 경계는 사례집이 담당 | 적용 |
| 11/05 | 재현율 우선 탐색 추가. OFF/ON 비교 후 기본 승격하지 않았고 이후 legacy 정리에서 제거 | 현재 제거됨 |
| 11/05 | 사생활 기준 확장 비교 | 미반영 |
| 11/05 | 업로드 영상 컨테이너 서명 검증 | 적용 |
| 11/05~07 | 실험 전용 경로: 대상별 실험 묶음 실행, 맥락 선택기(A0~A6), 토큰 예산, 결과 저장·집계, 라벨·검색 평가 도구(`tools/`) | 운영 요청 바이트 불변 |

## 서버 구성

| 구성 | 담당 |
|---|---|
| Spring Boot 4 / Java 17 · 8080 | 업로드, 작업 상태, 분석 순서, OpenAI 판단 요청, 근거 검증, DB·리포트 |
| Python FastAPI · 8000 | 영상 준비, Groq STT, OCR, 선택 구간 프레임 추출 |
| Groq Whisper Large v3 | 음성을 구간 시작·끝 시간이 있는 대본으로 전사 |
| OpenAI GPT-6 Luna | 발언·화면 문구의 후보 탐색과 검증 |
| PaddleOCR | 로컬 프레임의 글자와 영역 추출 |

`oops-backend/`와 `oops-analysis/`는 별도 프로세스다. 같은 머신에서 실행할 때 Spring의 `./uploads`와 Python의 `../oops-backend/uploads`가 같은 실제 저장소를 가리켜야 한다. 로컬 DB는 H2 파일 모드이고 재시작 후에도 기록이 남는다.

## 현재 분석 흐름

```text
영상 파일 / YouTube URL → 작업 접수 → Python STT ──┐
외부 스크립트 / 저장 전사 재사용 → 전사 스냅샷 ─────┤
                                                    ↓
무손실 읽기 페이지(120초) → 관련 사례 검색 → AI 후보 탐색
→ 후보별 원문·문맥과 참고 재선택 → AI 검증 → 서버 근거·계약 검사
→ 검토 대상 finding → 보수적 중복 병합 → 리포트 저장 → 사람 검수
```

기본 후보 엔진은 `2026-11-05-shared-reading-page-52-generic-policy`다. 설정된 분석기는 순차 실행하며 여러 페르소나가 병렬 투표하는 구조는 아니다. 전체 OCR은 기본 OFF, 필요한 후보의 프레임 확인은 별도 경로다. 스크립트·저장 전사 입력은 STT/OCR/프레임을 재호출하지 않는다.

`PASS`, 후보 미생성, 정보 부족, 계약 실패, 예산상 미평가는 구분한다. 사례집은 판단 참고이며 과거 라벨이 새 영상의 판정을 강제하지 않는다. 남아 있는 실험 옵션(`RULE_CANDIDATE_UNION_ENABLED`, 원문 관계 추가 등)은 기본 OFF다. 구조화 검색은 로컬 검색 보완으로 기본 ON이며 위 실험 경로와 구별한다.

- STT는 기존 OpenAI Whisper와 같은 음성 추출·10분 분할·구간 타임스탬프 계약을 사용한다. 단어별 시간은 현재 요청하지 않는다.
- OCR에는 간판·메뉴판도 잡힐 수 있다. 편집 자막·배경 글자·불확실 영역을 구분하며 자막이 반드시 있다고 가정하지 않는다.
- 욕설·논쟁 표현의 등장은 별도 트랙이다. 적중만으로 맥락 경고를 확정하지 않는다.
- 가격·날짜 등 사실 대조와 최근 뉴스 검색은 기본 분석에서 제외했다. 기존 검색을 시험하는 서버 프로필은 `external-review`다.
- 일부 후보는 선택 프레임 검증을 사용할 수 있다. 전체 영상의 말투·표정·억양을 이해하는 기능이나 포즈 분석을 완료한 상태는 아니다.
- 경고 0개와 정상 통과는 다르다. 수행 범위·실패·미판정도 함께 확인한다.

## 로컬 실행

먼저 Java 17, Python 환경, `ffmpeg`·`ffprobe`를 준비한다. 아래 명령은 저장소 루트에서 시작한다. 이미 설정 파일이 있으면 예제 파일로 덮어쓰지 않는다.

### Python 분석 서버 — 터미널 1

최초 설치:

```bash
cd oops-analysis
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

처음에만 `.env.example`을 `.env`로 복사한 뒤 입력한다. 키는 저장소나 채팅에 올리지 않는다.

```env
GROQ_API_KEY=발급받은_Groq_키
STT_MODEL=whisper-large-v3
MEDIA_STORAGE_ROOT=../oops-backend/uploads
```

```bash
ANALYSIS_PROFILE=local python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

모델·키 설정은 Python 프로세스 재시작 후 반영된다. OpenAI STT로 되돌릴 때는 `STT_MODEL=whisper-1`과 Python용 `OPENAI_API_KEY`를 설정한다. 자동 제공자 fallback은 없다. OCR을 제외한 설치·Windows 안내는 [Python README](oops-analysis/README.md)를 따른다.

로컬 실행에서는 Spring `local` 프로필이 업로드 파일·요청·저장 검증의 용량 상한을 해제하고, Python `ANALYSIS_PROFILE=local`이 영상 길이 상한을 해제한다. 변경 후 두 서버를 재시작해야 한다. 비로컬 설정의 기본 상한은 500MiB·90분이며, 운영에 로컬 무제한 설정을 사용하지 않는다. 디스크·메모리·외부 API 한도, 처리 타임아웃과 OCR 프레임 예산은 유지되므로 긴 영상의 완전한 분석을 보장하지 않는다. 영상 길이에 따라 API 비용도 증가한다.

### Spring 백엔드 — 터미널 2

`oops-backend` 디렉터리에서 OpenAI 키를 환경변수 또는 `application-secret.yml`에 설정한다. Spring은 Python의 `.env`를 자동으로 읽지 않는다.

macOS zsh 예시:

```zsh
cd oops-backend
read -s "OPENAI_API_KEY?OpenAI API 키 입력: "
export OPENAI_API_KEY
echo
export JAVA_HOME=/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home
export PATH="$JAVA_HOME/bin:$PATH"
export FULL_SCREEN_OCR_ENABLED=false
bash ./gradlew bootRun --args='--spring.profiles.active=local --server.address=127.0.0.1'
```

Java 경로는 설치 환경에 맞춰 조정한다. 상세 설정은 [Spring README](oops-backend/README.md)를 참고한다. `bootRun`은 서버가 실행되는 동안 끝나지 않는 것이 정상이다.

### 업로드·조회 — 터미널 3

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8080/health

curl -X POST http://127.0.0.1:8080/api/v1/videos \
  -F "file=@/절대경로/영상.mp4" \
  -F "genre=GENERAL"
```

응답의 `videoId`를 아래 `VIDEO_ID` 자리에 넣는다.

```bash
curl http://127.0.0.1:8080/api/v1/videos/VIDEO_ID/status
curl http://127.0.0.1:8080/api/v1/videos/VIDEO_ID/report
curl http://127.0.0.1:8080/api/v1/videos/VIDEO_ID/transcript
```

새 모델은 기존 완료 리포트를 자동으로 바꾸지 않는다. 완료 영상으로 다시 비교하려면 새로 업로드한다. `analysis/retry`는 실패·취소 상태에서만 사용할 수 있다. 업로드는 전사와 분석 API 호출·비용을 발생시킨다.

## 사전과 데이터

검수 입력JSON 하나로 [사례 등록·보강 도구](docs/casebook/데이터셋-파일-관리.md#단일-검수-입력-도구--2026-10-24)를 사용할 수 있다. `python3 tools/casebook_intake.py 입력.json`은 쓰기 없는 계획이고, `--check-impact`는 무료 Java 검색 영향 보고서와 확인용 해시를 만든다. ADD/UPDATE 적용에는 검토한 planSha256과 impactReportSha256 둘 다 필요하며, 적용 직전에 보고서를 재생성해 일치할 때만 저장한다. 정보 부족은 HOLD로 기록만 하고 사전에 넣지 않는다. 모델/API 호출·자동 학습은 없다.

| 파일 | 역할 |
|---|---|
| `datasets/controversy/guidelines/runtime.json` | 생성된 로컬 v7 실행 사전. 64개 참고·6개 공통 기준 |
| `oops-backend/src/main/resources/context-lexicon.json` | 표현의 맥락 확인용 사전 |
| `oops-backend/src/main/resources/expression-dictionary.json` | 욕설·논쟁 표현의 별도 등장 목록 |

맥락 사전은 사건별 원장과 공통 정의에서 빌드한다. `runtime.json`을 직접 편집하지 않는다. 현재 예시 선택은 문자 검색 + v7 로컬 개념 조합 보완이며 기본 최대 3개다. [구조화 검색](docs/casebook/맥락사전-구조화검색-보완.md)은 별도 API 호출 없이 사적 신체 정보 질문·집단 전체 평가 참고를 회수한다. 의미 검색이나 논란 판정은 아니며 `STRUCTURED_CONTEXT_SEARCH_ENABLED=false`로 이전 검색을 재현한다. LLM 검색 키 분류는 legacy 정리에서 제거했고, 원문 관계 추가 기능은 기본 OFF다.

`datasets/**`는 Git 제외다. **코드를 pull하거나 빌드해도 비공개 사전이 자동 배포되지 않는다.** 실행 서버에 별도로 제공하고 Spring을 재시작해야 한다. [데이터셋 파일 관리](docs/casebook/데이터셋-파일-관리.md)와 [v7 승격 기록](docs/casebook/v7-기본사전-승격.md)을 따른다.

### 정본 데이터와 docs의 차이

현재 자산은 실제 논란 사건뿐 아니라 사람이 승인한 정상·검토 경계를 포함하는 **콘텐츠 검수 맥락 사례집**이다. 기존 사건 ID는 출처 추적을 위해 유지한다.

| 위치 | 역할 |
|---|---|
| `datasets/controversy/incidents/`, `context-units/` | 사건 원장·작성한 맥락 참조 단위 |
| `datasets/controversy/context-sources/`, `context-relations/` | 원문·출처·승인 연결 및 검색 관계 프로필 |
| `datasets/controversy/definitions/` | 공통 기준·빌드·검색 설정 |
| `datasets/controversy/guidelines/runtime.json` | 빌더가 생성하고 Spring이 로드하는 실제 분석 참고 |
| `docs/*보강*`, `docs/*분석결과*` 등 | 왜 추가했는지, 사용자가 무엇을 승인했는지, 무엇을 검증했는지 설명하는 변경·검수 기록 |

**docs는 실행 사전이나 데이터 정본이 아니며 AI가 docs 전체를 읽지 않는다.** 승인과 적용 경계를 사람이 추적하고 과거 결정을 반복하지 않기 위해 기록한다. 정본 JSON과 생성 사전이 실제 자산이고 문서는 설명이다. 문서만 수정해도 분석 사전이 갱신되는 것은 아니다. 원문·식별 정보·원시 응답의 정본은 Git 제외 데이터 영역에 보관하고, 문서에는 필요한 검수 근거와 연결만 남긴다.

정본 수정 후 저장소 루트에서 `python3 tools/build_incident_dataset.py --write`와 `--verify`로 생성·일치를 확인한다. runtime은 직접 편집하지 않는다. 빌드 후 Spring 재시작·로드 개수·해시 확인까지가 반영 절차다.

## 개발 검증과 실험 분리

```bash
cd /Users/im_inwook/dev/oops_backend/oops-backend
export JAVA_HOME=/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home

# 소스 이동 후 최초 1회는 이전 컴파일 파일까지 제거한다. AI 호출 없음.
OPENAI_API_KEY= GROQ_API_KEY= bash ./gradlew clean check --offline

# 현재 사전/저장 자료를 사용하는 계약 검사. 과거 동결 재현은 제외한다.
OPENAI_API_KEY= GROQ_API_KEY= bash ./gradlew currentDatasetTest --offline

# 역사 재현 조건 검사. 현재 14실패·3미실행이며 통과로 간주하지 않는다.
OPENAI_API_KEY= GROQ_API_KEY= bash ./gradlew historicalDatasetTest --offline --rerun-tasks

# 기존 전체 비공개 감사 명령도 유지한다. 위 두 범위의 합집합이며 현재 실패한다.
OPENAI_API_KEY= GROQ_API_KEY= bash ./gradlew datasetTest --offline
```

각 결과는 `oops-backend/build/reports/tests/<태스크>/index.html`에 남는다. `currentDatasetTest` 통과는 과거 실험 재현 성공이나 모델 정확도 검증을 의미하지 않는다. 세 데이터 태스크 모두 비공개 `datasets/controversy` 폴더가 필요하며, `check`에는 자동 포함하지 않는다.

`clean`은 기존 `build/reports`·`build/test-results`와 로컬 정리 목록도 삭제한다. 과거 실행 증거를 보존해야 하면 먼저 별도 위치에 복사하고 해시를 확인한다. 재생성 데이터 정리 후보에는 이 증거 폴더와 `build` 전체를 포함하지 않았다.

역사 검사 실행이 실패로 끝나도 다음 명령은 **별도로** 실행할 수 있다(`&&`로 연결하지 않는다). 파일명은 새 이름을 쓰며 기존 보고서를 덮어쓰지 않는다.

```bash
cd /Users/im_inwook/dev/oops_backend
python tools/audit_historical_replays.py --output oops-backend/build/reports/historical-lifecycle-new.json
python -m pytest -q tools/tests/test_audit_historical_replays.py
```

수명 목록은 [`tools/historical-replays.json`](tools/historical-replays.json)이다. `inventoryComplete=true`는 17건/자료 목록이 맞는다는 뜻일 뿐이며, 실제 상태는 `historicalTestsAllPassed=false`, 14실패·3건너뜀으로 보존한다. 이 명령은 모델을 부르거나 snapshot·라벨·유효기간을 수정하지 않는다. `ARCHIVE_ONLY`도 기존 명시 역사 검사에서 자동 제외하지 않는다.

`src/experiment`는 배포 대상이 아니다. 실행 태스크는 `gradle/experiments.gradle`에 있으며 기존 이름·인자·동의/비용 검사를 유지한다. `test`·`check`·`bootRun`은 유료 실행 태스크를 호출하지 않는다. JUnit에서 실험 도구를 검증하는 것과 실제 모델 시험은 별개다. 과거 동결 계획은 새 소스 해시와 달라질 수 있으며, 이를 재승인 없이 실행하도록 우회하지 않는다.

## 과거 점검·실험 이력

개별 실행 수치와 시행착오는 [주제별 실험 기록](docs/experiments/README.md)과 [검수 기록](docs/reviews/README.md)에 모았다. 맥락 선택 연구는 [실험 프로토콜](docs/experiments/P0-맥락선택-실험-프로토콜.md)에 있다. README에는 현재 실행·정책과 최신 상태만 유지한다.

## 문서

- [문서 안내와 현재 상태](docs/README.md)
- [서버 아키텍처](docs/guides/서버-아키텍처.md)
- [AI 분석 로직](docs/guides/AI-분석-로직.md)
- [개선 우선순위](docs/guides/AI-분석-개선-계획.md)
- [API 구현 대조표](docs/guides/API명세-구현-대조표.md)
- [보안·운영 정책](docs/guides/보안-운영정책.md)

Swagger는 `/swagger-ui.html`, 로컬 확인용 화면은 `/report-test.html`과 `/ws-test.html`이다. 사용자 인증·영상 소유권, 영속 큐, 포즈·행동 분석, 편집툴 전환은 후속 과제다.
