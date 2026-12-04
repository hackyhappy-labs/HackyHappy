# HackyHappy Labs Complete Platform
## 신규 VPS 최초 설치 가이드

- 대상 패키지: `HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.zip`
- 기준일: 2026-12-05
- 설치 방식: 신규 Ubuntu VPS에서 통합 설치기 실행
- 구성 순서: HackyHappy 본체 → Browser Agent v6.5.0 → Telegram Webhook Bridge → Reservation Addon → OpenWebUI Tool 수동 등록
- 중요: 이 문서는 위 ZIP의 실제 파일 구조와 `install.sh`, 구성요소 설치 스크립트를 기준으로 작성했습니다.

---

## 1. 설치 전에 반드시 알아둘 사항

이 패키지는 기존 운영 서버에 덮어씌우는 업데이트 패키지가 아니라 **새 VPS용 통합 설치 번들**입니다.

통합 설치기는 아래 조건을 확인합니다.

1. `$HOME/HackyHappy-OpenWebUI` 경로가 이미 존재하면 중단합니다.
2. `$HOME/telegram-openwebui-bridge` 경로가 이미 존재하면 중단합니다.
3. Docker가 실행 중이고 기존 컨테이너가 하나라도 발견되면 중단합니다.
4. 사용자가 `YES`를 입력해야 설치를 진행합니다.
5. 각 구성요소 설치 스크립트를 순서대로 호출합니다.

### 절대로 실행하지 말아야 할 명령

이 패키지의 최초 설치 과정에서 Docker 전체 초기화는 필요하지 않습니다. 아래 명령을 임의로 실행하지 마세요.

```bash
docker system prune -af --volumes
docker volume prune -f
docker rm -f $(docker ps -aq)
```

특히 본체 설치 스크립트에는 `--reset-docker` 옵션이 있습니다. 이 옵션은 모든 Docker 컨테이너·이미지·볼륨·사용자 정의 네트워크와 HackyHappy 데이터 디렉터리를 삭제할 수 있습니다.

**통합 설치는 `./install.sh --fresh`만 사용하고, 본체 스크립트를 `--reset-docker` 옵션으로 실행하지 마세요.**

이미 다른 서비스나 데이터가 있는 서버라면 이 가이드를 그대로 실행하지 말고, 먼저 별도 신규 VPS를 준비하세요. 통합 설치기는 기존 Docker 컨테이너가 감지되면 자동 삭제하지 않고 중단합니다.

---

## 2. 설치 구성

| 순서 | 구성요소 | 주요 역할 |
|---|---|---|
| 1 | HackyHappy 본체 | OpenWebUI, Twilio Bot, Qdrant, Redis 및 본체 서비스 |
| 2 | Browser Agent v6.5.0 | 브라우저 자동화 API 및 OpenWebUI 연동 소스 |
| 3 | Telegram Webhook Bridge | 기존 Telegram Bot 하나를 Webhook 방식으로 연결 |
| 4 | Reservation Addon | 호텔·식당·병원·열차 등 예약 요청을 관리하는 별도 API |
| 5 | OpenWebUI Tool 설정 | 예약 Addon 및 Browser Agent Python Tool 등록 |

Reservation Addon은 별도 Docker Compose 프로젝트로 실행됩니다. Addon API 컨테이너는 호스트의 `127.0.0.1:8002`에 바인딩되고, OpenWebUI/Bridge 내부 통신은 Docker 네트워크의 `reservation-addon:8000` 주소를 사용하도록 패키지 설정이 작성되어 있습니다.

### 설치 후 주요 주소와 포트

| 항목 | 주소/포트 | 용도 |
|---|---|---|
| OpenWebUI | `http://127.0.0.1:3000` | 로컬 점검용 |
| Browser Agent | `127.0.0.1:8001` | 브라우저 에이전트 API |
| Reservation Addon | `127.0.0.1:8002` | Addon API 호스트 점검 |
| Telegram Bridge Webhook | `https://도메인/telegram-webhook` | Telegram 업데이트 수신 |
| Telegram Bridge Health | 컨테이너 내부 `8444` | Bridge 상태 점검 |
| Telegram Bridge Dashboard | 로컬 `8445` | 관리자 점검용, 공개 인터넷에 직접 노출하지 않음 |

외부 공개 포트는 실제 본체/Nginx 설정에 따릅니다. OpenWebUI, Browser Agent, Addon 관리 포트를 인터넷에 직접 공개하지 마세요. HTTPS는 도메인과 Nginx/TLS 구성이 정상이어야 합니다.

---

## 3. VPS 준비

### 3-1. 권장 준비 사항

