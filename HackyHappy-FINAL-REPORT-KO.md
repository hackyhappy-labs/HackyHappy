# HackyHappy Labs 개발 완료 보고서 (P2~P6 통합)

작성일: 2026-12-05 · 대상: `HackyHappy-Labs-Complete-Platform-20261204-Integrated-20261205.zip`

## 1. 결론
Fresh Install 흐름에서 **Browser Agent와 Reservation Addon의 OpenWebUI Tool 등록, Valve 설정, OpenWebUI 사용자 매핑을 자동화**하고, 기존 Telegram Bridge와 연결했습니다. 기존 공식 파일 249개 중 240개는 바이트 동일, 9개만 의도한 수정, 삭제 0개이며 16개를 추가했습니다. 신규 테스트 164개와 기존 테스트 165개가 모두 통과했습니다(최종 ZIP을 새로 풀어서 실행).

**단, 전부 가짜 OpenWebUI 서버와 스텁 기반 검증입니다. 실제 Fresh Install, Docker, OpenWebUI, VPS, Telegram에서는 실행·검증하지 않았습니다.** 실환경 검증은 별도 승인 후 진행해야 합니다.

**승인이 필요한 중요 발견이 하나 있습니다(Telegram Webhook, 아래 4번).** Bridge 런타임 코드는 변경하지 않았습니다.

## 2. 기준과 작업 방식
- 기준: `HackyHappy-Labs-Complete-Platform-20261204-Fresh-Install.zip`, SHA256 `2a37f43c88768c5462a9ca5f0f732656837b966cbe5b10a7c187f1a31586ecd5`. 작업 시작과 종료 시점에 모두 일치함을 확인했고 원본 ZIP은 수정하지 않았습니다.
- 별도 작업 폴더에서 작업했고, 수정한 모든 파일의 원본을 백업했으며 단계별 diff를 보관했습니다. Git stage/commit/push, VPS 접속, 운영 변경은 하지 않았습니다.
- 지시하신 대로 P2 검증 → P3 → P4 → P5 → P6 → 통합 테스트 → 최종 ZIP 순서로, 각 단계의 코드와 테스트가 통과한 뒤에 다음 단계로 진행했습니다. P2는 이전 결과를 그대로 믿지 않고 실제 파일·테스트를 다시 확인했습니다(53/53 통과).
- 새 스크립트 머리에 `Author: webmaster@vulva.sex`를 넣었습니다.

## 3. 단계별 결과
| 단계 | 내용 | 주요 파일 | 테스트 |
|---|---|---|---|
| P2 | 공통 Tool 등록 모듈: 표준 라이브러리만 사용, API 키는 환경·파일로만, 비밀 비출력, 읽기 확인, 백업, Tool 삭제 없음, Valve 병합 | `HackyHappy/lib/owui_tool_register.py` | 53 |
| P3 | Browser Agent 설치 직후 Tool `ai_browser_agent` 자동 등록 + Valve(`BROWSER_AGENT_URL`, `BROWSER_AGENT_API_KEY`). 실패해도 설치 유지(비치명) | `register_browser_agent_tool.py`, 설치기 수정 | 25 |
| P4 | `configure-integrated-addon.sh`를 멱등 설정으로 개편(자격증명은 없을 때만 생성, JSON 맵 병합, 충돌 시 쓰기 전 중단, 백업, `--dry-run`, 토큰 회전 옵션). OpenWebUI 컨테이너 탐지를 compose 서비스 우선으로 수정 | `configure_addon_env.py`, 스크립트 수정 | 32 |
| P5 | 실제 API로 OpenWebUI 사용자 조회 → `legacy-user` 매핑(추측 금지), Tool `hackyhappy_reservation_addon` 등록 + Valve(`API_BASE_URL`, 해시가 일치할 때만 `API_TOKEN`) | `register_addon_tool.py` | 38 |
| P6 | Telegram Bridge 안전 점검(4번). 새 코드가 Telegram API를 호출하지 않음을 정적·AST 테스트로 고정, PTB 동작 고정 테스트 | `test_telegram_safety.py`, `ptb_probe.py`, 안전 문서 | 9 |
| 통합 | `install.sh --check`에 신규 파일·구문 검사 추가, 종료 안내 갱신, 문서 갱신, 실제 `install.sh --fresh` 시뮬레이션 | `install.sh`, INSTALL-KO/EN | 7(시뮬레이션) |

