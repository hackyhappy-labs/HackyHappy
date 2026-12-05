# HackyHappy Labs — 통합 AI 플랫폼

**OpenWebUI · Twilio AI 전화비서 · Telegram Webhook Bridge · Browser Agent · Reservation Addon · WebRTC · AI 보안 관제**

이 문서는 `HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205.zip` 패키지의 README입니다. 설치 명령과 구성 설명은 해당 통합 ZIP의 실제 파일 및 `install.sh` 동작을 기준으로 작성했습니다.

> **중요:** 이 패키지는 신규 VPS용 순차 설치 번들입니다. 기존 HackyHappy 운영 서버를 초기화하거나 덮어쓰는 업그레이드 패키지가 아닙니다. 기존 컨테이너·볼륨·데이터가 있는 서버에서는 설치를 진행하지 말고 먼저 별도 신규 VPS를 준비하세요.

## 1. 패키지 구성

`./install.sh --fresh`는 아래 구성요소를 순서대로 설치합니다.

1. **HackyHappy 본체** — OpenWebUI, Twilio Bot, 캘린더 및 본체 서비스
2. **Browser Agent v6.5.0** — 웹 탐색·브라우저 작업 서비스
3. **Telegram Webhook Bridge** — 기존 Telegram Bot 하나를 재사용하는 Webhook 수신 브리지
4. **Reservation Addon** — 예약 요청·승인·상태·이력 관리용 별도 Compose 서비스

OpenWebUI 도구 자동 등록 대상:

| 도구 | Tool ID | 등록 및 설정 |
|---|---|---|
| Browser Agent | `ai_browser_agent` | 설치 과정에서 자동 등록 및 Valve 설정 시도 |
| Reservation Addon | `hackyhappy_reservation_addon` | 설치 과정에서 자동 등록 및 Valve 설정 시도 |

자동 등록은 관리자 API 접근 등 조건에 따라 건너뛰거나 실패할 수 있습니다. 설치가 중단되지 않고 수동 등록 안내가 출력될 수 있으므로 설치 로그를 확인하세요.

## 2. 주요 기능

- OpenWebUI 기반 AI 채팅 및 문서 RAG
- Twilio 전화 수신·발신 및 SMS 기능
- 개인용(`personal`) / 고객 상담용(`customer`) 운영 모드
- 캘린더 조회·등록·수정·삭제 및 알림 연동
- 기존 Telegram Bot을 재사용하는 Webhook Bridge
- Telegram 음성 메시지 등 Bridge에 포함된 기존 기능
- Browser Agent를 통한 웹 탐색 및 데이터 추출
- Reservation Addon의 호텔·식당·병원·KTX·SRT 예약 요청 관리
- WebRTC 1:1 영상 통화 구성요소
- SSH·Nginx·CrowdSec 관련 AI 보안 관제 구성요소

기능의 실제 사용 가능 여부는 설치 설정, 외부 계정/API 키, 도메인·HTTPS 구성, 각 서비스의 실행 상태에 따라 달라집니다.

## 3. 예약 기능의 범위와 제한

Reservation Addon은 예약 요청을 공통 절차로 접수하고 사용자 확인, 필요한 관리자 승인, 상태 및 처리 이력을 관리하는 계층입니다.

- 검색 결과나 예약 초안은 예약 확정이 아닙니다.
- 관리자 승인은 Provider의 실제 예약 확정과 다릅니다.
- 실시간 객실·좌석·진료시간 조회, 실제 예약·취소, 결제 및 승차권 발권은 해당 Provider 연동이 구현·설정된 경우에만 가능합니다.
- Mock 또는 연결되지 않은 Provider는 실제 예약을 실행하지 않습니다.
- 실제 예약 실행, 전화, 결제, 발권을 테스트하지 말고 초기 설치 검증은 읽기 전용 요청과 테스트 데이터로 진행하세요.

## 4. 설치 전 준비

### 서버