- Ubuntu 24.04 LTS 신규 VPS 권장
- sudo 권한이 있는 일반 사용자 계정
- Docker를 설치하고 실행할 수 있는 권한
- 도메인 및 HTTPS 인증서/Nginx 설정을 준비할 수 있는 환경
- 충분한 디스크 공간과 메모리
- SSH 접속 및 안정적인 네트워크 연결

실제 필요한 CPU/RAM/디스크 용량은 선택한 모델, 음성 기능, 브라우저 작업량, 보관 데이터에 따라 달라집니다. 이 ZIP의 `--check`는 서버 자원 적합성을 벤치마크하지 않습니다.

### 3-2. DNS 준비

사용할 도메인의 DNS A 레코드가 신규 VPS의 공인 IPv4 주소를 가리키도록 설정합니다.

예시:

```text
A    ai.example.com    신규_VPS_공인_IP
```

`ai.example.com`은 예시입니다. 실제 본인 도메인으로 바꾸세요.

DNS 전파가 끝났는지 확인합니다.

```bash
getent ahosts ai.example.com
```

출력된 IP가 신규 VPS의 공인 IP와 일치해야 합니다.

### 3-3. 방화벽

SSH 접속을 유지하면서 필요한 웹 서비스 포트만 공개하세요.

일반적으로 다음을 확인합니다.

- SSH: 사용 중인 SSH 포트
- HTTP: 80 (인증서 발급/HTTP 리다이렉트에 필요한 경우)
- HTTPS: 443

`3000`, `8001`, `8002`, `8444`, `8445` 등 내부 서비스 포트를 공인 인터넷에 직접 공개하지 마세요. 실제 필요한 포트와 네트워크 정책은 본체 설치 결과 및 Nginx 설정에 맞춰 확인합니다.

---

## 4. ZIP 파일 업로드

다운로드한 파일은 다음 두 개입니다.

```text
HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.zip
HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.sha256
```

두 파일을 VPS의 일반 사용자 홈 디렉터리로 업로드합니다. 예를 들어 Windows PowerShell에서:

```powershell
scp .\HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.zip 사용자명@서버주소:~/
scp .\HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.sha256 사용자명@서버주소:~/
```

`사용자명`과 `서버주소`는 실제 값으로 바꾸세요.

VPS에 SSH 접속합니다.

```bash
ssh 사용자명@서버주소
```

현재 사용자와 서버를 확인합니다.

```bash
whoami
hostname
pwd
```

root 계정이 아닌 sudo 권한이 있는 일반 사용자로 진행합니다.

---

## 5. 체크섬 확인 및 압축 해제

홈 디렉터리에서 실행합니다.

```bash
cd "$HOME" || exit 1

sha256sum -c HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.sha256
```

정상이라면 다음과 같이 표시됩니다.

```text
HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.zip: OK
```

체크섬이 일치하지 않으면 설치하지 마세요. ZIP을 다시 다운로드하고 SHA256 파일도 같은 배포본에서 다시 받으세요.

압축을 풉니다.

```bash
cd "$HOME" || exit 1
unzip -q HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.zip
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204" || exit 1
```

압축 해제 구조를 확인합니다.

```bash
pwd
ls -lah
find . -maxdepth 3 -type f | sort | head -200
```

정상적인 최상위 구조는 다음과 같습니다.

```text
HackyHappy-Labs-Complete-Platform-20261204/
├── install.sh
├── INSTALL-KO.md
├── README.md
├── FRESH-INSTALL-CHANGELOG-20261204.md
├── HackyHappy/
│   ├── HackyHappy-FULL-INSTALL-...sh
│   ├── setup-telegram-bridge-calendar-hackyhappy-paths.sh
│   └── reservation-addon-release/
│       ├── configure-integrated-addon.sh
│       └── reservation-addon/
│           ├── compose.yaml
│           └── openwebui-tool/
│               └── reservation_addon.py
└── components/
    └── HackyHappy-Browser-Agent-v6.5.0/
        ├── install-browser-agent-v6.5.0.sh
        └── browser-agent/
```

---

## 6. 통합 설치기 사전 검사

실행 권한을 부여합니다.

```bash
chmod +x install.sh
```

먼저 정적 사전 검사를 실행합니다.

```bash
./install.sh --check
```

정상 출력 예시:

```text
[PASS] 필수 소스, Webhook 기본값, Bash 문법 검사
정적 사전검사입니다. Docker 서비스 설치나 Telegram Webhook 수신을 검증하지 않습니다.
```

이 검사는 다음 항목을 확인합니다.