최종 설치 흐름: 본체 → Browser Agent(+Tool 등록) → Telegram Bridge(변경 없음) → Addon 설정(멱등) → **사용자 매핑 → Addon 기동 → Bridge 재생성 → 헬스체크 → Tool 등록**. 매핑을 Addon 기동 전에 둔 것은 컨테이너가 최종 `.env`로 시작하게 하기 위해서이며 테스트로 순서를 확인했습니다.

## 4. 중요 발견: Telegram Webhook (승인 필요)
python-telegram-bot 22.8 소스를 읽고, 네트워크 없는 기록용 Bot으로 실제 시작 호출을 확인했습니다.
- `run_webhook(webhook_url=…)`은 시작할 때마다 `set_webhook(URL, secret, max_connections=40)`을 호출합니다. 정규 소스의 Webhook 모드가 이 방식입니다.
- **`components/…Telegram-Bridge-v1.0.0`의 "webhook_url 없는 수신 전용" 방식은 "기존 Webhook 유지"가 아닙니다.** PTB가 `http://0.0.0.0:8443/telegram-webhook` 같은 주소를 생성해 `set_webhook`을 호출합니다. 운영에서는 시작 실패 또는 기존 Webhook 덮어쓰기로 이어질 수 있습니다. 그 패키지의 `verify-package.sh`는 `set_webhook` 문자열 유무만 봐서 잡지 못합니다. 앞서 "components의 안전한 변경만 반영"하기로 했지만 **이 변경은 정규 소스에 반영하지 않았습니다.** Fresh Install은 정규 소스를 복사하며 이 설치기를 사용하지 않습니다.
- 정규 소스의 `USE_WEBHOOK=false` 또는 도메인 누락 시 polling 경로는 `delete_webhook(drop_pending_updates=True)`를 호출합니다. 정상 설치에서는 해당되지 않지만 설정 손상 시 위험합니다.
- 제가 앞서 적어 둔 "webhook_url이 없으면 delete_webhook" 메모는 틀렸습니다(위가 사실).
- 판단: 운영 상태를 확인할 수 없고 polling 제거는 기존 기능 삭제이므로 **Bridge 런타임은 변경하지 않았습니다.** 권장 수정안은 `HackyHappy/TELEGRAM-BRIDGE-WEBHOOK-SAFETY-KO.md`에 있으며 적용 여부는 승인이 필요합니다. 이 발견은 작업 도중에 이미 중간 보고했습니다.
- 알아 둘 점: Bridge 컨테이너가 재생성되면(연동 변수 추가 시 `configure-integrated-addon.sh`가 재생성) PTB가 `.env` 값으로 Webhook을 다시 등록합니다. 기존 공식 동작이며 새 코드가 직접 호출하는 것이 아닙니다.

## 5. 안전 원칙 준수
| 원칙 | 결과 |
|---|---|
| 원본 ZIP 불변, 별도 작업 폴더, 수정 파일 백업·diff | 준수 |
| 비밀 비출력 | 출력·보고서·Tool 등록 로그에 토큰·키 없음(테스트로 확인). 변경 파일 비밀 스캔: 가짜 테스트 값만 있음 |
| 기존 사용자 데이터·자격증명 보존 | 자격증명은 없을 때만 생성, JSON 맵 병합, 기존 Valve·매핑 덮어쓰기 금지, 변경 전 백업 |
| Telegram Webhook 보호 | 새 코드는 setWebhook/deleteWebhook/getUpdates/drop_pending_updates/polling/api.telegram.org를 호출하지 않음(정적+AST+시뮬레이션 로그). 변이 테스트로 검출 확인 |
| 기존 기능 삭제·약화 금지 | 삭제 0, 기존 테스트 165개 전부 통과, 기존 테스트 파일 변경 없음 |
| 사용자 ID 추측 금지 | 실제 API 조회만 사용. 모호하거나 실패하면 쓰지 않고 중단. API 키 소유자를 호출 사용자로 가정하지 않음 |
| 파괴적 Docker 명령 금지 | 시뮬레이션 로그에서 down/rm/stop/prune/volume 등 없음 |
| `git` stage/commit/push, VPS 접속 | 하지 않음 |