- 새 Ubuntu VPS 권장
- sudo 권한이 있는 일반 Linux 사용자
- Docker 및 Docker Compose 설치·실행 권한
- SSH 접속 및 안정적인 네트워크
- 사용할 도메인과 DNS A 레코드 설정 권한
- Nginx 및 HTTPS 인증서 설정에 필요한 환경
- 모델, 음성 기능, 브라우저 작업, 데이터 보관량에 맞는 RAM·CPU·디스크

`install.sh --check`는 서버 자원 성능을 측정하지 않습니다. 실제 자원 요구량은 활성화할 기능과 모델에 따라 달라집니다.

### 외부 계정 및 인증정보

사용할 기능에 해당하는 항목을 준비합니다.

- Twilio Account SID, Auth Token, 전화번호 — 전화·SMS 기능 사용 시
- 사용할 AI 모델/API 제공자의 키 — 선택한 AI 모드에 따라
- Telegram Bot Token 및 관리자 Telegram 숫자 ID — Telegram Bridge 사용 시
- 외부 HTTPS 도메인 — Telegram Webhook 및 외부 서비스 연결에 필요
- OpenWebUI 관리자 계정/API Key — 도구 자동 등록 및 연동 설정에 필요
- Browser Agent 및 Reservation Addon에 필요한 API 토큰·설정값

API 키, Bot Token, 비밀번호, 관리자 토큰을 README나 GitHub에 기록하지 마세요.

## 5. Windows에서 VPS로 ZIP 업로드

다운로드한 통합 ZIP을 Windows PowerShell에서 VPS의 일반 사용자 홈 디렉터리로 복사합니다.

```powershell
scp .\HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205.zip YOUR_VPS_USERNAME@YOUR_SERVER_IP:~/
```

`YOUR_SERVER_IP`는 실제 VPS IP 또는 SSH 접속 주소로 바꾸세요. 사용자명도 실제 VPS 계정에 맞게 바꾸세요.

VPS에 접속합니다.

```powershell
ssh YOUR_VPS_USERNAME@YOUR_SERVER_IP
```

## 6. VPS에서 압축 해제 및 사전 검사

아래 명령은 **sudo가 아닌 일반 사용자 계정**으로 실행합니다.

```bash
cd "$HOME" || exit 1

unzip -q HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205.zip

cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205" || exit 1

chmod +x install.sh

./install.sh --check
```

정상적인 정적 사전검사 결과 예시:

```text
[PASS] 필수 소스, Webhook 기본값, Bash 문법 검사
정적 사전검사입니다. Docker 서비스 설치나 Telegram Webhook 수신을 검증하지 않습니다.
```

검사가 실패하면 설치를 진행하지 마세요. ZIP을 다시 확인하고 누락 파일·압축 해제 경로·오류 내용을 먼저 해결해야 합니다.

한국어 설치 안내를 터미널에서 확인하려면:

```bash
./install.sh --guide
```

## 7. 신규 VPS 통합 설치

**아래 명령은 신규 VPS임을 확인한 뒤에만 실행하세요.**

```bash
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205" || exit 1

./install.sh --fresh
```

- `sudo`를 붙이지 마세요. root가 아닌 sudo 권한 일반 사용자로 실행합니다.
- 설치기가 새 VPS이며 기존 데이터가 없음을 확인하는 `YES` 입력을 요구합니다.
- `YES`를 입력하기 전에 서버와 Docker 상태를 다시 확인하세요.
- 설치기는 본체·Browser Agent·Telegram Bridge·Reservation Addon을 차례로 진행합니다.
- 각 설치 스크립트가 묻는 도메인, 관리자 계정, 전화번호, API 키, Bot Token 및 관리자 ID를 입력합니다.
- 비밀정보는 화면 캡처·공개 채팅·GitHub에 남기지 마세요.

### 설치기가 중단되는 조건

`install.sh --fresh`는 다음 조건에서 자동으로 중단합니다.

- root 계정으로 실행한 경우
- `$HOME/HackyHappy-OpenWebUI` 경로가 이미 존재하는 경우
- `$HOME/telegram-openwebui-bridge` 경로가 이미 존재하는 경우
- Docker가 실행 중이고 기존 컨테이너가 감지되는 경우
- 사전검사에서 필수 소스 또는 문법 검사가 실패하는 경우
- 신규 서버 확인 질문에 `YES`를 입력하지 않은 경우