- 필수 설치 스크립트가 있는지
- Browser Agent 소스가 있는지
- Telegram Bridge 소스가 있는지
- Reservation Addon Compose 및 OpenWebUI Tool 소스가 있는지
- 본체 설치 스크립트의 Telegram Webhook 기본값이 있는지
- 주요 Bash 스크립트 문법이 정상인지

**`--check` 통과는 실제 Docker 설치/기동 성공을 의미하지 않습니다.** 실제 서비스 기동과 Telegram Webhook 수신은 설치 후 별도로 확인해야 합니다.

한국어 설치 안내를 다시 보려면:

```bash
./install.sh --guide
```

---

## 7. 신규 설치 전 최종 확인

통합 설치기는 기존 설치와 충돌하지 않도록 사전 조건을 확인합니다.

```bash
echo "===== 사용자 ====="
whoami

echo
echo "===== 기존 설치 경로 ====="
for p in "$HOME/HackyHappy-OpenWebUI" "$HOME/telegram-openwebui-bridge"; do
  if [ -e "$p" ]; then
    echo "[STOP] 기존 경로 존재: $p"
  else
    echo "[OK] 없음: $p"
  fi
done

echo
echo "===== Docker 컨테이너 ====="
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  docker ps -a --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
else
  echo "Docker가 아직 설치되지 않았거나 실행되지 않았습니다."
fi
```

다음 중 하나라도 해당하면 설치를 진행하지 마세요.

- 다른 서비스가 Docker를 사용 중임
- 기존 OpenWebUI 또는 Telegram Bridge 설치 디렉터리가 있음
- 기존 Docker 볼륨에 보존해야 할 데이터가 있음
- 서버가 실제 신규 설치용인지 확실하지 않음

통합 설치기는 기존 컨테이너를 발견하면 삭제하지 않고 중단합니다. 이때 컨테이너를 지워서 강제로 진행하지 말고, 신규 VPS인지부터 다시 확인하세요.

---

## 8. 통합 설치 실행

모든 사전 조건이 맞으면 실행합니다.

```bash
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204" || exit 1
./install.sh --fresh
```

설치기가 다음 확인을 요청합니다.

```text
새 VPS이며 기존 데이터가 없음을 확인했습니까? (YES 입력):
```

정말 신규 VPS이며 보존할 기존 서비스/데이터가 없을 때만 다음을 입력합니다.

```text
YES
```

그렇지 않으면 `Ctrl+C`로 중단하세요.

### 8-1. 1단계 — HackyHappy 본체

설치기가 본체 설치 스크립트를 실행합니다. 화면에 표시되는 질문에 순서대로 답합니다.

주요 설정 항목:

- 서비스 모드
  - `1`: 고객 상담용
  - `2`: 개인용 AI 비서
- LLM 제공자 및 API Key
- 공개 도메인 및 서비스 관련 설정
- Twilio 계정/전화 관련 설정
- 기타 본체 기능에 필요한 인증값

민감한 키/토큰은 입력할 때 화면에 노출되지 않는 방식으로 입력됩니다. 입력값을 채팅, GitHub, 문서, 스크린샷에 붙여 넣지 마세요.

모델 제공자 API Key는 본인이 발급받은 키를 사용합니다. 설치기 질문에서 선택하지 않은 공급자의 키를 임의로 넣지 마세요.

본체 설치가 끝난 뒤 통합 설치기는 아래 파일을 확인합니다.

```text
~/HackyHappy-OpenWebUI/docker-compose.yml
~/HackyHappy-OpenWebUI/.env
```

파일이 생성되지 않으면 다음 단계로 넘어가지 않고 중단합니다.

### 8-2. 2단계 — Browser Agent v6.5.0

통합 설치기는 Browser Agent의 `--dry-run` 사전 점검 후 설치를 실행합니다.

설치기는 다음 작업을 수행합니다.

- Browser Agent 소스 파일을 본체 설치 디렉터리 아래에 배치
- 필요한 API 인증값이 없을 때 생성
- 기존 `.env` 항목과 Compose 계층을 보존하면서 Browser Agent 전용 Compose overlay 추가
- Compose 전체 설정 검사
- Browser Agent 이미지 빌드
- `browser-agent` 서비스만 `--no-deps`로 시작
- 내부 Health endpoint 확인

Browser Agent API Key 등은 설치기가 생성/보관합니다. 값을 공개하지 마세요.

Multi-Agent 기능을 실제로 사용하려면 해당 기능에서 요구하는 LLM 제공자 키가 별도로 설정되어 있어야 합니다.

### 8-3. 3단계 — Telegram Webhook Bridge

