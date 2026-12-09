> ✅ 이 패키지는 시뮬레이션 검정을 완료한 제품입니다. 실제 설치 검정은 설치자가 직접 수행하세요.

# HackyHappy Labs — 완전 통합 플랫폼

[English](README.md) · **한국어**

Debian/Ubuntu 계열 호스트에서 작동하는 Docker 기반 **자체 호스팅 설치 번들**입니다 — 클라우드 VPS는 물론 **로컬 Ubuntu PC나 Windows WSL2**에서도 돌아갑니다. 오케스트레이터 스크립트 하나(`install.sh --fresh`)로 **HackyHappy 본체**(OpenWebUI + Twilio AI 전화비서 + 캘린더), **Browser Agent**, 기존 단일 봇을 재사용하는 **Telegram Webhook Bridge**, **예약 애드온**을 순서대로 설치합니다.

---

## 목차

- [번들 구성](#번들-구성)
- [기능 요약](#기능-요약)
- [요구 사항](#요구-사항)
- [설치](#설치)
- [설치 중 입력하는 값](#설치-중-입력하는-값)
- [Telegram 단일 봇 / Webhook 모드](#telegram-단일-봇--webhook-모드)
- [예약 애드온과 OpenWebUI Tool 매핑](#예약-애드온과-openwebui-tool-매핑)
- [설치 후 1회 설정](#설치-후-1회-설정)
- [설치 후 점검](#설치-후-점검)
- [선택 API 키와 발급처](#선택-api-키와-발급처)
- [안전 경계](#안전-경계)
- [프로젝트 파일](#프로젝트-파일)
- [라이선스 및 책임 고지](#라이선스-및-책임-고지)

---

## 번들 구성

`install.sh --fresh`는 아래 4단계를 순서대로 진행합니다. 각 구성요소의 API 키·도메인·인증 정보는 보안상 해당 **설치 단계에서 직접 입력**합니다(번들에는 민감 정보가 저장되지 않습니다).

| # | 구성요소 | 설치 위치 | 역할 |
|---|---|---|---|
| 1 | **HackyHappy 본체** | `~/HackyHappy-OpenWebUI` | OpenWebUI, Twilio 전화봇, Qdrant, Redis 및 본체 서비스. |
| 2 | **Browser Agent v1.0** | `~/HackyHappy-OpenWebUI` | AI 브라우저 에이전트(웹 탐색·스크린샷·데이터 추출). |
| 3 | **Telegram Webhook Bridge** | `~/telegram-openwebui-bridge` | **기존 Telegram 봇 1개**를 Webhook 모드로 재사용하고 Nginx `/telegram-webhook` 경로를 추가. |
| 4 | **예약 애드온** | 별도 Compose 프로젝트 `hackyhappy-reservation-addon` | 공통 예약 워크플로(호텔/식당/병원/KTX/SRT), Bridge 사설 네트워크 연결. |

OpenWebUI Tool 등록·Valve 설정·사용자 매핑은 설치 중 **자동으로 시도**됩니다. 완료되지 않아도(예: OpenWebUI 계정이 여러 개) 설치는 유지되고 로그에 수동 안내가 출력됩니다.

## 기능 요약

HackyHappy 본체가 제공하는 기능입니다. 세부 튜닝과 기능별 사용법은 저장소 내 가이드에 있으며, 이 README는 설치에 집중합니다.

| 기능 | 요약 |
|---|---|
| 📞 AI 전화비서 | Twilio 발신·수신 통화, 음성 대화, SMS 발송. |
| 🎙️ 진짜 실시간 통화 | Twilio Media Streams로 말하는 도중 끼어들기(Deepgram STT + ElevenLabs TTS). 선택. |
| 🤫 실시간 귓속말 | 통화 중 관리자가 Telegram/채팅으로 AI에게 할 말을 지시. |
| 🧠 Memory Anchor / VoiceMem | 전화번호별로 통화를 임베딩 저장하고 다음 통화에서 회상. 선택적 proactive 안부 전화. |
| 📍 위치 조회 | 안부 통화 중 동의를 받아 구두 위치를 좌표로 변환(NAVER + Kakao)하고 지도(Google 위성)를 Telegram으로 전송. |
| 🛰️ GPS 위치 공유 | SMS 링크를 받은 사람이 **허용**을 누르면 실시간 GPS를 1회 공유. 동의 기반(고령자 안전). |
| 📹 1:1 영상통화 | 자체 호스팅 WebRTC + Coturn TURN, 외부 미팅 SDK 없음. |
| 🛡️ AI 보안 모니터링 | Docker/SSH/Nginx/CrowdSec 관찰, 이벤트 저장, Telegram 경보. |
| 📅 캘린더 | 일정 조회·생성·수정·삭제, 전화·SMS 리마인더 자동 재조정. |
| 📇 스마트 연락처 | 이름으로 전화·문자. |
| 🤖 브라우저 에이전트 · 📚 RAG · 💬 Telegram 봇 | 웹 자동화, 문서 Q&A, Telegram 채팅. |
| 🧾 예약 애드온 | 사용자 확인·관리자 승인이 포함된 통합 예약 요청 워크플로. |
| 🔒 보안 하드닝 | 컨테이너 하드닝, Docker Secrets, CVE 패치, 전화번호 기반 통화 인증 + PIN. |
| 🌐 모드·언어 | Personal / Customer 운영 모드, 한국어·영어·일본어·중국어. |

## 요구 사항

- **OS:** Debian/Ubuntu 계열(Ubuntu 22.04+), Docker 및 Docker Compose — 클라우드 VPS, 로컬 Ubuntu PC, Windows **WSL2** 모두 가능. 맨 Windows/macOS는 불가(WSL2 또는 리눅스 VM 사용).
- **WSL2에서는 systemd 활성화 필요** — 설치기가 nginx/CrowdSec를 `systemctl`로 다룹니다. 일부 보안 모니터링 기능은 환경에 따라 다르게 동작할 수 있습니다.
- **Docker 초기화 상태** — 기존 컨테이너가 감지되면 설치가 중단됩니다.
- **root가 아닌 sudo 권한 일반 사용자** (root로 실행 금지).
- 전화 기능용 **Twilio 계정**(전화번호, Account SID, Auth Token).
- 외부 연동 기능용 **공개 HTTPS 도메인** — Twilio 전화, 진짜 실시간 통화(`wss`), Telegram Webhook Bridge, 1:1 영상통화(WebRTC/TURN). `localhost`에서는 폴백되거나 거부됩니다. 로컬 PC에서도 **Cloudflare Tunnel**로 포트 개방 없이 만들 수 있습니다. 외부 수신이 필요 없는 기능(OpenWebUI 채팅·RAG·브라우저 에이전트)은 도메인 없이 됩니다.
- **기존 Telegram 봇 토큰**(Bridge가 단일 봇 재사용)과 숫자형 Telegram 관리자 ID.
- (선택) AI 모델용 Groq / OpenAI / Claude / Gemini API 키.
- (선택) VoiceMem은 실제 OpenAI 키(`sk-...`, **Groq 키 불가**) 필요. 활성화 시 `twilio-bot` 메모리 한도가 8 GB로 상향됩니다.

## 설치

번들을 VPS에 올리고 압축을 푼 뒤, 사전 검사 → 통합 설치 순서로 실행합니다.

```bash
cd "$HOME"
unzip -q HackyHappy-Labs-Complete-Platform-*.zip
cd HackyHappy-Labs-Complete-Platform-*/
chmod +x install.sh

./install.sh --check    # 패키지/문법 정적 사전 검사 (Docker 기동은 검증하지 않음)
./install.sh --fresh    # 순차 통합 설치
```

기타 모드:

```bash
./install.sh --guide    # 한국어 설치 가이드 출력(INSTALL-KO.md)
./install.sh            # 사용법 도움말
```

`--fresh`는 새 서버 확인(`YES` 입력) 후 4개 구성요소를 순서대로 설치하며, 각 단계에서 질문에 값을 입력합니다.

### 수동 설치 — 단계별로 직접 (선택)

아래 **1 → 2 → 3 → 4** 스크립트는 **`HackyHappy-Labs-Complete-Platform-20261208-FINAL-v15`** 패키지에서 꺼낸 각 단계의 설치 진입점입니다. `install.sh --fresh`로 한 번에 설치하는 대신 **직접 순서대로 설치**하려면, 아래 파일을 **순서대로 내려받아** 차례대로 실행하세요.

| 순서 | 내려받는 파일 | 역할 | 패키지 내 실제 경로 |
|---|---|---|---|
| 1 | `1_core-install.sh` | HackyHappy 본체(OpenWebUI·전화봇·캘린더) | `HackyHappy/HackyHappy-FULL-INSTALL-...-FIX.sh` |
| 2 | `2_browser-agent-install.sh` | Browser Agent | `components/HackyHappy-Browser-Agent-v1.0/install-browser-agent-v1.0.sh` |
| 3 | `3_telegram-bridge-install.sh` | Telegram Webhook Bridge | `HackyHappy/setup-telegram-bridge-calendar-hackyhappy-paths.sh` |
| 4 | `4_reservation-addon-configure.sh` | 예약 애드온 연동 | `HackyHappy/reservation-addon-release/configure-integrated-addon.sh` |

```bash
# v15 압축을 푼 폴더 안에서 순서대로 실행 (일반 사용자, root 아님)
cd "$HOME"/HackyHappy-Labs-Complete-Platform-*/

bash HackyHappy/HackyHappy-FULL-INSTALL-*-FIX.sh                                     # 1) 본체
OWUI_DIR="$HOME/HackyHappy-OpenWebUI" \
  bash components/HackyHappy-Browser-Agent-v1.0/install-browser-agent-v1.0.sh    # 2) Browser Agent
bash HackyHappy/setup-telegram-bridge-calendar-hackyhappy-paths.sh                   # 3) Telegram Bridge
bash HackyHappy/reservation-addon-release/configure-integrated-addon.sh              # 4) 예약 애드온
```

> ⚠️ **2 · 3 · 4단계 스크립트는 패키지 안의 다른 파일을 상대경로로 불러옵니다.** 따로 받은 `2_`~`4_` 파일만 떼어내 단독 실행하지 말고, 반드시 **압축을 푼 v15 폴더 안에서** 위 경로로 실행하세요(1단계 본체만 단독 실행 가능). 각 단계 스크립트는 OpenWebUI가 준비될 때까지 스스로 대기하므로, 순서(1 → 2 → 3 → 4)만 지키면 됩니다.

> `--check`는 **정적 검사 전용**입니다. 필수 소스, Webhook 기본값, Bash 문법을 확인할 뿐 실제 Docker 기동, 외부 Telegram Webhook 도달, OpenWebUI Tool 호출을 검증하지 않습니다.

## 설치 중 입력하는 값

**1단계 — 본체.** 본체 설치기가 순서대로 질문합니다: 서비스 모드(1=Customer, 2=Personal), 관리자 전화번호, Twilio SID/Token/번호, 서버 HTTPS 도메인, OpenWebUI 관리자 이메일/비밀번호, AI 모드, 연락처, RAG 검색 모드, 그리고 진짜 실시간 모드(Deepgram/ElevenLabs 키)·Telegram 리포트·NAVER/Kakao/Google 위치 키의 선택 토글. **6자리 관리자 PIN**도 설정합니다(통화 중 민감 명령에만 확인, Enter로 자동 생성 가능).

**2단계 — Browser Agent.** 최초 설치 시 **NAVER Search API** Client ID와 Client Secret을 숨김 입력하고 실제 검색 API 요청으로 검증합니다. 기존 `.env` 값이 있으면 재사용합니다.

**3단계 — Telegram Bridge.** **같은 기존 봇 토큰**, 숫자형 Telegram 관리자 ID, OpenWebUI API 키, 공개 HTTPS 도메인을 입력합니다. Nginx `/telegram-webhook` 경로를 추가하고 Webhook을 등록합니다.

**4단계 — 예약 애드온.** Bridge의 관리자 Telegram ID로 초기 사용자 연결을 만들고, 별도 Compose 프로젝트를 빌드하여 API 서비스만 공통 네트워크에 연결합니다. 애드온 API는 호스트 `127.0.0.1:8002`에도 바인딩됩니다.

> 모든 API 키·토큰·PIN은 비공개로 관리하세요. GitHub·공개 채팅·스크린샷에 올리지 마세요.

## Telegram 단일 봇 / Webhook 모드

번들 안 본체 스크립트 복사본은 `.env`에 `HH_TELEGRAM_WEBHOOK_MODE=true`를 기록하고 Compose에도 기본 true를 전달합니다. Bridge가 **Webhook**으로 수신하므로 본체의 귓속말 `getUpdates` 폴링은 중단되고, 본체의 Telegram `sendMessage`(발신)는 유지됩니다. 정상 HTTPS 도메인과 Nginx 구성이 필요합니다. 자세한 내용: `HackyHappy/TELEGRAM-BRIDGE-WEBHOOK-SAFETY-KO.md`.

## 예약 애드온과 OpenWebUI Tool 매핑

설치기는 Compose의 `open-webui` 서비스 라벨과 공통 Bridge 네트워크로 실제 OpenWebUI 컨테이너를 식별한 뒤(이름이 비슷한 컨테이너는 쓰지 않음), 다음 Tool을 자동 등록하고 Valve를 설정합니다(관리자 API 키 필요, 기존 Valve 값 보존, Tool 삭제 없음).

- `ai_browser_agent` — Valve `BROWSER_AGENT_URL=http://browser-agent:8001`, `BROWSER_AGENT_API_KEY`는 Browser Agent `.env` 값.
- `hackyhappy_reservation_addon` — Valve `API_BASE_URL=http://reservation-addon:8000`, `API_TOKEN`은 `~/reservation-addon-user-token.txt` 값(파일 해시가 저장된 `legacy-user` 해시와 일치할 때만).

실제 OpenWebUI 사용자 ID는 관리자 API로 조회해 `RESERVATION_OPENWEBUI_USER_SUBJECTS`의 `legacy-user`에 매핑합니다.

- **관리자 계정이 정확히 1개**면 자동 매핑.
- **계정이 여러 개이거나 조회 불가**면 추측하지 않고 매핑을 건너뛰며(설치 유지) 안내가 출력됩니다. 실제 계정으로 다시 실행하세요:

```bash
bash HackyHappy/reservation-addon-release/configure-integrated-addon.sh --openwebui-user-email you@example.com
# 또는: --openwebui-user-id <ID>
# 또는 ./install.sh --fresh 전에 환경변수 HH_ADDON_OPENWEBUI_USER_EMAIL / HH_ADDON_OPENWEBUI_USER_ID 지정
```

사용자/관리자 토큰은 각각 `~/reservation-addon-user-token.txt`, `~/reservation-addon-admin-token.txt`에 권한 600으로 저장됩니다 — 공개하지 마세요. 자세한 규칙: `HackyHappy/reservation-addon-release/CONFIGURE-INTEGRATED-ADDON-KO.md`.

## 설치 후 1회 설정

일부 기능은 설치 후 수동 1회 설정이 필요합니다(설치 관련 구성만).

- **캘린더 키.** OpenWebUI **Settings → Account → API Keys**에서 키를 만들어 **Workspace → Tools → "Calendar" → ⚙️ Valves → `OPENWEBUI_API_KEY`**에 붙여넣고, 채팅에서 "오늘 일정 알려줘"를 1회 실행해 전화봇과 키를 공유합니다. 전화·SMS 리마인더용으로는 `.env`의 `API_SECRET` 값을 Calendar valve의 `TWILIO_BOT_SECRET`에 입력합니다. JWT(`eyJ...`) 키는 만료되므로 `sk-...` 키를 권장합니다.
- **음성 엔진(진짜 실시간 모드 사용 시).** **Workspace → Tools → "Voice Engine Settings" → ⚙️ Valves**에서 STT/TTS 제공자·키·보이스를 설정하면 저장 즉시 적용됩니다.

## 설치 후 점검

```bash
cd "$HOME/HackyHappy-OpenWebUI" && docker compose ps
cd "$HOME/telegram-openwebui-bridge" && docker compose ps
curl -fsS http://127.0.0.1:3000/health   # OpenWebUI
curl -fsS http://127.0.0.1:8002/health   # 예약 애드온 API
```

예약 애드온 Compose 상태(번들 안 애드온 디렉터리에서 실행):

```bash
cd "$HOME"/HackyHappy-Labs-Complete-Platform-*/HackyHappy/reservation-addon-release/reservation-addon
docker compose --project-directory . --project-name hackyhappy-reservation-addon \
  --env-file .bridge-network.env -f compose.yaml -f compose.bridge-network.override.yaml ps
```

오류 시 각 프로젝트의 `docker compose logs --tail 100`을 확인하세요.

## 선택 API 키와 발급처

해당 설치 단계에서 입력하거나 나중에 추가합니다. 해당 기능을 쓰지 않으면 모두 선택 사항입니다.

- **Twilio**(전화/SMS, 전화 기능에 **필수**) — [Twilio Console](https://console.twilio.com) → 대시보드의 Account SID와 Auth Token; **Phone Numbers**에서 번호 구매. 코어 설치 중 SID / Token / 번호로 입력.
- **Groq** — [GroqCloud Console → API Keys](https://console.groq.com/keys) (키는 `gsk_`로 시작). Docker Secret `secrets/groq_api_key`로 저장.
- **OpenAI(VoiceMem)** — 실제 `sk-...` 키. Groq 키는 VoiceMem에 사용 불가.
- **NAVER Maps**(위치 조회) — [NAVER Cloud Platform](https://console.ncloud.com) → Maps → Geocoding·Static Map 신청(API 호스트 `maps.apigw.ntruss.com`).
- **NAVER Search API**(Browser Agent, 검색 경로에 **필수**) — NAVER Cloud Platform **API Hub** → Search에서 발급한 Client ID/Secret을 `NAVER_CLIENT_ID` / `NAVER_CLIENT_SECRET`로 사용. Browser Agent 설치 중 실제 검색 API 요청으로 검증됩니다(호스트 `naverapihub.apigw.ntruss.com`). 위 NAVER Maps 키와는 별개입니다.
- **Kakao REST**(역/업체명 검색) — [Kakao Developers](https://developers.kakao.com) → 앱 → REST API 키 → Kakao Map 활성화.
- **Google Maps Static**(위성 지도 이미지) — [Google Cloud Console](https://console.cloud.google.com) → **Maps Static API** 활성화.
- **Cloudflare Tunnel 토큰**(포트 개방 없이 공개 HTTPS) — API 키가 아니라 터널 토큰입니다. [Cloudflare 대시보드](https://one.dash.cloudflare.com) → **Zero Trust → Networks → Tunnels → Create a tunnel**에서 로컬 서비스(예: `http://localhost:3000`)를 가리키는 공개 호스트명을 추가하고 발급된 토큰을 복사합니다. 자체 공개 도메인이 없을 때 외부 연동 기능(전화·실시간·Telegram Bridge·영상)에 필요하며, 로컬 PC/WSL2에서 특히 유용합니다.

> 모든 키와 터널 토큰은 비밀번호처럼 다루고, 노출되면 즉시 폐기·교체하세요. Google 키는 결제와 연결되므로 제한과 예산 알림을 설정하세요.

## 안전 경계

- 설치기는 Docker 전체 초기화나 컨테이너/볼륨 삭제를 **하지 않으며**, 기존 설치 경로·실행 중 컨테이너가 감지되면 **중단**합니다.
- 설치는 실제 예약 확정·전화·결제·발권을 유발하지 않습니다. 실제 예약은 각 제공업체 어댑터와 별도 승인 정책을 따릅니다. Twilio 예약 통화는 기본 비활성화/Mock입니다.
- OpenWebUI Tool 등록·사용자 매핑은 실제 API 조회 결과만 사용하며, 모호하거나 실패하면 변경 없이 수동 안내만 출력합니다(기존 Valve·매핑 보존).
- Telegram Webhook은 새 코드가 설정·삭제하지 않습니다. Bridge 컨테이너가 재생성되면 PTB가 `.env` 값으로 기존 방식대로 재등록합니다.

## 프로젝트 파일

```
HackyHappy-Labs-Complete-Platform-*/
├── install.sh                               # 오케스트레이터: --check / --fresh / --guide
├── INSTALL-EN.md · INSTALL-KO.md            # 설치 가이드
├── HackyHappy/
│   ├── HackyHappy-FULL-INSTALL-...-FIX.sh    # 본체 설치기(OpenWebUI + 전화봇 + 캘린더)
│   ├── setup-telegram-bridge-...sh           # Telegram Webhook Bridge 설정
│   ├── keepalive/                            # 부록: Twilio 번호 keep-alive (선택)
│   ├── telegram-bridge-source/               # Bridge 봇 소스
│   └── reservation-addon-release/            # 예약 애드온(Compose 프로젝트, Tool, lib)
│       └── configure-integrated-addon.sh     # OpenWebUI Tool 매핑 / 재실행 진입점
└── components/
    ├── HackyHappy-Browser-Agent-v1.0/      # Browser Agent 설치 + 소스
    └── HackyHappy-Telegram-Bridge-v1.0.0/    # 독립형 Telegram Bridge 구성요소
```

본체 설치 산출물(`~/HackyHappy-OpenWebUI/`)에는 `docker-compose.yml`, `.env`, `twilio-bot/`(`ai_config.py`), `tools-api/`, `security-monitor/`, `coturn/`, `realtime-voice/`, `secrets/`가 포함됩니다.

## 부록 — Twilio 번호 keep-alive (선택)

`HackyHappy/keepalive/` 폴더는 메인 설치에 포함되지 않는 **부록**입니다. Twilio는 한 달간 사용되지 않은 번호를 회수할 수 있는데, 이 유틸리티는 매월 짧은 통화 몇 건을 걸어 번호를 "사용 중" 상태로 유지합니다. **필요한 사람만** 설치하세요 — 먼저 [`HackyHappy/keepalive/KEEPALIVE_ko.md`](https://github.com/hackyhappy-labs/HackyHappy/blob/main/keepalive/KEEPALIVE_ko.md)를 읽어본 뒤 설치합니다:

```bash
cd HackyHappy/keepalive
chmod +x setup_keepalive.sh
./setup_keepalive.sh    # 유지할 Twilio 번호, 본인 휴대폰, SID/Token 등을 입력
```

## 라이선스 및 책임 고지

실행 전 모든 스크립트를 검토하고(`./install.sh --check` 활용), 외부 서비스(Twilio, Telegram, AI 제공자)의 약관과 요금을 확인하세요. `HackyHappy/LICENSE` 참고.

> ⚠️ 이 패키지는 **과금되는 외부 서비스**(전화, SMS, AI API)를 사용합니다. 과도한 통화는 예상치 못한 높은 요금으로 이어질 수 있으니 사용량과 비용을 정기적으로 점검하세요.

> 🔒 설치·운영 중 보안(방화벽, 접근 권한, 비밀키 관리, 서버 보안)과 통화 녹음·기록의 동의/법규 준수에 대한 **모든 책임은 설치자/운영자에게 있으며, 개발자는 이에 대해 책임지지 않습니다.**

---

## 키·시크릿 어디서 찾나

설치 후 각종 키·토큰 위치입니다. 폴더는 모두 **`HackyHappy-` 접두어**이므로 `~/OpenWebUI`가 아니라 `~/HackyHappy-OpenWebUI`입니다.

```bash
# 1) OpenWebUI 코어 — API Key / 시크릿 키
grep -E 'OPENWEBUI_API_KEY|WEBUI_SECRET_KEY' ~/HackyHappy-OpenWebUI/.env

# 2) Telegram Bridge — 대시보드 토큰(INTERNAL_API_SECRET) / Bot Token / Webhook Secret
grep -E 'INTERNAL_API_SECRET|TELEGRAM_BOT_TOKEN|WEBHOOK_SECRET' ~/HackyHappy-telegram-openwebui-bridge/.env

# 3) 예약 애드온 — 사용자/관리자 API 토큰(파일로 보관)
ls -1 ~/HackyHappy-reservation-addon-*-token.txt
cat ~/HackyHappy-reservation-addon-user-token.txt
```

| 키 | 위치 |
|---|---|
| OpenWebUI API Key | `~/HackyHappy-OpenWebUI/.env` → `OPENWEBUI_API_KEY` |
| 대시보드 접속 토큰 | `~/HackyHappy-telegram-openwebui-bridge/.env` → `INTERNAL_API_SECRET` |
| 예약 애드온 토큰 | `~/HackyHappy-reservation-addon-user-token.txt` / `-admin-token.txt` |

> 어떤 키인지 모를 땐 세 곳을 한 번에: `grep -rniE 'SECRET|API_KEY|TOKEN' ~/HackyHappy-OpenWebUI/.env ~/HackyHappy-telegram-openwebui-bridge/.env`. 키·토큰은 외부에 공개하지 마세요.

---

## v15 변경 이력 / 자동 해결되는 이슈

### 모델 업데이트 (v14 → v15)

Groq가 2026-08-16 무료·개발자 등급에서 `llama-3.1-8b-instant`·`llama-3.3-70b-versatile`를 종료했고, 기존 기본 채팅 모델 `openai/gpt-oss-120b`가 무료 등급 TPM(분당 토큰) 한도(8,000)에 쉽게 걸려 `429 rate limit` 오류가 발생했습니다. v15는 관련 모델 ID를 모두 현재 프로덕션 모델 `openai/gpt-oss-20b`로 정리했습니다.

| 버전 | 대상 | 변경 |
|---|---|---|
| v14 | OpenWebUI 채팅 | `DEFAULT_MODELS` → `openai/gpt-oss-20b` (Groq 무료 TPM 429 해소) |
| v15 | 음성봇·전화 | `twilio-bot`·`realtime-voice`의 `MODEL`, 전화 밸브 `MODEL_NAME`, OpenWebUI 커스텀 채팅 base → `openai/gpt-oss-20b` |
| v15 | 브라우저 에이전트·멀티에이전트 | 종료된 `llama-3.3-70b-versatile`·`llama-3.1-8b-instant` → `openai/gpt-oss-20b` |

> ⚠️ OpenWebUI 기본 모델·Tool 밸브는 `open-webui-data` 볼륨(DB)에 저장됩니다. 따라서 **완전히 새 설치(새 서버 또는 볼륨 초기화)** 에서만 위 OpenWebUI 변경이 자동 적용됩니다. 기존 볼륨을 재사용하면 OpenWebUI 기본 모델은 **Admin → Settings → Models → Default Models**에서 직접 바꾸세요. 음성봇·브라우저 에이전트 등 나머지는 컨테이너 재생성만으로 적용됩니다.

> 참고: 텔레그램 브리지·브라우저 에이전트 기본값 등 일부에는 `qwen/qwen3.8-27b`(프리뷰)가 남아 있습니다. 동작하지만 프리뷰 모델은 예고 없이 중단될 수 있으니 필요 시 `openai/gpt-oss-20b`로 교체하세요.

### 설치 안정화 (신규 설치 중 발견된 6건)


v15는 실제 Ubuntu VPS 신규 설치에서 발견된 **6건**을 소스에 반영했습니다. 아래 증상이 보이면 **구버전(v12 이하)**일 수 있으니 v15로 교체하세요 — v15에서는 모두 자동 처리됩니다.

| # | 단계 | 증상 | 해결 |
|---|---|---|---|
| 1 | 본체 | `[1.5/4]` 무한 대기, `alembic ... overlaps with other requested revisions` | 기동 전 alembic 다중-head 자동 정리(`HH_SKIP_ALEMBIC_PRECHECK=1`로 해제 가능) |
| 2 | Bridge | 유효한 API Key인데 `HTTP 403 (A human session is required)` | 키 검증 엔드포인트를 `/api/models`로 변경 |
| 3 | Bridge | 설치 중 `cd: HackyHappy: No such file or directory` | 설치 경로(`_INSTALLER_DIR`)를 스크립트 맨 위에서 절대경로로 확정 |
| 4 | 예약 애드온 | api 크래시, `127.0.0.1:8002` 연결 거부(pydantic ValidationError) | 관리자 챗 ID를 문자열로 기록(`["..."]`) |
| 5 | 봇 | `getcwd/getpgrp: Operation not permitted`로 재기동 반복 | 커스텀 seccomp 제거 → 도커 기본 seccomp + `no-new-privileges` |
| 6 | 봇 | `ValueError: Command '예약' is not a valid bot command` | 한글 슬래시 명령 제거(ASCII `/reserve`, `/reserve_status`, `/reserve_list`, `/reserve_cancel` 사용) |

> ⚠️ #4·#6 수정은 **엔트리 스크립트가 아니라** 패키지 파일(`lib/configure_addon_env.py`, `telegram-bridge-source/bot/telegram_bot.py`)에 있습니다. 따라서 번호 스크립트(`1_`~`4_`)는 반드시 **v15 패키지 폴더 안에서** 실행해야 6건이 모두 적용됩니다.