기존 경로 또는 컨테이너가 감지되면 임의로 삭제하지 마세요. 이 패키지는 기존 운영 서버를 자동으로 초기화하지 않습니다.

## 8. 설치 순서별 세부 안내

### 8.1 HackyHappy 본체

첫 번째 단계에서 본체 설치 스크립트가 실행됩니다. 서비스 모드, 관리자 전화번호, Twilio 정보, 서버 도메인, OpenWebUI 관리자 정보, AI 모드 및 선택 기능을 질문할 수 있습니다.

- 개인용 또는 고객 상담용 모드를 선택합니다.
- 전화 기능을 사용하지 않을 경우 관련 외부 서비스 설정을 건너뛸 수 있는지 설치 화면의 선택지를 확인합니다.
- 실제 사용하려는 AI 모드에 맞는 API 키를 입력합니다.
- 관리자 PIN 등 설치 중 생성·표시되는 인증정보는 안전한 비밀번호 관리자에 보관합니다.

### 8.2 Browser Agent

본체 설치가 끝나면 Browser Agent v6.5.0 설치가 진행됩니다. 통합 설치기는 먼저 `--dry-run`을 실행한 뒤 실제 설치 스크립트를 호출합니다.

OpenWebUI Tool 등록 결과를 확인하세요.

- Tool ID: `ai_browser_agent`
- Valve 설정 대상: `BROWSER_AGENT_URL`, `BROWSER_AGENT_API_KEY`

자동 등록이 건너뛰어졌거나 실패하면 설치 로그의 수동 등록 안내를 따르세요. 상세 내용은 `components/HackyHappy-Browser-Agent-v6.5.0/README-KO.md`를 참고하세요.

### 8.3 Telegram Webhook Bridge

Bridge는 기존 Telegram Bot을 재사용하도록 구성됩니다. 별도의 두 번째 Bot을 만들지 마세요.

설치 단계에서 HTTPS 도메인, 기존 Bot Token, 관리자 Telegram 숫자 ID, OpenWebUI API Key 등 요청되는 값을 입력합니다. 설치 스크립트는 Nginx의 `/telegram-webhook` 경로 및 Webhook 설정을 구성합니다.

**운영 주의:** Bridge 시작·재생성 과정에서 `python-telegram-bot`이 `.env`의 설정을 사용해 Webhook을 다시 등록할 수 있습니다. 운영 중인 Bot의 Webhook 값이 달라지지 않도록 정확한 도메인과 기존 설정을 입력해야 합니다. `getUpdates` 폴링, `drop_pending_updates`, `deleteWebhook` 등을 임의로 실행하지 마세요. 상세 분석은 `HackyHappy/TELEGRAM-BRIDGE-WEBHOOK-SAFETY-KO.md`를 참고하세요.

### 8.4 Reservation Addon

마지막 단계에서 Reservation Addon이 별도 Compose 프로젝트로 설치되고 Telegram Bridge와 연동됩니다.

기본 구성 정보:

- Addon API 컨테이너 내부 주소: `http://reservation-addon:8000`
- 호스트 로컬 API 바인딩: `127.0.0.1:8002`
- OpenWebUI Tool ID: `hackyhappy_reservation_addon`
- Tool 소스: `HackyHappy/reservation-addon-release/reservation-addon/openwebui-tool/reservation_addon.py`

사용자 토큰과 관리자 토큰은 홈 디렉터리의 다음 파일에 저장되며 파일 권한은 제한되어야 합니다.

```text
~/reservation-addon-user-token.txt
~/reservation-addon-admin-token.txt
```

이 파일들을 공개 채널이나 GitHub에 올리지 마세요.

OpenWebUI 계정이 한 개일 때는 실제 API 조회 결과에 따라 사용자 매핑을 자동 시도합니다. 계정이 여러 개이거나 조회가 불가능하면 자동 추측하지 않고 매핑을 건너뜁니다. 이 경우 실제 OpenWebUI 계정 이메일 또는 ID를 확인한 뒤 아래처럼 다시 설정할 수 있습니다.