설치기는 기존 Telegram Bot 하나를 재사용하는 Webhook Bridge를 설치합니다. 새로운 Bot을 만들거나 별도 Polling Bot을 추가하는 구조가 아닙니다.

미리 준비할 값:

1. 기존 Telegram Bot Token
2. Telegram 관리자 숫자 ID
3. OpenWebUI API Key
4. `https://`로 시작하는 공개 도메인

설치 중 다음과 같은 질문이 표시됩니다.

- Telegram Bot Token
- OpenWebUI API Key
- HTTPS 공개 서버 도메인

도메인은 `https://`를 포함해 입력합니다.

예시:

```text
https://ai.example.com
```

실제 도메인으로 바꾸세요. `http://` 주소나 도메인 없이 IP만 입력하는 방식은 통합 Webhook 설치 조건에 맞지 않습니다.

Telegram 관리자 ID는 사용자명(`@username`)이 아니라 숫자 ID를 사용합니다.

설치기는 Webhook 경로를 다음과 같이 구성합니다.

```text
https://실제도메인/telegram-webhook
```

Bridge 설정 단계에서 Telegram Webhook 등록을 시도합니다. 등록 성공 메시지를 확인하세요. 실패하면 HTTPS, Nginx 경로, DNS, 방화벽, Bot Token을 확인한 뒤 재시도 방법을 검토해야 합니다.

주의:
- Bot Token은 비밀정보입니다.
- OpenWebUI API Key도 비밀정보입니다.
- Telegram 관리자 ID를 잘못 입력하면 초기 관리자/사용자 연결이 잘못될 수 있습니다.
- 동일 Bot Token을 다른 Polling 프로그램에서 동시에 `getUpdates`로 사용하지 마세요.

### 8-4. 4단계 — Reservation Addon

통합 설치기는 Reservation Addon을 별도 Compose 프로젝트로 구성합니다.

설치 도우미가 수행하는 주요 작업:

- Addon 관리자 토큰과 사용자 토큰 생성
- Bridge 전용 토큰 생성
- 사용자 토큰의 해시를 Addon `.env`에 저장
- 평문 사용자/관리자 토큰은 홈 디렉터리의 권한 제한 파일에 저장
- 암호화 Bridge Queue 키 생성 및 Bridge secrets 디렉터리에 저장
- Addon API를 Bridge/OpenWebUI 공용 네트워크에 연결
- Addon API를 호스트 `127.0.0.1:8002`에 바인딩
- Addon 마이그레이션 및 서비스 시작
- Bridge 설정을 반영하기 위해 Telegram Bot 서비스 재시작
- Addon Health endpoint 확인

토큰 파일은 다음 위치에 생성됩니다.

```text
~/reservation-addon-user-token.txt
~/reservation-addon-admin-token.txt
```

두 파일 모두 민감정보입니다. 외부 공유 금지, GitHub 업로드 금지, 채팅창 붙여넣기 금지입니다.

OpenWebUI Tool에는 **사용자 토큰**을 사용해야 합니다. 관리자 토큰을 Tool의 `API_TOKEN`에 입력하지 마세요.

Addon의 데이터는 Docker 볼륨에 보관됩니다. 데이터베이스/증거 파일의 백업은 별도 운영 절차를 마련하세요.

---

## 9. 설치 중 입력값 준비표

설치 중 질문이 나올 때를 대비한 준비표입니다.

| 항목 | 사전 준비 | 주의사항 |
|---|---|---|
| 서비스 모드 | 고객 상담용 또는 개인용 | 목적에 맞게 선택 |
| LLM API Key | 선택한 제공자에서 발급 | 비밀값 |
| 공개 도메인 | DNS가 VPS를 가리키는 HTTPS 도메인 | `https://` 포함 |
| Twilio 정보 | 전화 기능을 사용할 경우 계정 정보 | 실제 통화는 별도 승인/설정 |
| Telegram Bot Token | 기존 Bot의 Token | 하나의 Bot만 재사용 |
| Telegram 관리자 ID | 숫자형 Telegram ID | `@username` 아님 |
| OpenWebUI API Key | OpenWebUI 관리자에서 발급 | 비밀값 |
| Reservation 사용자 토큰 | 설치기가 생성 | `reservation-addon-user-token.txt`에서 확인 |
| Reservation 관리자 토큰 | 설치기가 생성 | Tool에 사용하지 않음 |

토큰과 API Key를 문서에 기록하지 말고 안전한 비밀번호 관리자에 보관하세요.

---

## 10. 설치 완료 후 서비스 상태 확인