## 6. 제가 내린 결정 (검토 요청)
1. Tool 공개 범위 기본값: 비공개(관리자 전용). Tool 호출 사용자가 비관리자면 **최초 생성 시에만** read 권한 부여. 기존 Tool의 범위는 바꾸지 않음.
2. Browser Agent 업그레이드 스크립트는 변경하지 않아 Tool이 자동 갱신되지 않음.
3. 기존 Valve 값은 다르더라도 보존하고 키 이름만 경고. `--sync-key` / `--sync-token`으로 명시 덮어쓰기.
4. 계정 자동 매핑은 "계정 1개이며 관리자"일 때만. 그 외는 `--openwebui-user-email` / `--openwebui-user-id`(또는 환경변수)로 지정.
5. 레거시 Browser Agent 설치기의 DELETE 관련 버그는 `--fresh` 경로에서 쓰이지 않아 건드리지 않음.
6. 공식 ZIP에 들어 있는 `__pycache__/*.pyc` 62개는 그대로 둠(통합본에 새 pyc 없음).

## 7. 변경 요약 (공식 대비)
수정 9: `install.sh`, `configure-integrated-addon.sh`, Browser Agent 설치기·`SHA256SUMS`·README(KO/EN)·CHANGELOG, `INSTALL-KO.md`, `INSTALL-EN.md`. 추가 16: 공통 모듈, Browser Agent 등록 도우미, Addon 설정·등록 도우미, 문서 3개, 테스트 8개 파일(가짜 서버·PTB 프로브 포함), 패키지 변경 요약. 전체 목록은 `CHANGED-FILES.txt`, diff는 `FULL-DIFF-official-to-integrated.diff`.
최종 ZIP이 공식 원본과 구분되도록 폴더·파일명을 `…-Integrated-20261205`로 하고, INSTALL 문서의 압축 해제 명령도 새 이름으로 바꿨습니다.

## 8. 테스트 요약 (`TEST-RESULTS-P2-P6.txt`)
구문 검사·설치 사전검사·단위·시뮬레이션 통합·기존 테스트·패키지 검증을 구분해 기록했습니다. 신규 164 + 기존 165 = 329 통과, 실패 0. 변이 테스트 P5 9개, P6 5개, 통합 6개는 모두 검출했습니다. P2~P4의 변이 테스트도 당시 수행했지만 상세 출력은 보존하지 않았습니다. 최종 ZIP을 새로 풀어서 전체 스위트를 다시 실행해 통과했습니다.

## 9. 남은 위험·미검증
`REMAINING-RISKS-AND-UNVERIFIED-KO.md`에 전체 목록이 있습니다. 핵심: 실환경 전부 미검증, Valve 암호화 미확인(저장 토큰이 평문일 수 있음), API 키가 JWT로 대체돼 만료될 수 있음, 관리자 키 권한(403)·Tool 쓰기 권한 제약 가능, Addon Tool에 버전 표식 없음.

## 10. 다음 단계와 별도 승인 항목
1. 실제 VPS(또는 동일한 신규 서버)에서 `FRESH-INSTALL-PROCEDURE-KO.md`대로 Fresh Install 실행 및 확인 — **VPS 배포 승인 필요**.
2. 운영 서버 Webhook 등록 상태 읽기 전용 확인 — 승인 필요.
3. 정규 Bridge의 polling 대체 경로 수정 여부 결정 — 승인 필요.
4. 위 6번의 결정 사항 확인.

## 11. 산출물
통합 ZIP, `SHA256SUMS`, 본 보고서, `CHANGED-FILES.txt`, `FULL-DIFF-official-to-integrated.diff`, `TEST-RESULTS-P2-P6.txt`, `PRESERVATION-VERIFICATION.txt`, `FRESH-INSTALL-PROCEDURE-KO.md`, `RECOVERY-PROCEDURE-KO.md`, `REMAINING-RISKS-AND-UNVERIFIED-KO.md`.