```bash
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205" || exit 1

bash HackyHappy/reservation-addon-release/configure-integrated-addon.sh \
  --openwebui-user-email '실제_OpenWebUI_계정_이메일'
```

또는 실제 사용자 ID를 알고 있다면:

```bash
bash HackyHappy/reservation-addon-release/configure-integrated-addon.sh \
  --openwebui-user-id '실제_OpenWebUI_사용자_ID'
```

실제 계정 정보를 확인하지 않고 임의 ID를 입력하지 마세요.

## 9. 설치 후 확인

각 Compose 프로젝트의 상태를 확인합니다.

```bash
cd "$HOME/HackyHappy-OpenWebUI" && docker compose ps

cd "$HOME/telegram-openwebui-bridge" && docker compose ps
```

Reservation Addon:

```bash
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205/HackyHappy/reservation-addon-release/reservation-addon" || exit 1

docker compose \
  --project-directory . \
  --project-name hackyhappy-reservation-addon \
  --env-file .bridge-network.env \
  -f compose.yaml \
  -f compose.bridge-network.override.yaml \
  ps
```

기본 Health 확인:

```bash
curl -fsS http://127.0.0.1:3000/health
curl -fsS http://127.0.0.1:8002/health
```

해당 포트가 실제 설치 설정에서 변경되었다면 설치된 Compose 설정을 기준으로 확인하세요. Health 응답 하나만으로 전체 기능이 검증된 것은 아닙니다.

오류가 있으면 해당 프로젝트 디렉터리에서 로그를 확인합니다.

```bash
docker compose logs --tail 100
```

## 10. OpenWebUI Tool 등록 및 Valve 확인

설치 로그에서 아래 항목을 확인합니다.

- Browser Agent Tool `ai_browser_agent` 등록 성공 여부
- Reservation Addon Tool `hackyhappy_reservation_addon` 등록 성공 여부
- Valve 설정 저장 여부
- 실제 OpenWebUI 사용자 ID 매핑 여부

OpenWebUI 관리자 화면에서 Workspace → Tools로 이동해 두 도구가 보이는지 확인합니다. 각 도구의 Valve 설정을 열어 URL과 인증 설정이 올바른지 확인하세요. 기존 Valve 값은 자동 설정기가 보존할 수 있으므로 기존 값이 있다고 해서 새 값으로 무조건 덮어쓰지 마세요.

자동 등록이 실패한 경우 설치 로그 및 아래 문서를 확인합니다.

- `HackyHappy/lib/README.md`
- `HackyHappy/reservation-addon-release/CONFIGURE-INTEGRATED-ADDON-KO.md`
- `components/HackyHappy-Browser-Agent-v6.5.0/README-KO.md`

## 11. Telegram Webhook 확인 시 주의사항

Telegram Webhook 상태 확인 및 변경은 운영 Bot에 영향을 줄 수 있습니다.

- `setWebhook`, `deleteWebhook`, `getUpdates`, `drop_pending_updates` 명령을 임의로 실행하지 마세요.
- 동일 Bot Token을 사용하는 별도 polling 프로세스를 동시에 실행하지 마세요.
- Bot Token이 포함된 URL이나 명령을 터미널 기록·스크린샷·채팅에 남기지 마세요.
- Webhook 상태의 읽기 전용 확인도 운영 연결을 조회하므로 실제 운영 Bot을 대상으로 할 때는 목적과 영향을 확인하세요.

상세 내용: `HackyHappy/TELEGRAM-BRIDGE-WEBHOOK-SAFETY-KO.md`

## 12. 문제 해결

### `install.sh --check`에서 필수 파일 오류

```bash
pwd
find . -maxdepth 4 -type f | sort | head -250
```

ZIP을 완전히 압축 해제했는지, 패키지 최상위 디렉터리에서 실행했는지 확인합니다.

### 기존 설치 경로 또는 Docker 컨테이너 감지

```bash
docker ps -a --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
docker volume ls
docker network ls
```