통합 설치기가 모든 단계를 마쳤다고 표시되면 SSH 세션에서 다음을 실행합니다.

### 10-1. HackyHappy 본체

```bash
cd "$HOME/HackyHappy-OpenWebUI" || exit 1
docker compose ps
```

로그 확인:

```bash
docker compose logs --tail 100
```

특정 서비스만 확인하려면:

```bash
docker compose logs --tail 100 open-webui
docker compose logs --tail 100 twilio-bot
```

Compose 서비스명은 실제 `docker compose config --services` 결과를 기준으로 확인하세요.

### 10-2. Browser Agent

```bash
cd "$HOME/HackyHappy-OpenWebUI" || exit 1
docker compose ps browser-agent
```

Health 확인:

```bash
curl -fsS http://127.0.0.1:8001/health
```

로그:

```bash
docker compose logs --tail 100 browser-agent
```

Health가 실패하면 컨테이너 상태, 빌드 로그, API Key 환경변수 존재 여부, Compose 네트워크를 확인합니다. 비밀값 자체를 출력하지 마세요.

### 10-3. Telegram Bridge

```bash
cd "$HOME/telegram-openwebui-bridge" || exit 1
docker compose ps
```

로그:

```bash
docker compose logs --tail 150
```

Bridge Health는 컨테이너 내부에서 확인할 수 있습니다.

```bash
docker exec telegram-openwebui-bridge \
  python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8444/health',timeout=5).read().decode())"
```

컨테이너 이름이 다르면 다음 명령으로 실제 이름을 확인하세요.

```bash
docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
```

외부 Webhook 주소는 다음 형식입니다.

```text
https://실제도메인/telegram-webhook
```

Nginx에서 `/telegram-webhook` 요청이 Bridge로 전달되는지, Telegram Webhook 등록 결과가 정상인지 확인해야 합니다. 단순히 컨테이너가 `running`인 것만으로 외부 Webhook 수신이 검증된 것은 아닙니다.

### 10-4. Reservation Addon

```bash
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204/HackyHappy/reservation-addon-release/reservation-addon" || exit 1
```

상태:

```bash
docker compose \
  --project-directory "$PWD" \
  --project-name hackyhappy-reservation-addon \
  -f compose.yaml \
  ps
```

Health:

```bash
curl -fsS http://127.0.0.1:8002/health
```

로그:

```bash
docker compose \
  --project-directory "$PWD" \
  --project-name hackyhappy-reservation-addon \
  -f compose.yaml \
  logs --tail 100 migrate api notification-worker
```

정상적인 구성에서는 `migrate`가 마이그레이션을 마치고 종료되며, `api`와 `notification-worker`는 실행 상태를 유지합니다.

### 10-5. 전체 컨테이너 확인

```bash
docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
```

컨테이너가 `Restarting`, `Exited`, `unhealthy` 상태라면 로그를 먼저 확인하세요. 원인을 모른 채 전체 Compose를 반복 재시작하거나 볼륨을 삭제하지 마세요.

---

## 11. OpenWebUI에서 Reservation Addon Tool 등록

통합 설치는 Addon API까지 구성하지만, OpenWebUI Tool 등록과 Valve 설정은 마지막에 관리자가 수동으로 마무리해야 합니다.

### 11-1. Tool 소스 파일

다음 파일을 사용합니다.

```text
~/HackyHappy-Labs-Complete-Platform-20261204/HackyHappy/reservation-addon-release/reservation-addon/openwebui-tool/reservation_addon.py
```

파일 존재 여부:

```bash
test -f "$HOME/HackyHappy-Labs-Complete-Platform-20261204/HackyHappy/reservation-addon-release/reservation-addon/openwebui-tool/reservation_addon.py" \
  && echo "Reservation Tool source: OK" \
  || echo "Reservation Tool source: MISSING"
```

### 11-2. OpenWebUI 관리자 화면

1. 브라우저에서 OpenWebUI HTTPS 도메인으로 접속합니다.
2. 관리자 계정으로 로그인합니다.
3. Workspace → Tools 메뉴로 이동합니다.
4. 새 Tool을 추가합니다.
5. 위 `reservation_addon.py` 파일의 전체 Python 코드를 등록합니다.
6. Tool 이름/ID를 확인합니다. 기준 ID는 `hackyhappy_reservation_addon`입니다.
7. 저장한 뒤 Tool의 Valve 설정 화면을 엽니다.

기존에 동일 Tool ID가 이미 등록되어 있다면 새 ID로 중복 생성하지 말고 기존 Tool을 업데이트하는 방식으로 처리하세요.

### 11-3. Valve 설정

다음 값을 입력합니다.

