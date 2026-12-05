# Fresh Install 절차 (통합본)

> **이 절차는 아직 한 번도 실제 서버에서 실행·검증되지 않았습니다.** 개발 환경에서는 가짜 OpenWebUI 서버와 스텁으로 흐름만 시뮬레이션했습니다. 실제 VPS 배포·운영 검증은 별도 승인 후에 진행하세요.

패키지: `HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205.zip` (공식 원본과 이름·폴더명이 다릅니다)

## 0. 준비물
- 새 Ubuntu VPS, Docker + Compose 플러그인, `python3`, `unzip`, sudo 가능한 **일반 사용자**(root 불가)
- HTTPS 공개 도메인(Nginx `/telegram-webhook` 경로 사용), 기존 Telegram Bot Token(하나만 재사용), Telegram 관리자 숫자 ID
- 모델/전화 관련 API 키(본체 설치기가 직접 묻습니다)

## 1. ZIP 확인과 압축 해제
```bash
cd "$HOME"
sha256sum -c SHA256SUMS            # 함께 받은 SHA256SUMS로 ZIP 무결성 확인(OK 여부만 확인)
unzip -q HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205.zip
cd HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205
chmod +x install.sh
./install.sh --check               # 정적 사전 검사(Docker 기동/Webhook 수신은 검증하지 않음)
```

## 2. (선택) Tool 사용자 계정 미리 지정
신규 서버는 OpenWebUI 계정이 관리자 1개뿐이라 지정이 필요 없습니다. 계정이 여러 개인 서버라면 설치 전에 지정합니다.
```bash
export HH_ADDON_OPENWEBUI_USER_EMAIL='실제계정@example.com'   # 또는 HH_ADDON_OPENWEBUI_USER_ID
```
건너뛰기 스위치: `HH_SKIP_TOOL_REGISTER=1`(Tool 자동 등록 생략), `HH_SKIP_OWUI_MAPPING=1`(사용자 매핑 생략).

## 3. 설치
```bash
./install.sh --fresh
```
`YES` 확인 후 다음이 순서대로 진행됩니다.

| 단계 | 내용 | 이번 통합에서 자동화된 부분 |
|---|---|---|
| [1/4] 본체 | OpenWebUI 등 설치. 관리자 계정 가입 후 장기 API 키를 발급·`.env`에 저장 | (기존 동작) |
| [2/4] Browser Agent | 빌드·기동·헬스체크 | 헬스체크 성공 후 Tool `ai_browser_agent` 등록 + Valve `BROWSER_AGENT_URL`, `BROWSER_AGENT_API_KEY` |
| [3/4] Telegram Bridge | Nginx 경로·Webhook 등록(기존 공식 스크립트) | 없음(변경하지 않음) |
| [4/4] Reservation Addon | 설정·빌드·Bridge 연결 | 멱등 `.env` 설정, OpenWebUI 사용자 실제 조회→`legacy-user` 매핑, Tool `hackyhappy_reservation_addon` 등록 + Valve |

자동 단계는 모두 **실패해도 설치를 유지**하며, 실패 시 로그에 `수동 등록` / `수동 매핑` 안내가 나옵니다.

## 4. 설치 직후 확인
1. 로그에 `수동 등록`, `수동 매핑` 문구가 없는지 확인합니다. 있으면 `RECOVERY-PROCEDURE-KO.md`의 해당 항목을 따르세요.
2. `docker compose ps`(OpenWebUI, Browser Agent, Addon 각 프로젝트)와 헬스: `curl -fsS http://127.0.0.1:3000/health`, `http://127.0.0.1:8002/health`.
3. OpenWebUI 관리자 화면 → Workspace → Tools에 `ai_browser_agent`, `hackyhappy_reservation_addon`이 있고 Valve가 설정돼 있는지 확인합니다(Tool 기본 공개 범위는 관리자 전용).
4. 등록 보고서(비밀 없음): `~/.local/share/hackyhappy-backups/*-tool-register-*/report.json`.
5. 토큰 파일: `~/reservation-addon-user-token.txt`, `~/reservation-addon-admin-token.txt`(권한 600). 공개 채널·GitHub에 올리지 마세요. 관리자 토큰은 Tool Valve에 넣지 않습니다.
6. 기능 시험은 읽기 전용 동작(예약 후보 조회 등)부터 하세요. 실제 예약·전화·결제는 Addon의 별도 승인 정책을 따르며 설치만으로 실행되지 않습니다.

## 5. 하지 말아야 할 것
- `components/HackyHappy-Telegram-Bridge-v1.0.0`의 설치기를 운영 서버에 쓰지 마세요(Webhook 관련 위험, `HackyHappy/TELEGRAM-BRIDGE-WEBHOOK-SAFETY-KO.md` 참고).
- `--reset-docker`나 Docker 볼륨 삭제를 직접 실행하지 마세요(`--fresh`는 실행하지 않으며 기존 컨테이너가 있으면 중단합니다).
- 기존 경로가 있으면 `--fresh`는 덮어쓰지 않고 중단합니다. 재설치가 아니라 복구라면 `RECOVERY-PROCEDURE-KO.md`를 사용하세요.