기존 컨테이너·볼륨·네트워크를 무조건 삭제하지 마세요. 다른 서비스의 데이터일 수 있습니다. 신규 VPS에 설치하려는 경우 별도 서버를 사용하는 것이 안전합니다.

### Browser Agent 문제

```bash
cd "$HOME/HackyHappy-OpenWebUI"
docker compose ps browser-agent
docker compose logs --tail 150 browser-agent
```

### Telegram Bridge 문제

```bash
cd "$HOME/telegram-openwebui-bridge"
docker compose ps
docker compose logs --tail 150
```

Webhook URL·HTTPS 인증서·Nginx `/telegram-webhook` 라우팅·Bot Token 설정을 확인하되, 비밀정보는 출력하거나 공유하지 마세요.

### Reservation Addon 문제

```bash
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205/HackyHappy/reservation-addon-release/reservation-addon"

docker compose \
  --project-directory . \
  --project-name hackyhappy-reservation-addon \
  --env-file .bridge-network.env \
  -f compose.yaml \
  -f compose.bridge-network.override.yaml \
  ps

docker compose \
  --project-directory . \
  --project-name hackyhappy-reservation-addon \
  --env-file .bridge-network.env \
  -f compose.yaml \
  -f compose.bridge-network.override.yaml \
  logs --tail 150 migrate api notification-worker
```

## 13. 보안 및 데이터 보호

- `.env`, Docker Secrets, API 키, Bot Token, 관리자·사용자 토큰을 GitHub에 올리지 마세요.
- 토큰 파일 권한과 백업 파일 권한을 제한하세요.
- 내부 서비스 포트를 공용 인터넷에 직접 노출하지 마세요. 공개 접속은 필요한 HTTPS Reverse Proxy 경로로 제한하세요.
- 운영 서버에서 Docker 전체 초기화, `docker system prune --volumes`, `docker compose down -v`, 볼륨 삭제를 무심코 실행하지 마세요.
- 이 패키지의 `install.sh --fresh`는 Docker 전체 초기화를 수행하지 않습니다.

## 14. 검증 범위와 한계

통합 패키지의 개발 단계에서는 정적 검사, Bash/Python 문법 검사, 가짜 OpenWebUI 서버·스텁을 이용한 자동 등록 테스트 및 시뮬레이션 테스트가 수행되었습니다. 그러나 개발 테스트 통과는 다음 항목의 실제 성공을 보증하지 않습니다.

- 새 VPS에서 실제 Docker 이미지 빌드 및 모든 컨테이너 기동
- 공용 인터넷을 통한 실제 Telegram Webhook 수신
- 실제 OpenWebUI UI에서 Tool/Valve 저장 및 호출
- 외부 Provider를 통한 실예약·전화·결제·승차권 발권

따라서 설치 완료 메시지와 실제 운영 검증을 구분하세요. 각 서비스 상태, 로그, Health, Webhook 수신, OpenWebUI 도구 호출을 실제 서버에서 별도로 확인해야 합니다.

## 15. 패키지 내부 주요 문서

| 문서 | 설명 |
|---|---|
| `INSTALL-KO.md` | 통합 설치 안내 |
| `INSTALL-EN.md` | English installation guide |
| `INTEGRATION-CHANGELOG-20261205-KO.md` | 2026-12-05 통합 변경 요약 |
| `HackyHappy/reservation-addon-release/CONFIGURE-INTEGRATED-ADDON-KO.md` | Addon 통합 설정 |
| `HackyHappy/TELEGRAM-BRIDGE-WEBHOOK-SAFETY-KO.md` | Telegram Webhook 안전 점검 |
| `components/HackyHappy-Browser-Agent-v6.5.0/README-KO.md` | Browser Agent 상세 안내 |

---

**설치 핵심 명령 요약**

```bash
cd "$HOME"
unzip -q HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205.zip
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205"
chmod +x install.sh
./install.sh --check
./install.sh --guide
./install.sh --fresh
```

`--fresh`는 신규 VPS 전용입니다. 기존 운영 서버를 초기화하는 명령이 아닙니다.