| Valve | 값 |
|---|---|
| `API_BASE_URL` | `http://reservation-addon:8000` |
| `API_TOKEN` | `~/reservation-addon-user-token.txt` 파일의 사용자 토큰 |

주의:
- `API_TOKEN`에는 사용자 토큰을 입력합니다.
- `reservation-addon-admin-token.txt`의 관리자 토큰은 사용하지 않습니다.
- 토큰을 채팅창이나 문서에 붙여 넣지 마세요.
- Tool 쓰기 권한은 신뢰하는 관리자에게만 부여하세요.

### 11-4. OpenWebUI Valve 암호화 주의

Valve의 비밀번호 입력 UI에서 값이 가려진다는 사실만으로 저장 데이터까지 암호화되었다고 판단하면 안 됩니다.

운영 토큰을 저장하기 전에 다음을 확인하세요.

- 사용 중인 OpenWebUI 버전에서 Valve 저장 암호화가 활성화되어 있는지
- `ENABLE_VALVE_ENCRYPTION=true` 적용 여부
- 안정적으로 유지되는 `WEBUI_SECRET_KEY` 설정 여부

`WEBUI_SECRET_KEY`를 임의로 변경하면 기존 암호화 데이터에 접근하지 못할 수 있으므로, 현재 값을 확인하지 않은 채 교체하지 마세요.

### 11-5. OpenWebUI 사용자 ID 매핑

이 패키지의 Addon 초기 구성은 Telegram 관리자 한 명을 `legacy-user` 주체에 연결합니다. OpenWebUI 계정 ID를 추측해 자동 등록하지 않습니다.

따라서 OpenWebUI Tool을 실제 사용자 계정으로 호출하려면 다음 작업이 남아 있습니다.

1. OpenWebUI에서 실제 사용자 ID를 확인합니다.
2. Addon 설정의 `RESERVATION_OPENWEBUI_USER_SUBJECTS`에 실제 OpenWebUI 사용자 ID와 `legacy-user`의 매핑을 추가합니다.
3. 설정을 안전하게 반영하고 Addon API를 재기동합니다.
4. 사용자 인증이 정상인지 읽기 전용 Tool 호출로 확인합니다.

예시 형식(실제 ID로 바꿔야 하며 그대로 복사하지 마세요):

```dotenv
RESERVATION_OPENWEBUI_USER_SUBJECTS={"실제_OPENWEBUI_USER_ID":"legacy-user"}
```

JSON 형식이므로 따옴표와 중괄호를 정확히 유지해야 합니다. `.env` 수정 전 원본 백업을 만들고, 관리자 토큰/사용자 토큰 값이 출력되지 않도록 주의하세요.

---

## 12. Browser Agent OpenWebUI Tool 등록

Browser Agent 서비스가 정상 기동된 다음 Tool 소스를 등록합니다.

소스 파일:

```text
~/HackyHappy-OpenWebUI/browser-agent/openwebui_tool.py
```

관리자 화면에서:

1. Workspace → Tools로 이동합니다.
2. Browser Agent Tool을 추가하거나 기존 항목을 업데이트합니다.
3. `openwebui_tool.py` 전체 코드를 등록합니다.
4. Valve 설정에서 다음 값을 확인합니다.

| Valve | 값 |
|---|---|
| `BROWSER_AGENT_URL` | `http://browser-agent:8001` |
| `BROWSER_AGENT_API_KEY` | 본체 `.env`의 Browser Agent API Key |

API Key를 화면/로그/문서에 노출하지 마세요. Multi-Agent 기능은 LLM 제공자 키가 준비되어 있어야 정상 동작할 수 있습니다.

---

## 13. 설치 후 기능 테스트 순서

실제 외부 작업이 발생하지 않도록 아래 순서대로 점검합니다.

### 1단계: 기본 웹 서비스

- OpenWebUI 로그인 화면 접속
- 관리자 계정 로그인
- 모델 목록/채팅 화면 표시
- 기본 채팅 응답 확인

### 2단계: Browser Agent

- Health endpoint 확인
- OpenWebUI Tool이 등록되어 있는지 확인
- 간단한 공개 웹페이지 읽기 등 저위험 작업으로 테스트
- 파일 삭제, 로그인, 결제, 외부 계정 변경 작업은 테스트하지 않음

### 3단계: Telegram Bridge

- Bot에게 `/start` 전송
- 관리자 인증 흐름 확인
- 일반 AI 채팅 응답 확인
- `/reserve` 진입 흐름 확인
- 예약 취소 명령은 실제 예약 건이 없는 테스트 상태에서 안내/검증
- Webhook 수신과 Bridge 로그 확인

