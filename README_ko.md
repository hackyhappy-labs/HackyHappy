> ✅ 실제 Ubuntu VPS에서 4개 구성요소(본체 · Browser Agent · Telegram Bridge · 예약 애드온) 전체 설치·정상 기동까지 확인했습니다. 운영 투입 전 스크립트 검토와 본인 서버·환경에서의 최종 확인은 직접 수행하세요.

> ℹ️ **이 빌드는 Gemini 단일 API입니다 (v24 · 20261214-GEMINI-ONLY-FINAL).** 스택의 모든 AI 호출 — Twilio 전화봇, 진짜 실시간 음성, VoiceMem, Browser Agent — 이 **Google Gemini API 키 하나**로 동작합니다. Groq / OpenAI / Claude 는 실행 코드에서 더 이상 사용하지 않습니다. 또한 Gemini 툴 호출이 되도록 OpenWebUI를 비파괴 방식으로 보정하는 `[1.7/4]` overlay가 포함됩니다.

> 🧅 **보안관제 대시보드 + Tor 어니언(신규).** 보안 이벤트 대시보드(조회·정리·삭제·파일 업로드)를 **로컬**과 **선택적 Tor 어니언(.onion)** 으로 제공합니다. 설치 시 자동 구성되며 어니언 **서빙은 기본 OFF**로, OpenWebUI 도구 밸브에서 켭니다(토큰 필수). 자세히: [보안관제 대시보드와 Tor 어니언 접근](#보안관제-대시보드와-tor-어니언-접근).

# HackyHappy Labs — 완전 통합 플랫폼

[English](README.md) · **한국어**

Debian/Ubuntu 계열 호스트에서 작동하는 Docker 기반 **자체 호스팅 설치 번들**입니다 — 클라우드 VPS는 물론 **로컬 Ubuntu PC나 Windows WSL2**에서도 돌아갑니다. 오케스트레이터 스크립트 하나(`install.sh --fresh`)로 **HackyHappy 본체**(OpenWebUI + Twilio AI 전화비서 + 캘린더), **Browser Agent**, 기존 단일 봇을 재사용하는 **Telegram Webhook Bridge**, **예약 애드온**을 순서대로 설치하며, 본체가 정상 기동된 뒤에는 비파괴 방식의 **OpenWebUI Gemini tool_call index 복구** 패치를 적용한 다음 이어서 진행합니다.

---

## 목차

- [번들 구성](#번들-구성)
- [기능 요약](#기능-요약)
- [요구 사항](#요구-사항)
- [설치](#설치)
- [설치 중 입력하는 값](#설치-중-입력하는-값)
- [Telegram 단일 봇 / Webhook 모드](#telegram-단일-봇--webhook-모드)
- [예약 애드온과 OpenWebUI Tool 매핑](#예약-애드온과-openwebui-tool-매핑)
- [보안관제 대시보드와 Tor 어니언 접근](#보안관제-대시보드와-tor-어니언-접근)
- [설치 후 1회 설정](#설치-후-1회-설정)
- [설치 후 점검](#설치-후-점검)
- [선택 API 키와 발급처](#선택-api-키와-발급처)
- [안전 경계](#안전-경계)
- [프로젝트 파일](#프로젝트-파일)
- [라이선스 및 책임 고지](#라이선스-및-책임-고지)

---

## 번들 구성

`install.sh --fresh`는 아래 4개 구성요소를 순서대로 진행합니다. 각 구성요소의 API 키·도메인·인증 정보는 보안상 해당 **설치 단계에서 직접 입력**합니다(번들에는 민감 정보가 저장되지 않습니다). 본체가 올라온 뒤 오케스트레이터는 OpenWebUI가 정상 응답할 때까지 대기한 다음, 비파괴 방식의 Gemini 툴 호출 overlay를 적용하고 이어서 진행합니다.

| # | 구성요소 | 설치 위치 | 역할 |
|---|---|---|---|
| 1 | **HackyHappy 본체** | `~/HackyHappy-OpenWebUI` | OpenWebUI, Twilio 전화봇, Qdrant, Redis 및 본체 서비스. |
| — | **OpenWebUI Gemini Index Fix** | `~/HackyHappy-OpenWebUI` (overlay만 추가) | OpenWebUI `middleware.py`를 비파괴로 보정하는 overlay(`[1.7/4]`). Gemini 스트리밍 tool_call이 `index`를 생략해도 호출을 수집하도록 합니다. 본체 정상 기동 후 자동 적용되며, 어느 단계든 실패하면 **아무것도 마운트하지 않고 본체를 그대로** 둡니다. |
| 2 | **Browser Agent v1.0** | `~/HackyHappy-OpenWebUI` | AI 브라우저 에이전트(웹 탐색·스크린샷·데이터 추출). `browser-use` 네이티브 Gemini(`ChatGoogle`)로 동작. |
| 3 | **Telegram Webhook Bridge** | `~/HackyHappy-telegram-openwebui-bridge` | **기존 Telegram 봇 1개**를 Webhook 모드로 재사용하고 Nginx `/telegram-webhook` 경로를 추가. |
| 4 | **예약 애드온** | 별도 Compose 프로젝트 `hackyhappy-reservation-addon` | 공통 예약 워크플로(호텔/식당/병원/KTX/SRT), Bridge 사설 네트워크 연결. |
| — | **보안관제 대시보드 · Tor 어니언** | `~/HackyHappy-OpenWebUI` (`security-dashboard` · `tor-dashboard` 컨테이너) | 보안 이벤트 대시보드(조회·정리·삭제·파일 업로드)를 로컬(`127.0.0.1:8000/security/dashboard`)과 **선택적 Tor 어니언(.onion)** 으로 제공. 설치 끝에 컨테이너·어니언 주소가 자동 생성되며 **서빙은 기본 OFF**(OpenWebUI 도구 밸브로 ON). 토큰 필수. |

본체와 Browser Agent 사이에서 `install.sh`는 **헬스 게이트**를 실행해 OpenWebUI `/health`가 200을 반환할 때까지 기다립니다. 본체가 느리면 `open-webui`만 1회 재기동(`--no-deps`, DB 변경 아님)하고 **읽기 전용** alembic 진단을 수행합니다 — DB를 중지하거나 리비전을 자동 삭제하지 않으며, 다중-head인 경우 수동 복구 안내만 출력합니다.

OpenWebUI Tool 등록·Valve 설정·사용자 매핑은 설치 중 **자동으로 시도**됩니다. 완료되지 않아도(예: OpenWebUI 계정이 여러 개) 설치는 유지되고 로그에 수동 안내가 출력됩니다.

## 기능 요약

HackyHappy 본체가 제공하는 기능입니다. 세부 튜닝과 기능별 사용법은 저장소 내 가이드에 있으며, 이 README는 설치에 집중합니다.

| 기능 | 요약 |
|---|---|
| 📞 AI 전화비서 | Twilio 발신·수신 통화, 음성 대화, SMS 발송(Gemini 기반). |
| 🎙️ 진짜 실시간 통화 | Twilio Media Streams로 말하는 도중 끼어들기(Deepgram STT + ElevenLabs TTS). 선택. |
| 🤫 실시간 귓속말 | 통화 중 관리자가 Telegram/채팅으로 AI에게 할 말을 지시. |
| 🧠 Memory Anchor / VoiceMem | 전화번호별로 통화를 임베딩 저장하고 다음 통화에서 회상. 공통 Gemini 키 사용, 선택적 proactive 안부 전화. |
| 📍 위치 조회 | 안부 통화 중 동의를 받아 구두 위치를 좌표로 변환(NAVER + Kakao)하고 지도(Google 위성)를 Telegram으로 전송. |
| 🛰️ GPS 위치 공유 | SMS 링크를 받은 사람이 **허용**을 누르면 실시간 GPS를 1회 공유. 동의 기반(고령자 안전). |
| 📹 1:1 영상통화 | 자체 호스팅 WebRTC + Coturn TURN, 외부 미팅 SDK 없음. |
| 🛡️ AI 보안 모니터링 | Docker/SSH/Nginx/CrowdSec 관찰, 이벤트 저장, Telegram 경보. |
| 🖥️ 보안관제 대시보드 | 보안 이벤트 조회·정리·삭제와 파일 업로드(미디어 관리)를 제공하는 **로컬 전용** 웹 대시보드. 선택적으로 **Tor 어니언(.onion)** 주소로 접근(토큰 필수), OpenWebUI 도구 밸브로 ON/OFF. |
| 🧅 Tor 어니언(.onion) 접근 | 보안관제 대시보드를 **다크웹 Tor 어니언 주소**로 접근(선택, 기본 OFF). OpenWebUI 밸브로 ON/OFF, 토큰 필수, **Tor 브라우저**로 접속. 노출 표면은 토큰으로 잠긴 대시보드 하나뿐(`openapi-tools` 전체는 비노출). 사용법은 아래 [보안관제 대시보드와 Tor 어니언 접근](#보안관제-대시보드와-tor-어니언-접근) 참고. |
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
- 외부 연동 기능용 **공개 HTTPS 도메인** — Twilio 전화, 진짜 실시간 통화(`wss`), Telegram Webhook Bridge, 1:1 영상통화(WebRTC/TURN). `localhost`에서는 폴백되거나 거부됩니다. 로컬 PC에서도 **Cloudflare Tunnel**로 포트 개방 없이 만들 수 있습니다(본체 설치 중 설정 가능). 외부 수신이 필요 없는 기능(OpenWebUI 채팅·RAG·브라우저 에이전트)은 도메인 없이 됩니다.
- **기존 Telegram 봇 토큰**(Bridge가 단일 봇 재사용)과 숫자형 Telegram 관리자 ID.
- **Google Gemini API 키**(필수) — 스택의 모든 AI 호출을 담당하는 단일 공통 자격증명입니다. 본체 설치기가 한 번 입력받아 `GEMINI_API_KEY`와 Docker Secret `secrets/gemini_api_key`로 저장하고, OpenWebUI·전화봇·실시간 음성·VoiceMem·Browser Agent에 연결합니다. 기본 모델: `gemini-3.1-flash-lite`.
- (선택) **VoiceMem**은 같은 공통 Gemini 키를 사용합니다 — 별도 OpenAI 키가 필요 없습니다. 활성화 시 `twilio-bot` 메모리 한도가 8 GB로 상향됩니다(로컬 E5 임베딩 모델 로딩용).

## 설치

**전제:** Ubuntu 22.04+(Debian/Ubuntu 계열), **sudo 권한이 있는 일반 사용자**(root로 실행 금지). Docker가 없으면 설치기가 자동으로 설치합니다.

번들을 서버에 올리고 압축을 푼 뒤, 사전 검사 → 통합 설치 순서로 실행합니다.

```bash
cd "$HOME"
unzip -q HackyHappy-Labs-Complete-Platform-*.zip
cd HackyHappy-Labs-Complete-Platform-*/
chmod +x install.sh

./install.sh --check    # 패키지/문법 정적 사전 검사 (Docker 기동은 검증하지 않음)
./install.sh --fresh    # 순차 통합 설치 (대화형: 키·도메인 등 입력)
```

> ⚠️ **빈 서버(Docker 미설치)에서는 `--fresh`를 두 번 실행합니다.**
> 첫 실행에서 Docker가 없으면 설치기가 Docker를 자동 설치한 뒤, 도커 그룹 권한 적용을 위해 **"재로그인 후 다시 실행하라"며 종료**합니다. 로그아웃/로그인(또는 SSH 재접속) 후 `./install.sh --fresh`를 **한 번 더** 실행하면 전체 설치가 진행됩니다. (Docker가 이미 있으면 한 번에 진행됩니다.)
>
> 설치는 **대화형**이라 진행 중 키·도메인 등을 직접 입력합니다. 미리 준비할 것: **Google Gemini API 키(필수)**, (전화 기능 시) Twilio SID/Token/번호, 기존 Telegram 봇 토큰 + 숫자 관리자 ID, 공개 HTTPS 도메인 또는 Cloudflare 터널 토큰.

기타 모드:

```bash
./install.sh --guide    # 한국어 설치 가이드 출력(INSTALL-KO.md)
./install.sh            # 사용법 도움말
```

`--fresh`는 새 서버 확인(`YES` 입력) 후 구성요소를 순서대로 설치합니다 — 본체 → (헬스 게이트 + Gemini index 복구) → Browser Agent → Telegram Bridge → 예약 애드온. 각 단계에서 질문에 값을 입력합니다.

## 설치 중 입력하는 값

**1단계 — 본체.** 본체 설치기가 순서대로 질문합니다: 서비스 모드(1=Customer[기본], 2=Personal), 성능 프로파일, Ollama 사용/설치 여부, **Google Gemini API 키**(필수), VoiceMem 토글(같은 Gemini 키 사용), Twilio SID/Token/번호, 나의 실제 전화번호, 서버 HTTPS 도메인, OpenWebUI 관리자 이메일/비밀번호, 앱 이름, 전화봇 AI 모드(1=OpenWebUI 경유/RAG, 2=Gemini 직결[기본], 3=내 번호로 포워딩), 연락처, RAG 검색 모드, 그리고 진짜 실시간 모드(Deepgram/ElevenLabs 키)·Telegram 리포트·NAVER/Kakao/Google 위치 키·SSL 자동설치·CrowdSec 바운서·**Cloudflare Tunnel**의 선택 토글. **6자리 관리자 PIN**도 설정합니다(통화 중 민감 명령에만 확인, Enter로 자동 생성 가능).

**2단계 — Browser Agent.** 본체 `.env`의 Gemini 키를 자동 재사용합니다(`LLM_PROVIDER=google`, 기본 모델 `gemini-3.1-flash-lite`) — 별도 LLM 키를 입력하지 않습니다. **NAVER Search API** Client ID/Secret은 **선택**입니다: 입력하면(숨김 입력, 실제 검색 API 요청으로 검증) NAVER 검색이 켜지고, Enter로 건너뛰면(나중에 `.env`의 `NAVER_CLIENT_ID`/`NAVER_CLIENT_SECRET`에 추가하거나 `HH_SKIP_NAVER=1`로 프롬프트 생략) Browser Agent는 그대로 설치됩니다. 기존 `.env` 값이 있으면 재사용합니다.

**3단계 — Telegram Bridge.** **같은 기존 봇 토큰**, 숫자형 Telegram 관리자 ID, OpenWebUI API 키, 공개 HTTPS 도메인을 입력합니다. Nginx `/telegram-webhook` 경로를 추가하고 Webhook을 등록합니다.

**4단계 — 예약 애드온.** Bridge의 관리자 Telegram ID로 초기 사용자 연결을 만들고, 별도 Compose 프로젝트를 빌드하여 API 서비스만 공통 네트워크에 연결합니다. 애드온 API는 호스트 `127.0.0.1:8002`에도 바인딩됩니다.

> 모든 API 키·토큰·PIN은 비공개로 관리하세요. GitHub·공개 채팅·스크린샷에 올리지 마세요.

## Telegram 단일 봇 / Webhook 모드

번들 안 본체 스크립트 복사본은 `.env`에 `HH_TELEGRAM_WEBHOOK_MODE=true`를 기록하고 Compose에도 기본 true를 전달합니다. Bridge가 **Webhook**으로 수신하므로 본체의 귓속말 `getUpdates` 폴링은 중단되고, 본체의 Telegram `sendMessage`(발신)는 유지됩니다. 정상 HTTPS 도메인과 Nginx 구성이 필요합니다. 자세한 내용: `HackyHappy/TELEGRAM-BRIDGE-WEBHOOK-SAFETY-KO.md`.

## 예약 애드온과 OpenWebUI Tool 매핑

설치기는 Compose의 `open-webui` 서비스 라벨과 공통 Bridge 네트워크로 실제 OpenWebUI 컨테이너를 식별한 뒤(이름이 비슷한 컨테이너는 쓰지 않음), 다음 Tool을 자동 등록하고 Valve를 설정합니다(관리자 API 키 필요, 기존 Valve 값 보존, Tool 삭제 없음).

- `ai_browser_agent` — Valve `BROWSER_AGENT_URL=http://browser-agent:8001`, `BROWSER_AGENT_API_KEY`는 Browser Agent `.env` 값.
- `hackyhappy_reservation_addon` — Valve `API_BASE_URL=http://reservation-addon:8000`, `API_TOKEN`은 `~/HackyHappy-reservation-addon-user-token.txt` 값(파일 해시가 저장된 `legacy-user` 해시와 일치할 때만).

실제 OpenWebUI 사용자 ID는 관리자 API로 조회해 `RESERVATION_OPENWEBUI_USER_SUBJECTS`의 `legacy-user`에 매핑합니다.

- **관리자 계정이 정확히 1개**면 자동 매핑.
- **계정이 여러 개이거나 조회 불가**면 추측하지 않고 매핑을 건너뛰며(설치 유지) 안내가 출력됩니다. 실제 계정으로 다시 실행하세요:

```bash
bash HackyHappy/reservation-addon-release/configure-integrated-addon.sh --openwebui-user-email you@example.com
# 또는: --openwebui-user-id <ID>
# 또는 ./install.sh --fresh 전에 환경변수 HH_ADDON_OPENWEBUI_USER_EMAIL / HH_ADDON_OPENWEBUI_USER_ID 지정
```

사용자/관리자 토큰은 각각 `~/HackyHappy-reservation-addon-user-token.txt`, `~/HackyHappy-reservation-addon-admin-token.txt`에 권한 600으로 저장됩니다 — 공개하지 마세요. 자세한 규칙: `HackyHappy/reservation-addon-release/CONFIGURE-INTEGRATED-ADDON-KO.md`.

## 보안관제 대시보드와 Tor 어니언 접근

보안 이벤트(Docker/SSH/Nginx/CrowdSec 탐지)를 사람이 보는 **웹 대시보드**가 포함됩니다 — 이벤트 조회·등급별 집계·검색, 기록 **정리/삭제**, 그리고 **파일 업로드(미디어 관리)** 까지 제공합니다. OpenWebUI 도구가 아니라 웹페이지이므로 브라우저 주소로 엽니다.

- **로컬 접근(기본):** `http://127.0.0.1:8000/security/dashboard?token=<토큰>` — `openapi-tools`가 `127.0.0.1`에만 바인딩되어 외부 인터넷에서는 도달할 수 없습니다. 토큰은 `.env`의 `SECURITY_DASHBOARD_TOKEN`이며, 원격에서는 SSH 터널(`ssh -L 8000:127.0.0.1:8000 <서버>`)을 권장합니다.
- **Tor 어니언 접근(선택):** 설치 마지막에 전용 `security-dashboard`·`tor-dashboard` 컨테이너가 자동 기동되어 **.onion 주소가 생성**됩니다. 단 **서빙은 기본 OFF**(온라인 즉시 노출 방지). 어니언으로 열리는 표면은 **토큰으로 잠긴 대시보드 하나뿐**이며, `openapi-tools`(8000) 전체는 노출되지 않습니다. 생성된 주소는 `cat ~/HackyHappy-OpenWebUI/onion-share/hostname`.
- **켜기/끄기:** OpenWebUI 도구 **`보안관제 어니언 대시보드`** 밸브(⚙️)의 `onion_enabled`로 토글합니다(채팅에서 "어니언 상태" 또는 "어니언 켜줘/꺼줘"). 이 도구는 현재 어니언 접속 주소도 반환합니다. 접속에는 **Tor 브라우저 + 대시보드 토큰**이 필요합니다. 참고로 OpenWebUI 도구는 Docker 소켓이 없는 컨테이너에서 실행되어 밸브는 "서빙 허용/차단"(soft on/off)만 하며, 컨테이너를 완전히 내리려면 `docker compose stop tor-dashboard security-dashboard`.
- **보안:** 삭제·업로드·어니언 노출은 모두 **토큰 필수(fail-closed)** 입니다. 프록시 경유 외부 요청은 403, 모든 삭제는 감사 이벤트로 기록됩니다. 실제 방화벽 IP 차단 해제는 이 대시보드가 아니라 **CrowdSec**(`cscli decisions delete`) 소관으로 별개입니다.
- **🧅 어니언 공유(읽기전용) 폴더:** 어니언에서는 업로드 UI와 함께 `dashboard-uploads` 목록이 숨겨집니다. 외부(토르)에서 **보여주고 싶은 파일**은 미디어 폴더 아래 **`shared/`**(`~/HackyHappy-ai-share/shared/`)에 두세요 — 대시보드 **"🧅 공유 보기 전용 폴더"** 패널에 항상 표시되며 **조회·다운로드만**(읽기 전용) 됩니다. 파일 추가·삭제는 서버에서 직접(예: `scp <파일> <서버>:~/HackyHappy-ai-share/shared/`). 폴더명은 `.env`의 `SECURITY_DASHBOARD_VIEW_DIR`로 변경 가능.
- **새 랜덤 어니언 주소:** `cd ~/HackyHappy-OpenWebUI && ./rotate-onion.sh`(기존 주소는 더 이상 접속 불가). 자세한 내용: `onion-dashboard/README-ONION-DASHBOARD-KO.md`.

**어니언 주소 접속 순서(.onion 사용법).** 대시보드를 어니언으로 여는 전체 흐름입니다.

1. **켜기** — OpenWebUI 채팅에서 "어니언 켜줘" (또는 **Workspace → Tools → 보안관제 어니언 대시보드 → ⚙️ Valves → `onion_enabled` 체크**). 서빙이 기본 OFF라 이 단계가 필요합니다.
2. **주소 확인** — 채팅에서 "어니언 상태"를 실행해 반환되는 `xxxxx.onion` 주소를 복사하거나, 서버에서 `cat ~/HackyHappy-OpenWebUI/onion-share/hostname`.
3. **토큰 확인** — `grep SECURITY_DASHBOARD_TOKEN ~/HackyHappy-OpenWebUI/.env` 로 대시보드 토큰을 확인합니다.
4. **접속** — **Tor 브라우저**를 열고 주소창에 `http://<주소>.onion/security/dashboard?token=<토큰>` 을 붙여넣습니다(또는 `.onion`만 열고 토큰 입력). 일반 브라우저로는 열리지 않습니다.
5. **끄기/교체** — 사용 후 "어니언 꺼줘"로 서빙을 OFF 하세요(권장). 주소를 새로 바꾸려면 `cd ~/HackyHappy-OpenWebUI && ./rotate-onion.sh`.

**토큰·시크릿 찾기 & 문제 해결.**

- **대시보드 토큰(접속·삭제·업로드):** `grep '^SECURITY_DASHBOARD_TOKEN=' ~/HackyHappy-OpenWebUI/.env`. 설치 시 `openssl rand -hex 24`로 **자동 생성**되어 `.env`에 저장되는 48자리(16진수) 랜덤 값이며 고정입니다. 바꾸려면 `.env`의 값을 교체하고 `docker compose up -d security-dashboard openapi-tools`(기존 토큰이 든 URL은 즉시 무효). 토큰은 접속 URL에 `?token=<값>`으로 붙입니다.
- **"어니언 상태"가 `401 Unauthorized`로 뜰 때:** 도구 밸브의 `security_api_secret` 이 서버 `.env`의 `API_SECRET` 과 달라서입니다. `grep '^API_SECRET=' ~/HackyHappy-OpenWebUI/.env` 값을 **Workspace → Tools → 보안관제 어니언 대시보드 → ⚙️ Valves → `security_api_secret`** 에 붙여넣고 저장하세요(새 설치는 자동 설정, 구버전 업그레이드는 수동). `API_SECRET`과 `SECURITY_DASHBOARD_TOKEN`은 **서로 다른 값**입니다.
- **접속 화면별 증상:** `503`=서빙 OFF("어니언 켜줘"로 켜기), `401/403`=토큰 불일치, 빈 화면/연결 안 됨=Tor 연결 또는 `.onion` 주소 확인.
- ⚠️ 토큰·시크릿 값 자체는 공개 저장소·채팅·스크린샷에 올리지 마세요. README에는 **찾는 명령만** 두고 값은 각자 서버에서 확인합니다.

## 설치 후 1회 설정

일부 기능은 설치 후 수동 1회 설정이 필요합니다(설치 관련 구성만).

- **채팅 모델 선택.** OpenWebUI 채팅 상단 **모델 선택기에서 `models/gemini-3.1-flash-lite` 를 선택**해 사용하세요 — 이 빌드의 기본 권장 채팅 모델입니다. 전화봇·Browser Agent 등 백엔드도 같은 모델을 사용합니다. (선택기에는 연결 접두어가 붙어 `models/gemini-3.1-flash-lite` 로 표시됩니다.)
- **캘린더 키.** OpenWebUI **Settings → Account → API Keys**에서 키를 만들어 **Workspace → Tools → "Calendar" → ⚙️ Valves → `OPENWEBUI_API_KEY`**에 붙여넣고, 채팅에서 "오늘 일정 알려줘"를 1회 실행해 전화봇과 키를 공유합니다. 전화·SMS 리마인더용으로는 `.env`의 `API_SECRET` 값을 Calendar valve의 `TWILIO_BOT_SECRET`에 입력합니다. JWT(`eyJ...`) 키는 만료되므로 `sk-...` 키를 권장합니다.
- **음성 엔진(진짜 실시간 모드 사용 시).** **Workspace → Tools → "Voice Engine Settings" → ⚙️ Valves**에서 STT/TTS 제공자·키·보이스를 설정하면 저장 즉시 적용됩니다.
- **보안관제 어니언 대시보드(선택).** 설치 시 어니언 컨테이너·주소는 생성되지만 서빙은 기본 OFF입니다. **Workspace → Tools → "보안관제 어니언 대시보드" → ⚙️ Valves → `onion_enabled` 체크** 후 채팅에서 "어니언 상태"를 1회 실행하면 어니언 서빙이 켜집니다(Tor 브라우저 + `.env`의 `SECURITY_DASHBOARD_TOKEN` 필요). `security_api_secret` 밸브는 설치 시 자동 설정됩니다.

## 설치 후 점검

```bash
cd "$HOME/HackyHappy-OpenWebUI" && docker compose ps
cd "$HOME/HackyHappy-telegram-openwebui-bridge" && docker compose ps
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

해당 설치 단계에서 입력하거나 나중에 추가합니다. **Gemini** 키는 필수이며, 나머지는 해당 기능을 쓰지 않으면 선택 사항입니다.

- **Google Gemini**(AI, **필수**) — [Google AI Studio](https://aistudio.google.com/apikey) → "API 키 만들기"(키는 보통 `AIza...`로 시작). 본체 설치 중 1회 입력하며, `GEMINI_API_KEY`와 Docker Secret `secrets/gemini_api_key`로 저장되어 OpenWebUI·전화봇·실시간 음성·VoiceMem·Browser Agent에 공통 사용됩니다. 기본 모델 `gemini-3.1-flash-lite`.
- **Twilio**(전화/SMS, 전화 기능에 **필수**) — [Twilio Console](https://console.twilio.com) → 대시보드의 Account SID와 Auth Token; **Phone Numbers**에서 번호 구매. 코어 설치 중 SID / Token / 번호로 입력.
- **NAVER Maps**(위치 조회) — [NAVER Cloud Platform](https://console.ncloud.com) → Maps → Geocoding·Static Map 신청(API 호스트 `maps.apigw.ntruss.com`).
- **NAVER Search API**(Browser Agent 검색 경로, **선택**) — NAVER Cloud Platform **API Hub** → Search에서 발급한 Client ID/Secret을 `NAVER_CLIENT_ID` / `NAVER_CLIENT_SECRET`로 사용. 입력하면 Browser Agent 설치 중 실제 검색 API 요청으로 검증됩니다(호스트 `naverapihub.apigw.ntruss.com`). 건너뛰어도 Browser Agent는 설치되며, 키를 추가하면 NAVER 검색이 활성화됩니다. 위 NAVER Maps 키와는 별개입니다.
- **Kakao REST**(역/업체명 검색) — [Kakao Developers](https://developers.kakao.com) → 앱 → REST API 키 → Kakao Map 활성화.
- **Google Maps Static**(위성 지도 이미지) — [Google Cloud Console](https://console.cloud.google.com) → **Maps Static API** 활성화.
- **Cloudflare Tunnel 토큰**(포트 개방 없이 공개 HTTPS) — API 키가 아니라 터널 토큰입니다. [Cloudflare 대시보드](https://one.dash.cloudflare.com) → **Zero Trust → Networks → Tunnels → Create a tunnel**에서 로컬 서비스 **`http://localhost:80`(nginx)** 를 가리키는 공개 호스트명을 추가하고 발급된 토큰을 복사합니다. **OpenWebUI(`:3000`)로 바로 보내지 마세요** — nginx가 경로별로 분배(`/`→OpenWebUI, `/telegram-webhook`→브리지, `/voice`·`/respond`→Twilio)하므로, `:3000`으로 보내면 Telegram·Twilio webhook이 `405 Method Not Allowed`로 동작하지 않습니다. 본체 설치 중에 설정할 수 있습니다. 자체 공개 도메인이 없을 때 외부 연동 기능(전화·실시간·Telegram Bridge·영상)에 필요하며, 로컬 PC/WSL2에서 특히 유용합니다.

> 모든 키와 터널 토큰은 비밀번호처럼 다루고, 노출되면 즉시 폐기·교체하세요. Google(Gemini / Maps) 키는 결제와 연결되므로 제한과 예산 알림을 설정하세요.

## 안전 경계

- 설치기는 Docker 전체 초기화나 컨테이너/볼륨 삭제를 **하지 않으며**, 기존 설치 경로·실행 중 컨테이너가 감지되면 **중단**합니다.
- 본체와 다음 단계 사이의 OpenWebUI **헬스 게이트**는 읽기 전용입니다. `/health`가 느리면 `open-webui`만 1회 재기동(`--no-deps`, DB 변경 아님)하고 **읽기 전용** alembic 진단을 수행합니다. DB를 중지하거나 `alembic_version` 리비전을 자동 삭제하지 않으며, 다중-head인 경우 관리자용 안전 수동 복구 절차만 출력합니다.
- **Gemini index 복구**는 비파괴 overlay입니다. 운영 이미지의 `middleware.py`를 읽기 전용으로 추출 → 패치·컴파일 검증 → `.env`의 `COMPOSE_FILE` 체인으로 read-only 바인드 마운트 → `open-webui`만 재기동합니다. 어느 단계든 실패하면(앵커 불일치하는 버전 포함) 아무것도 마운트하지 않고 본체를 그대로 두며, 베이스 compose는 편집하지 않습니다.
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
├── components/
│   ├── HackyHappy-Browser-Agent-v1.0/        # Browser Agent 설치 + 소스 (Gemini / browser-use)
│   ├── HackyHappy-Telegram-Bridge-v1.0.0/    # 독립형 Telegram Bridge 구성요소
│   └── OpenWebUI-Gemini-Index-Fix/           # 비파괴 overlay: Gemini tool_call index 복구
└── onion-dashboard/                          # 보안관제 어니언 대시보드 애드온(security-dashboard · tor-dashboard · enable/rotate 스크립트)
```

본체 설치 산출물(`~/HackyHappy-OpenWebUI/`)에는 `docker-compose.yml`, `.env`, `twilio-bot/`(`ai_config.py`), `tools-api/`, `security-monitor/`, `coturn/`, `realtime-voice/`, `security-dashboard/`·`tor-dashboard/`·`onion-share/`(보안관제 어니언 대시보드), `secrets/`(`gemini_api_key` 포함)가 포함됩니다.

## 부록 — Twilio 번호 keep-alive (선택)

`HackyHappy/keepalive/` 폴더는 메인 설치에 포함되지 않는 **부록**입니다. Twilio는 한 달간 사용되지 않은 번호를 회수할 수 있는데, 이 유틸리티는 매월 짧은 통화 몇 건을 걸어 번호를 "사용 중" 상태로 유지합니다. **필요한 사람만** 설치하세요 — 먼저 [`HackyHappy/keepalive/KEEPALIVE_ko.md`](https://github.com/hackyhappy-labs/HackyHappy/blob/main/keepalive/KEEPALIVE_ko.md)를 읽어본 뒤 설치합니다:

```bash
cd HackyHappy/keepalive
chmod +x setup_keepalive.sh
./setup_keepalive.sh    # 유지할 Twilio 번호, 본인 휴대폰, SID/Token 등을 입력
```

## 부록 — Gemini(제미나이) API 키: 연결 방식과 변경 방법

**발급처:** Google AI Studio → <https://aistudio.google.com/apikey> 에서 "API 키 만들기(Get API key)". 키는 보통 `AIza...` 로 시작합니다.

이 빌드는 본체 설치 중 입력한 **단일 키로 Gemini를 자동 연결**하므로, 보통은 어디에도 직접 넣을 필요가 없습니다. 키가 들어가는 두 곳은 서로 별개입니다.

### A) OpenWebUI 채팅 — 자동 구성(OpenAI 호환)

본체 설치기가 `.env`에서 OpenWebUI를 Google OpenAI 호환 엔드포인트로 가리킵니다.

```
OPENAI_API_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
OPENAI_API_KEY=<당신의 Gemini 키>
```

그래서 Gemini 모델이 모델 선택기에 기본으로 나타납니다 — 여기서 `OPENAI_API_KEY`는 OpenWebUI 호환 계층 변수일 뿐 값은 같은 Gemini 키입니다. 연결을 수동으로 추가·조정하려면 관리자 → **Settings → Connections → OpenAI** → ➕ Add Connection 에서 위 URL과 Gemini 키를 사용하세요.

> 💬 **채팅용 모델:** 채팅 상단 모델 선택기에서 **`models/gemini-3.1-flash-lite`** 를 선택해 쓰세요(이 빌드의 기본 권장 채팅 모델).

> ⚠️ Gemini의 OpenAI 호환 스트리밍은 tool_call `index`를 생략하는데, 그러면 OpenWebUI가 tool_call을 수집하지 못합니다. 번들의 **`[1.7/4]` OpenWebUI Gemini Index Fix** overlay가 `middleware.py`를 보정해 이를 처리하므로 Browser Agent 등 툴 호출이 채팅에서 동작합니다. 단독 적용:
> ```
> OWUI_DIR=$HOME/HackyHappy-OpenWebUI bash components/OpenWebUI-Gemini-Index-Fix/install-owui-gemini-index-fix.sh
> ```
> 롤백: `.env`의 `COMPOSE_FILE`에서 `docker-compose.owui-gemini-fix.yml` 항목만 제거 후 `docker compose up -d --no-deps open-webui`.

### B) 브라우저 에이전트 — 본체 `.env`에서 자동 구성

브라우저 에이전트는 본체가 기록한 환경변수에서 같은 Gemini 키를 읽으며 `browser-use` 네이티브 Gemini를 사용합니다.

```
LLM_PROVIDER=google
GEMINI_API_KEY=<당신의 Gemini 키>   # 설치기가 GOOGLE_API_KEY 로도 미러링
GEMINI_MODEL=gemini-3.1-flash-lite  # 다른 Gemini 모델로 바꿔도 됨
```

모델을 바꾸려면 `~/HackyHappy-OpenWebUI/.env`를 편집하고 적용:

```
cd ~/HackyHappy-OpenWebUI && docker compose up -d browser-agent
```

> 브라우저 에이전트는 `browser-use` 네이티브 `ChatGoogle`(텍스트 오케스트레이션은 `langchain-google-genai`)을 사용해 Gemini 3의 tool-call metadata 경로를 보존합니다.

> 🔒 Gemini 키는 비밀번호처럼 다루세요 — GitHub·공개 채팅·스크린샷에 올리지 마세요.

## 라이선스 및 책임 고지

실행 전 모든 스크립트를 검토하고(`./install.sh --check` 활용), 외부 서비스(Twilio, Telegram, Google Gemini)의 약관과 요금을 확인하세요. `HackyHappy/LICENSE` 참고.

> ⚠️ 이 패키지는 **과금되는 외부 서비스**(전화, SMS, AI API)를 사용합니다. 과도한 통화는 예상치 못한 높은 요금으로 이어질 수 있으니 사용량과 비용을 정기적으로 점검하세요.

> 🔒 설치·운영 중 보안(방화벽, 접근 권한, 비밀키 관리, 서버 보안)과 통화 녹음·기록의 동의/법규 준수에 대한 **모든 책임은 설치자/운영자에게 있으며, 개발자는 이에 대해 책임지지 않습니다.**

---

## 키·시크릿 어디서 찾나

설치 후 각종 키·토큰 위치입니다. 폴더는 모두 **`HackyHappy-` 접두어**이므로 `~/OpenWebUI`가 아니라 `~/HackyHappy-OpenWebUI`입니다.

```bash
# 1) OpenWebUI 코어 — Gemini 키 / API Key / 시크릿 키 / 보안관제 대시보드 토큰
grep -E 'GEMINI_API_KEY|OPENWEBUI_API_KEY|WEBUI_SECRET_KEY|SECURITY_DASHBOARD_TOKEN' ~/HackyHappy-OpenWebUI/.env

# 2) Telegram Bridge — 대시보드 토큰(INTERNAL_API_SECRET) / Bot Token / Webhook Secret
grep -E 'INTERNAL_API_SECRET|TELEGRAM_BOT_TOKEN|WEBHOOK_SECRET' ~/HackyHappy-telegram-openwebui-bridge/.env

# 3) 예약 애드온 — 사용자/관리자 API 토큰(파일로 보관)
ls -1 ~/HackyHappy-reservation-addon-*-token.txt
cat ~/HackyHappy-reservation-addon-user-token.txt
```

| 키 | 위치 |
|---|---|
| Gemini API Key | `~/HackyHappy-OpenWebUI/.env` → `GEMINI_API_KEY` (Docker Secret `secrets/gemini_api_key` 로도 저장) |
| OpenWebUI API Key | `~/HackyHappy-OpenWebUI/.env` → `OPENWEBUI_API_KEY` |
| 보안관제 대시보드 토큰 | `~/HackyHappy-OpenWebUI/.env` → `SECURITY_DASHBOARD_TOKEN` (로컬/어니언 대시보드 접속·업로드·삭제) |
| Telegram 대시보드 접속 토큰 | `~/HackyHappy-telegram-openwebui-bridge/.env` → `INTERNAL_API_SECRET` |
| 예약 애드온 토큰 | `~/HackyHappy-reservation-addon-user-token.txt` / `-admin-token.txt` |

> 어떤 키인지 모를 땐 두 `.env`를 한 번에: `grep -rniE 'SECRET|API_KEY|TOKEN' ~/HackyHappy-OpenWebUI/.env ~/HackyHappy-telegram-openwebui-bridge/.env`. 키·토큰은 외부에 공개하지 마세요.
