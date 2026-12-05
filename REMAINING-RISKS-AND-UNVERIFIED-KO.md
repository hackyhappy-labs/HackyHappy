# 남은 위험과 미검증 항목

## A. 실행·검증하지 못한 것 (전부 미검증)
1. **Fresh Install 자체**: `install.sh --fresh`를 실제로 실행하지 않았습니다. 본체 설치기와 Telegram 설치기는 스텁으로 대체했습니다.
2. **실제 Docker**: 빌드·기동·헬스체크·네트워크 공유(`docker inspect` 등)는 스텁입니다.
3. **실제 OpenWebUI**: 가짜 서버로 v0.9.6 API 소스에서 확인한 동작을 재현했을 뿐입니다. 실제 응답·권한·잠금 동작은 확인하지 않았습니다.
4. **VPS·운영 서버**: 접속하지 않았고 기존 데이터·자격증명·Telegram 상태를 확인하지 못했습니다.
5. **Telegram**: Webhook 수신, 봇 명령, 알림은 실행하지 않았습니다. `getWebhookInfo`로 운영 등록 상태를 읽는 것도 하지 않았습니다.
6. **Tool 실제 호출**: OpenWebUI 대화에서 Tool을 호출해 Addon에 도달하는 end-to-end(헤더 `X-OpenWebUI-User-ID` → 매핑 → 토큰 subject)는 실환경에서 확인하지 않았습니다.

## B. 승인이 필요한 결정·위험 (Telegram Webhook)
- `components/…Telegram-Bridge-v1.0.0`의 "webhook_url 없는 수신 전용"은 PTB 22.8에서 **생성된 주소로 `set_webhook`을 호출**합니다(실행으로 확인). 사용하지 마세요. 정규 소스에는 반영하지 않았습니다.
- 정규 Bridge의 polling 대체 경로는 `delete_webhook(drop_pending_updates=True)`를 호출합니다. 정상 설치(`USE_WEBHOOK=true`)에서는 해당되지 않으나 설정이 손상되면 위험합니다. 수정은 기능 영향이 있어 **적용하지 않았고 승인이 필요**합니다(권장안: `TELEGRAM-BRIDGE-WEBHOOK-SAFETY-KO.md`).
- Bridge 컨테이너 재생성 시 PTB가 `.env` 값으로 Webhook을 재등록합니다(기존 공식 동작). `.env`와 운영 등록값이 다르면 등록이 바뀝니다.
- 이전에 제가 적어 둔 "webhook_url이 없으면 delete_webhook이 호출된다"는 메모는 틀렸고 위 내용이 사실입니다.

## C. 설계상 한계·주의
1. **Tool 파일 버전 표식 없음**(Addon Tool): 버전 비교·다운그레이드 방지가 불가능하며, 내용이 다르면 백업 후 덮어씁니다. Browser Agent Tool은 버전 표식이 있습니다.
2. **Valve 암호화 미확인**: OpenWebUI의 Valve 암호화(`ENABLE_VALVE_ENCRYPTION`) 설정을 확인하지 못했습니다. 저장된 토큰은 암호화되지 않았을 수 있고, Tool 쓰기 권한이 있는 사용자는 Valve 값을 볼 수 있습니다. 백업 `valves.json`도 토큰을 포함할 수 있습니다(0600).
3. **API 키가 JWT일 수 있음**: 본체 설치기는 장기 키 발급에 실패하면 JWT로 대체하며 만료됩니다. 만료 후 도우미는 401로 중단(변경 없음)합니다.
4. **API 키 권한**: 사용자 조회(`/api/v1/users/all`)는 관리자 전용이며 키 엔드포인트 제한이 걸려 있으면 403입니다. 이 경우 사용자 매핑은 건너뜁니다(추측하지 않음).
5. **Tool 쓰기 권한**: 관리자 접근 우회 설정(`BYPASS_ADMIN_ACCESS_CONTROL`)이 꺼져 있으면 관리자도 Tool 갱신이 거부될 수 있습니다.
6. **Tool 공개 범위 기본값(제 결정)**: 기본은 비공개(관리자 전용)이고 Tool 호출 사용자가 비관리자면 **최초 생성 시에만** read 권한을 부여합니다. 이미 있는 Tool의 공개 범위는 바꾸지 않습니다. 다르게 원하시면 알려 주세요.
7. **Browser Agent 업그레이드 경로(제 결정)**: `upgrade-browser-agent-v6.5.0.sh`는 변경하지 않았으므로 업그레이드 시 Tool이 자동 갱신되지 않습니다(수동 `register_browser_agent_tool.py` 실행).
8. **기존 Valve 값 보존(제 결정)**: 다르더라도 덮어쓰지 않고 키 이름만 경고합니다. 맞추려면 `--sync-key` / `--sync-token`.
9. **계정 여러 개**: 자동 매핑은 "계정 1개 + 관리자"일 때만이며 그 외에는 직접 지정해야 합니다. pending 계정은 거부됩니다. Addon은 사용자 1명당 subject 1개 구조라 `legacy-user`는 한 계정에만 연결됩니다.
10. **Bridge `.env`의 `ALLOWED_USER_IDS`가 숫자 하나가 아니면**(여러 명 포함) `configure-integrated-addon.sh`가 기존 공식 검사에 따라 중단합니다(수동 구성 필요).
11. **OpenWebUI 컨테이너 이름 탐지 수정**: 기존 설치 스크립트의 이름 grep 방식은 실제 Compose 이름과 어긋날 가능성이 높아 compose 서비스 조회를 우선하도록 고쳤습니다(실환경 미검증).

## D. 공식 패키지에서 발견했지만 건드리지 않은 것
1. 공식 ZIP에 `__pycache__/*.pyc` 62개가 포함돼 있습니다(그대로 유지, 통합본에 새 pyc 없음).
2. 레거시 Browser Agent 설치기에 DELETE 관련 버그가 있으나 `--fresh` 경로에서는 사용되지 않아 변경하지 않았습니다.
3. 기존 설치 스크립트 `setup-telegram-bridge-…sh`는 설치 중 명시적 `setWebhook`을 실행합니다(기존 공식 동작, 변경 없음).

## E. 테스트 한계
- 모든 신규 테스트의 OpenWebUI는 제가 만든 가짜 서버라, 가짜 서버와 같은 오해를 코드가 공유할 수 있습니다(실제 OpenWebUI 소스를 읽어 맞췄지만 실행 검증은 아님).
- P2~P4 변이 테스트의 상세 출력은 보존하지 않았고, P5·P6·통합 변이 테스트(20개)만 전부 이 세션에서 재현 가능하게 실행했습니다.
- 시뮬레이션은 root가 아닌 `nobody` 사용자로 실행했지만, 실제 사용자 환경(sudo, 파일 소유권 1001 등)은 `sudo` 스텁으로 대체했습니다.

## F. 별도 승인이 필요한 일
VPS 배포, 운영 서버 읽기 전용 점검(`getWebhookInfo` 포함), 정규 Bridge의 polling 대체 경로 수정, Tool 공개 범위 정책 변경, 업그레이드 경로 Tool 자동 갱신 추가.