기존 Bot Token을 사용하는 Polling 프로세스가 동시에 실행되지 않는지 확인하세요. Webhook 모드에서는 `getUpdates` Polling이 중복 동작하지 않아야 합니다.

### 4단계: Reservation Addon

- `/health` 응답 확인
- 인증 없는 요청이 보호되는지 확인
- 사용자 토큰으로 읽기 전용 후보 검색
- 관리자 승인 흐름은 테스트 데이터로만 확인
- 사용자 간 데이터 접근이 분리되는지 확인

### 5단계: OpenWebUI Tool

- Tool이 채팅 화면에서 선택 가능한지 확인
- Valve 설정이 저장되는지 확인
- 실제 OpenWebUI 사용자 ID 매핑 확인
- 예약 후보 검색 등 읽기 전용 요청으로 인증/응답 확인

**최초 설치 검증에서 실제 예약 확정, 전화 발신, 결제, KTX/SRT 발권을 테스트하지 마세요.** 이 작업은 설치만으로 자동 실행되지 않으며, 별도 공급자 연동과 명시적 승인 절차가 필요합니다. Twilio 예약 통화는 Addon 기본 설정에서 비활성화/Mock 상태입니다.

---

## 14. 자주 발생하는 문제와 조치

### A. `--check`에서 필수 파일 누락

원인:
- ZIP이 완전히 풀리지 않음
- 다른 버전의 폴더에서 실행함
- 압축 파일 손상 또는 일부 파일 누락

조치:

```bash
pwd
ls -lah
find . -maxdepth 4 -type f | grep -E 'install.sh|reservation_addon.py|agent_server.py|telegram_bot.py'
```

ZIP 체크섬을 다시 확인하고, 정상 파일을 다시 압축 해제하세요.

### B. `기존 설치 경로가 존재합니다` 메시지

원인:
- 이전 설치 흔적이 있음
- 실제 운영 서비스가 해당 경로를 사용 중임

조치:
- 자동으로 폴더를 삭제하지 마세요.
- 어떤 서비스가 사용하는지 확인하세요.
- 신규 설치라면 별도 새 VPS를 사용하는 것이 안전합니다.

### C. `기존 Docker 컨테이너가 감지되었습니다` 메시지

조치:

```bash
docker ps -a --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
docker volume ls
docker network ls
```

기존 컨테이너/볼륨을 강제로 삭제하지 마세요. 다른 프로젝트 데이터일 수 있습니다.

### D. Browser Agent Health 실패

확인:

```bash
cd "$HOME/HackyHappy-OpenWebUI"
docker compose ps browser-agent
docker compose logs --tail 150 browser-agent
docker compose config -q
```

API Key가 설정되어 있는지 값 자체를 출력하지 않는 방식으로 확인하세요.

### E. Telegram Webhook 등록 실패

확인 항목:
- DNS가 신규 VPS를 가리키는지
- HTTPS 인증서가 정상인지
- Nginx의 `/telegram-webhook` 경로가 Bridge로 전달되는지
- Bot Token이 올바른지
- Telegram 관리자 숫자 ID가 올바른지
- 같은 Bot Token을 사용하는 Polling 프로세스가 없는지

Bot Token을 명령행이나 채팅에 직접 입력하지 마세요. Telegram API URL에 Token을 넣은 명령을 셸 히스토리에 남기지 마세요.

### F. Addon Health 실패

확인:

```bash
cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204/HackyHappy/reservation-addon-release/reservation-addon"
docker compose -p hackyhappy-reservation-addon -f compose.yaml ps
docker compose -p hackyhappy-reservation-addon -f compose.yaml logs --tail 150 migrate api notification-worker
```

마이그레이션 오류인지, 환경변수 오류인지, Docker 빌드 오류인지 로그에서 구분하세요. 데이터 볼륨을 삭제하면 예약 데이터와 증거 파일이 사라질 수 있습니다.

### G. OpenWebUI Tool에서 인증 오류

확인:
- `API_BASE_URL`이 `http://reservation-addon:8000`인지
- `API_TOKEN`에 사용자 토큰을 사용했는지
- Addon API와 OpenWebUI가 공용 Docker 네트워크에 연결되어 있는지
- 실제 OpenWebUI 사용자 ID가 `RESERVATION_OPENWEBUI_USER_SUBJECTS`에 매핑되어 있는지

관리자 토큰을 사용자 Tool에 대신 넣어 우회하지 마세요.

---

## 15. 백업 및 보안 운영 원칙

보존해야 할 항목:

- `~/HackyHappy-OpenWebUI/.env`
- HackyHappy Docker 볼륨
- `~/telegram-openwebui-bridge/.env`
- `~/telegram-openwebui-bridge/data`
- `~/telegram-openwebui-bridge/secrets`
- Reservation Addon `.env`
- Docker 볼륨 `hackyhappy-reservation-addon-data`
- `~/reservation-addon-user-token.txt`
- `~/reservation-addon-admin-token.txt`

백업 파일에는 인증정보와 개인정보가 포함될 수 있으므로 권한을 제한하고 암호화된 별도 저장소에 보관하세요.

운영 중 다음을 하지 마세요.

- `.env` 파일을 GitHub에 업로드
- 토큰/API Key를 채팅 또는 공개 로그에 게시
- Docker 볼륨을 확인 없이 삭제
- `WEBUI_SECRET_KEY`를 임의 교체
- Telegram Bot Token을 새 Bot Token으로 무단 교체
- 동일 Bot Token으로 Webhook과 Polling을 동시에 운영
- 외부 예약/전화/결제/발권을 승인 없이 실행

---

## 16. 설치 완료 판정표

아래 항목을 모두 확인한 뒤 운영 전환하세요.

- [ ] ZIP SHA256 검증 성공
- [ ] `./install.sh --check` 통과
- [ ] `./install.sh --fresh` 모든 단계 종료
- [ ] HackyHappy 본체 컨테이너 정상
- [ ] OpenWebUI Health 및 관리자 로그인 정상
- [ ] Browser Agent 컨테이너 및 Health 정상
- [ ] Telegram Bridge 컨테이너 및 Health 정상
- [ ] HTTPS `/telegram-webhook` 경로 구성 확인
- [ ] Telegram Webhook 등록 및 실제 업데이트 수신 확인
- [ ] Reservation Addon 마이그레이션 성공
- [ ] Reservation Addon API Health 정상
- [ ] 사용자/관리자 토큰 파일 권한 확인
- [ ] OpenWebUI Reservation Tool 등록
- [ ] Reservation Tool Valve 설정 확인
- [ ] OpenWebUI 실제 사용자 ID 매핑 완료
- [ ] Browser Agent Tool 등록 및 Valve 설정 확인
- [ ] 읽기 전용 테스트 성공
- [ ] 백업 및 복구 절차 준비

---

## 17. 이 패키지의 검증 범위와 한계

패키지의 `FRESH-INSTALL-CHANGELOG-20261204.md`에 기록된 개발 검증 결과는 다음과 같습니다.

- 통합 설치기 `--check` 통과
- 주요 Bash 스크립트 문법 검사 통과
- Reservation Addon 테스트 136개 통과
- Telegram Bridge Queue/Reservation Bridge 테스트 14개 통과
- Python AST 검사 통과
- Addon Compose 및 Bridge Compose YAML 파싱 통과

그러나 다음은 해당 패키지 제작 시점에 실제 VPS에서 검증되지 않았다고 기록되어 있습니다.

- 신규 VPS에서 Docker 이미지 빌드/실행
- 공개 인터넷을 통한 실제 Telegram Webhook 수신
- OpenWebUI Tool 등록/Valve 저장 및 재조회
- OpenWebUI 채팅에서 실제 Tool 호출

따라서 테스트 통과 기록을 운영 서버 설치 완료 증명으로 간주하지 마세요. 실제 VPS에서 이 가이드의 Health, 로그, Webhook, Tool 테스트를 모두 수행해야 합니다.

또한 설치 과정은 실제 예약 확정, 전화 발신, 결제 또는 열차표 발권을 수행하지 않습니다. 해당 기능의 실제 실행은 별도 제공자 연동, 사용자 권한, 관리자 승인 정책을 확인한 뒤 별도로 진행해야 합니다.

---

## 18. 설치 명령 요약

신규 Ubuntu VPS에서 ZIP과 SHA256 파일을 홈 디렉터리에 업로드한 뒤:

```bash
cd "$HOME"

sha256sum -c HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.sha256

unzip -q HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.zip

cd "$HOME/HackyHappy-Labs-Complete-Platform-20261204"

chmod +x install.sh

./install.sh --check

./install.sh --fresh
```

설치 완료 후 OpenWebUI Tool 등록과 Valve 설정을 별도로 마무리하고, 모든 서비스의 Health/로그/Webhook/읽기 전용 테스트를 확인하세요.

**핵심 원칙: 신규 VPS에서만 진행하고, 기존 데이터가 있는 Docker 환경을 강제로 초기화하지 않으며, 설치 성공과 실제 기능 검증을 구분합니다.**
