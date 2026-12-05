# 설치·설정 복구 절차

`<PKG>` = 압축을 푼 통합본 폴더. 아래 모든 명령은 **재실행해도 안전(멱등)** 하며, 변경이 없으면 파일·OpenWebUI에 아무것도 쓰지 않습니다. `--dry-run`으로 먼저 계획만 볼 수 있습니다.

## 백업이 남는 위치
| 대상 | 위치 |
|---|---|
| Addon `.env` | `<PKG>/HackyHappy/reservation-addon-release/reservation-addon/.env.backup-<시각>` (0600) |
| Bridge `.env` | `~/telegram-openwebui-bridge/.env.backup-<시각>` (0600) |
| 토큰 파일 교체 시 | `~/reservation-addon-*-token.txt.bak-<시각>` |
| OpenWebUI Tool 이전 내용·Valve | `~/.local/share/hackyhappy-backups/browser-agent-tool-register-<시각>/`, `addon-tool-register-<시각>/` 아래 `backup/` (`<tool_id>.<UTC시각>.content.py`, `<tool_id>.<UTC시각>.valves.json`; 디렉터리 0700·파일 0600. **valves.json에는 토큰이 들어 있을 수 있으니 공유 금지**) |
| Browser Agent 설치 | `~/.local/share/hackyhappy-backups/browser-agent-v6.5.0-install-<시각>/` |
| 등록 보고서(비밀 없음) | 위 `*-tool-register-<시각>/report.json` |

## 증상별 복구
**1. 설치 로그에 "Tool 자동 등록이 완료되지 않았습니다" (OpenWebUI 지연·401·403 등)**
```bash
# Browser Agent
OWUI_DIR="$HOME/HackyHappy-OpenWebUI" python3 -I <PKG>/components/HackyHappy-Browser-Agent-v6.5.0/register_browser_agent_tool.py
# Reservation Addon (Tool 등록 + 사용자 매핑을 다시 시도)
bash <PKG>/HackyHappy/reservation-addon-release/configure-integrated-addon.sh
```
종료 코드: 3 인증/권한, 4 API·네트워크, 5 읽기 확인 실패, 10 선행 조건 없음(아무것도 전송하지 않음). 코어 `.env`의 `OPENWEBUI_API_KEY`가 비어 있거나 만료(JWT 대체 시)되었으면 OpenWebUI에서 API 키를 새로 발급해 `~/HackyHappy-OpenWebUI/.env`에 넣은 뒤 다시 실행하세요.

**2. "수동 매핑" — 계정이 여러 개라 사용자 매핑을 건너뜀 / 잘못된 사용자로 매핑됨**
```bash
bash <PKG>/HackyHappy/reservation-addon-release/configure-integrated-addon.sh --openwebui-user-email 실제계정@example.com
```
- 대상 계정이 이미 다른 subject로, 또는 `legacy-user`가 이미 다른 ID로 매핑돼 있으면 충돌로 보고하고 **덮어쓰지 않습니다**. 잘못된 매핑은 `.env.backup-<시각>`을 `.env`로 복사해 되돌리거나 `RESERVATION_OPENWEBUI_USER_SUBJECTS`를 직접 고친 뒤 Addon을 반영하세요.
- 반영: `docker compose --project-directory <PKG>/HackyHappy/reservation-addon-release/reservation-addon up -d`(설정 변경 시에만 재생성).

**3. Tool Valve의 `API_TOKEN`이 어긋남 / 토큰 파일 분실**
- 저장된 해시와 파일이 일치할 때만 자동 설정되므로 불일치하면 Valve를 비워 둡니다(로그에 이유 표시).
- 새 토큰 발급과 Valve 갱신: `bash <PKG>/…/configure-integrated-addon.sh --rotate-user-token --sync-token`. 이전 토큰 파일은 `.bak-<시각>`으로 남습니다. 기존 Valve 값은 `--sync-token` 없이는 덮어쓰지 않습니다.
- Browser Agent 키를 `.env` 값으로 맞추려면 `register_browser_agent_tool.py --sync-key`.

**4. Tool 내용 또는 Valve를 이전 상태로 되돌리기**
OpenWebUI 관리자 화면에서 `backup/`의 `*.content.py` 내용을 Tool에 붙여 넣거나 `*.valves.json` 값을 Valve에 입력합니다. 스크립트는 Tool을 삭제하지 않으며 Tool 내용은 달라졌을 때만 백업 후 갱신합니다.

**5. Addon/Bridge 설정을 이전 시점으로**
`.env.backup-<시각>` 중 원하는 파일을 `.env`로 복사(권한 0600) → Addon은 위 `up -d`, Bridge는 `~/telegram-openwebui-bridge`에서 `docker compose up -d --no-deps telegram-bot`. 큐 키(`secrets/reservation_bridge_queue_key`)는 스크립트가 덮어쓰지 않습니다.

**6. "Bridge 토큰 불일치"로 configure가 중단됨**
어느 쪽이 맞는지 확인한 뒤 `--bridge-token-source addon` 또는 `bridge`로 다시 실행합니다. Bridge `.env`의 `ALLOWED_USER_IDS`가 숫자 하나가 아니면(여러 개 포함) 기존 공식 검사에 따라 중단합니다. 하나만 남기거나 수동 구성하세요.

**7. 관리자 토큰 / 사용자 토큰 혼동**
관리자 토큰은 Tool Valve에 쓰지 않습니다. 사용자 토큰과 같으면 설정 단계에서 거부됩니다.

**8. OpenWebUI에서 403(키 권한)·Tool 쓰기 불가**
API 키 소유자가 관리자여야 사용자 조회·Tool 등록이 됩니다. 관리자도 Tool 쓰기 권한이 필요할 수 있습니다(OpenWebUI 설정에 따라 다름). 이 경우 자동 단계는 변경 없이 중단하고 수동 안내를 출력합니다.

**9. Telegram Webhook이 예상과 다를 때** (읽기 전용 확인은 운영 연결이므로 별도 승인 필요)
새 코드는 Webhook을 설정·삭제하지 않습니다. 다만 Bridge 컨테이너가 재생성되면 PTB가 `.env`의 `SERVER_DOMAIN`/`WEBHOOK_SECRET`으로 다시 등록합니다. `.env` 값이 운영 등록값과 같은지 확인하세요(`HackyHappy/TELEGRAM-BRIDGE-WEBHOOK-SAFETY-KO.md`).

## 패키지 전체를 공식 원본으로 되돌리기
통합본이 바꾼 공식 파일은 9개뿐입니다(`CHANGED-FILES.txt`). 공식 ZIP(SHA256 `2a37f43c88768c5462a9ca5f0f732656837b966cbe5b10a7c187f1a31586ecd5`)을 다시 풀어 그 9개를 되돌리면 됩니다. 이미 만들어진 `.env`·토큰 파일·OpenWebUI의 Tool/Valve/매핑은 위 백업으로 개별 복원합니다. 통합본의 스크립트는 사용자 데이터·컨테이너·볼륨·Telegram 설정을 삭제하지 않습니다.
