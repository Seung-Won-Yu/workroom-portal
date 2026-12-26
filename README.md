# Workroom Portal

[![CI](https://github.com/Seung-Won-Yu/workroom-portal/actions/workflows/ci.yml/badge.svg)](https://github.com/Seung-Won-Yu/workroom-portal/actions/workflows/ci.yml)

AI 에이전트에게 일을 맡기고, 결과 파일을 팀과 함께 보는 웹 포털입니다. 조사·개발·요약 봇에 요청하면 결과가 내 작업공간에 파일로 쌓이고, 확인한 것만 팀 공유로 옮깁니다. 혼자 만든 개인 프로젝트입니다.

<p align="center">
  <img src="./docs/images/workroom-portal-preview.png" alt="리서치봇과 나눈 대화가 왼쪽에, 봇이 만든 비교 문서가 오른쪽에 열린 화면" width="100%" />
</p>

<p align="center"><sub>예시 계정과 예시 문서로 찍은 화면입니다.</sub></p>

## 왜 만들었나

AI와 나눈 대화는 각자의 창 안에 남습니다. 누가 무엇을 물었고 어떤 답을 받았는지 팀은 알기 어렵습니다. 그래서 답을 파일로 남기고, 그 파일을 팀이 같은 곳에서 찾게 했습니다.

## 할 수 있는 일

- **봇에게 요청하기**: 역할마다 지시문과 결과 형식이 다릅니다. 요청 문구를 보고 필요한 스킬을 골라 붙입니다.
- **창을 닫아도 계속 진행**: 요청은 대기열에 들어가고 별도 프로그램이 차례로 처리합니다.
- **브라우저에서 바로 보기**: PDF, Word, Excel, PowerPoint, Markdown, HTML, 코드, 이미지를 미리 봅니다.
- **팀 공유**: 내 작업공간에서 확인한 파일만 팀 공유로 옮깁니다.
- **관리자 점검**: 전체 검색, 작업 기록, 보관함 복구, 계정 관리를 한곳에서 합니다.

| 봇 | 맡는 일 | 결과 |
|---|---|---|
| 리서치 | 자료 조사, 비교, 기술 검토 | 결론, 비교표, 출처, 다음 할 일 |
| 개발 | 코드 수정, 실행, 테스트 | 변경 요약, 검증 결과, 남은 위험 |
| 요약·보고 | 회의록, 요구사항, 보고서 | 요약, 결정 사항, 할 일 |
| 관리자 | 계정·권한·봇 설정 점검 (관리자 전용) | 점검 문서 |

## 실행하기

| 필요한 것 | 쓰이는 곳 |
|---|---|
| Python 3.10 이상 | 서버. 추가 패키지는 없습니다 |
| Node.js 20.19 이상 | 화면 빌드 |
| LibreOffice, poppler | PDF·Office 미리보기. 없으면 Word·PowerPoint는 텍스트로만 보입니다 |
| [Hermes Agent](https://github.com/NousResearch/hermes-agent) | 봇 실행. 없으면 파일 기능만 쓸 수 있습니다 |

```bash
cd frontend && npm ci && npm run build && cd ..
```

```bash
./scripts/start.sh
```

`http://127.0.0.1:8787` 로 접속합니다. 처음 켜면 예시 계정(`admin`, `user1`~`user7`)을 만들고, 비밀번호를 `~/workroom/admin/portal_initial_passwords.txt` 에 적어 둡니다. 계정 구성은 [`scripts/setup_workspaces.py`](scripts/setup_workspaces.py) 에서 바꿉니다.

서버와 작업 처리기를 따로 켤 수도 있습니다.

```bash
python3 -m scripts.setup_workspaces   # 처음 한 번
python3 -m workroom                   # 웹 서버
python3 -m workroom.agent.worker      # 봇 요청 처리
```

### 설정

`start.sh` 는 저장소 루트의 `.env` 를 읽습니다. [`.env.example`](.env.example) 을 복사해 쓰면 됩니다.

| 변수 | 뜻 | 기본값 |
|---|---|---|
| `WORKROOM_HOME` | 작업공간 폴더 | `~/workroom` |
| `WORKROOM_BIND` | 접속을 받을 주소 (처음 설정할 때만 적용) | `127.0.0.1` |
| `WORKROOM_PORT` | 포트 (처음 설정할 때만 적용) | `8787` |
| `HERMES_BIN` | 에이전트 실행 파일 | `hermes` |
| `HERMES_JOB_TIMEOUT_SECONDS` | 요청 하나의 제한 시간 | `900` |

기본값은 이 컴퓨터에서만 접속됩니다. 다른 기기에서도 쓰려면 HTTPS를 처리하는 프록시를 앞에 두세요. 주소와 포트를 나중에 바꾸려면 `~/workroom/admin/portal/portal_config.json` 을 고칩니다.

## 권한

| 공간 | 볼 수 있는 사람 |
|---|---|
| 개인 작업공간 | 본인 |
| 팀 공유 | 같은 팀 |
| 전체 | 관리자 |

- 접근 판정은 [`workroom/core/scopes.py`](workroom/core/scopes.py) 에 모여 있습니다.
- 지운 파일은 보관함으로 가고, 관리자가 되돌릴 수 있습니다.
- 권한 밖 접근은 막고 이유를 기록합니다.
- 비밀번호는 PBKDF2로 저장하고, 로그인에 5번 실패하면 10분 동안 막습니다.

봇은 Hermes Agent의 터미널 도구를 씁니다. 지시문으로 작업 폴더를 벗어나지 말라고 하지만 운영체제 수준의 격리는 아닙니다. 믿을 수 있는 사람끼리 쓰는 환경을 전제로 합니다.

## 구조

```text
workroom/
  core/      설정, 권한 판정, 세션, 파일 이력
  agent/     봇 역할, 스킬 선택, 대기열, 작업 처리기
  files/     파일 정보, 미리보기, 내려받기
  admin/     전체 검색, 보관함, 작업 기록
  web/       주소 연결, 로그인, 업로드
    api/     화면이 부르는 JSON API (파일, 공유·보관, 봇, 계정, 관리자)
frontend/src/components/
  workspace/ 폴더 목록, 파일 상세, 팀 공유
  agent/     봇 대화, 참고 자료 고르기
  admin/     관리자 화면 다섯 개
scripts/     시작, 계정 설정, 비밀번호 초기화, 정리, 자체 점검
tests/       업로드, 작업 처리기, 파일 이력 단위 테스트
```

백엔드는 웹 프레임워크 없이 Python 표준 라이브러리로 만들었습니다. 봇 요청은 JSONL 파일에 쌓고 파일 잠금으로 동시 쓰기를 막습니다. 그래서 macOS와 Linux에서만 돌아갑니다.

## 막혔을 때

| 증상 | 확인할 것 |
|---|---|
| "Python 3.10 이상이 필요합니다" 라며 안 켜짐 | macOS에 딸린 `python3` 은 3.9일 수 있습니다. `PYTHON=python3.13 ./scripts/start.sh` 처럼 새 버전을 지정합니다 |
| "화면을 먼저 빌드하세요" 라며 안 켜짐 | `frontend` 에서 `npm ci && npm run build` 를 먼저 실행합니다 |
| 봇 요청이 계속 "대기중" | 작업 처리기가 꺼져 있습니다. `start.sh` 로 켜거나 `python3 -m workroom.agent.worker` 를 따로 실행합니다 |
| 봇 요청이 바로 실패함 | `hermes` 명령이 실행되는지, `HERMES_BIN` 이 맞는지 봅니다 |
| Word·PowerPoint가 글자로만 보임 | LibreOffice와 poppler를 설치합니다 |
| 비밀번호를 잊음 | `python3 -m scripts.reset_password 아이디` 를 실행하고 포털을 다시 켭니다 |

## 테스트

```bash
python3 -m unittest discover -s tests
```

포털을 켠 상태에서 아래 두 가지를 더 돌립니다. 테스트 파일을 만들므로 포털과 테스트 모두 `WORKROOM_HOME` 을 임시 폴더로 바꿔서 실행하세요. 포트를 바꿨으면 `PORTAL_BASE_URL` 도 맞춥니다.

```bash
python3 -m scripts.selftest            # API, 권한, 미리보기
cd frontend && npx playwright test     # 데스크톱과 휴대폰 화면
```

## 라이선스

[MIT](LICENSE)
