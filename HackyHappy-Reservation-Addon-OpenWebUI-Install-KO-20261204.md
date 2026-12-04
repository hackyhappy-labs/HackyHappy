# HackyHappy Reservation Addon 설치 및 OpenWebUI Tool 등록 안내서

-   작성 기준: 2026-12-04
-   대상: `hackyhappy-labs/HackyHappy` 통합 패키지
-   예약 Addon API: `127.0.0.1:8002` (VPS 내부)
-   OpenWebUI 컨테이너 내부 API 주소:
    `http://reservation-addon-api:8000`
-   OpenWebUI Tool ID: `hackyhappy_reservation_addon`

> **중요한 운영 원칙**
>
> 이 안내서는 기존 HackyHappy 운영 환경에 예약 Addon을 별도 서비스로
> 추가하는 절차입니다. 기존 OpenWebUI, Telegram Bridge, Twilio, Nginx,
> 데이터베이스, Docker 볼륨을 초기화하거나 교체하지 않습니다.
>
> 실제 예약 확정, 전화 발신, 결제, KTX/SRT 발권은 이 Tool의 설치만으로
> 실행되지 않습니다. 외부 실행은 별도 연동과 명시적 승인이 필요합니다.
>
> `.env`, API 토큰, 관리자 API 키, 비밀번호, PIN을 GitHub나 문서에
> 올리지 마세요. 명령 출력이나 로그에도 비밀값을 표시하지 마세요.

------------------------------------------------------------------------

## 1. 통합 패키지 준비

GitHub 저장소의 Releases에서 다음 파일을 받습니다.

-   `HackyHappy-Complete-Integrated-20261204.zip`
-   `HackyHappy-Complete-Integrated-20261204.sha256`

ZIP을 풀어 파일 목록을 확인합니다. 통합 ZIP에는 기존 HackyHappy 파일과
Reservation Addon, Telegram Bridge 소스, OpenWebUI Tool 소스가 포함되어
있습니다.

OpenWebUI Tool 소스 위치:

``` text
HackyHappy/
└── reservation-addon-release/
    └── reservation-addon/
        └── openwebui-tool/
            └── reservation_addon.py
```

체크섬 파일을 함께 받은 경우 다운로드한 ZIP이 있는 디렉터리에서
검사합니다.

``` bash
sha256sum -c HackyHappy-Complete-Integrated-20261204.sha256
```

체크섬이 일치하지 않으면 설치를 진행하지 마세요.

## 2. 설치 전 현재 VPS 확인

기존 운영 서버에 설치하는 경우 먼저 실행 환경을 확인합니다.

``` bash
hostname
whoami
docker context show
docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
```

기존 서비스와 별도인 Addon 작업 디렉터리를 사용합니다. 2026-12-04 점검
당시 사용한 소스 디렉터리는 다음과 같습니다.

``` bash
$HOME/hh-integrated-inspect-20261203/HackyHappy/reservation-addon-release/reservation-addon
```

이 경로는 점검용 통합 소스 경로입니다. 실제 운영 디렉터리와 혼동하지
마세요. 운영 중인 경로가 따로 있다면 그 경로를 기준으로 진행합니다.

**기존 컨테이너를 정리하거나 Docker 전체를 초기화하지 마세요.** 다음
명령은 실행하지 않습니다.

``` text
docker compose down -v
docker system prune
docker volume prune
```

## 3. Addon 환경 파일 확인

Addon 디렉터리로 이동합니다.

``` bash
cd "$HOME/hh-integrated-inspect-20261203/HackyHappy/reservation-addon-release/reservation-addon"
```

`.env`가 이미 있으면 덮어쓰지 마세요.

``` bash
if [ -f .env ]; then
  echo "[확인] 기존 .env 파일이 있습니다. 덮어쓰지 않습니다."
else
  cp .env.example .env
  chmod 600 .env
  echo "[확인] .env.example을 복사했습니다. 필수값 설정이 필요합니다."
fi
```

환경값을 편집해야 한다면 다음 파일을 참고합니다.

``` bash
nano .env
```

운영 설정에서 특히 확인할 항목:

-   `RESERVATION_API_TOKEN`: API 사용자 인증 토큰
-   `RESERVATION_API_USER_ID`: 단일 사용자 호환 모드의 예약 주체 ID
-   `RESERVATION_OPENWEBUI_USER_SUBJECTS`: OpenWebUI 사용자 ID와 예약
    주체 ID의 매핑
-   `RESERVATION_ADMIN_TOKEN`, `RESERVATION_ADMIN_ID`: 관리자 API용 별도
    인증
-   `RESERVATION_TWILIO_ENABLED=false`
-   `RESERVATION_TWILIO_MOCK_MODE=true`
-   `RESERVATION_TELEGRAM_MODE=disabled` (별도 Bridge 통합 설정을
    승인하기 전)

토큰은 충분히 무작위인 값으로 생성하고 서로 다른 용도에 재사용하지
않습니다. Addon 사용자 토큰, Addon 관리자 토큰, 기존 HackyHappy Telegram
Bot Token은 서로 별개입니다.

파일 권한을 확인합니다.

``` bash
chmod 600 .env
stat -c '%a %n' .env
```

예상 권한은 `600`입니다. `.env`의 실제 내용을 터미널에 출력하거나 채팅에
붙여넣지 마세요.

### OpenWebUI 사용자 매핑

OpenWebUI Tool은 현재 로그인한 OpenWebUI 사용자의 ID를
`X-OpenWebUI-User-ID` 헤더로 전달합니다. Addon 서버는
`RESERVATION_OPENWEBUI_USER_SUBJECTS`에 등록된 사용자 ID만 허용합니다.

2026-12-04 현재 확인된 관리자 OpenWebUI ID는 다음과 같습니다.

``` text
31aa18e8-5423-497c-84cc-b2ee0cc956ea
```

현재 운영 구성은 이 계정을 `legacy-user` 예약 주체에 연결한 상태입니다.
추가 사용자를 허용할 때는 해당 사용자의 실제 OpenWebUI ID와 예약 주체를
확인한 후 매핑을 추가해야 합니다. 사용자 ID를 추측하거나 모든 사용자를
같은 주체로 연결하지 마세요.

## 4. Addon Docker 서비스 설치 및 확인

이 Addon의 Compose 프로젝트는 기존 HackyHappy Compose와 분리되어
있습니다.

주요 리소스:

-   Compose 프로젝트: `hackyhappy-reservation-addon`
-   API 컨테이너 서비스: `api`
-   마이그레이션 서비스: `migrate`
-   알림 Worker: `notification-worker`
-   호스트 API 바인딩: `127.0.0.1:8002` → 컨테이너 `8000`
-   영속 데이터 볼륨: `hackyhappy-reservation-addon-data`
-   전용 네트워크: `hackyhappy-reservation-addon-net`

설치가 아직 안 된 새 환경에서만 다음을 실행합니다.

``` bash
docker compose build
docker compose up -d
docker compose ps
```

이미 설치되어 실행 중인 운영 환경에서는 위 명령을 무조건 다시 실행하지
말고 현재 상태부터 확인합니다.

``` bash
docker compose ps
```

API 상태 확인:

``` bash
curl -fsS http://127.0.0.1:8002/health
```

정상 응답 예:

``` json
{"status":"ok","database":"ok"}
```

OpenWebUI 컨테이너 내부에서도 API DNS를 확인합니다. 현재 통합 환경에서
사용한 네트워크 별칭은 `reservation-addon-api`입니다.

``` bash
docker exec hackyhappy-openwebui-open-web-ui-1 \
  python -c "import urllib.request; print(urllib.request.urlopen('http://reservation-addon-api:8000/health', timeout=5).read().decode())"
```

컨테이너 이름이나 네트워크 구성이 다른 서버에서는 실제 이름을 먼저
확인하고 명령을 조정합니다. 이 확인은 API Health만 검증하며 OpenWebUI
Tool 설정까지 검증하지는 않습니다.

## 5. OpenWebUI Tool 소스 확인

Tool 소스 파일:

``` text
reservation-addon/openwebui-tool/reservation_addon.py
```

파일의 Python 문법을 확인합니다.

``` bash
python3 -m py_compile openwebui-tool/reservation_addon.py
```

Tool에는 다음 9개 기능이 정의되어 있습니다.

1.  `search_reservation_providers` --- 호텔·식당·병원·철도 후보 검색
2.  `analyze_reservation_request` --- 요청 분석 및 누락 정보 확인
3.  `create_reservation_request` --- 사용자 확인을 거친 예약 요청 제출
4.  `list_my_reservations` --- 내 예약 목록
5.  `get_reservation_details` --- 예약 상세
6.  `get_reservation_status` --- 예약 상태
7.  `get_reservation_events` --- 예약 이력
8.  `get_reservation_phone_call_status` --- 전화 승인/진행 상태 조회
9.  `request_reservation_cancellation` --- 취소 요청 제출

검색 결과는 후보 정보이며 실제 예약 가능 여부를 보장하지 않습니다. 취소
기능도 외부 업체 예약을 즉시 취소하는 기능이 아니라 Addon에 취소 요청을
제출하는 기능입니다.

## 6. OpenWebUI Tool 등록

### 6.1 중복 등록 여부 확인

OpenWebUI 관리자 계정으로 로그인하고 관리자 API 키를 준비합니다. API
키를 명령행 인수, 문서, 채팅에 직접 입력하지 마세요.

Tool ID는 다음과 같습니다.

``` text
hackyhappy_reservation_addon
```

이미 등록된 Tool을 다시 만들면 중복 오류가 발생합니다. 등록 여부를 먼저
확인하세요.

OpenWebUI API의 Tool 목록을 확인할 수 있는 관리자 화면/API를 사용합니다.
이미 `hackyhappy_reservation_addon`이 존재한다면 새로 생성하지 말고 기존
Tool의 소스와 Valve 설정을 확인합니다.

### 6.2 Tool 등록 API

2026-12-04 작업에서는 다음 OpenWebUI API로 Tool 등록이 성공했습니다.

``` text
POST http://127.0.0.1:3000/api/v1/tools/create
```

등록 요청의 핵심 필드는 다음과 같습니다.

``` json
{
  "id": "hackyhappy_reservation_addon",
  "name": "HackyHappy Reservation Addon",
  "content": "<reservation_addon.py 전체 소스>",
  "meta": {
    "description": "HackyHappy 예약 검색, 요청 분석, 예약 요청 및 상태 관리",
    "manifest": {}
  }
}
```

실제 등록 시 `content`에는 파일의 전체 Python 소스를 넣어야 합니다. 위
예시는 구조 설명용이며 그대로 전송하는 완성 JSON이 아닙니다.

등록은 OpenWebUI 관리자 인증이 필요합니다. 관리자 API 키는 안전한
프롬프트 입력 방식으로 전달하고, 스크립트 출력이나 셸 기록에 남기지
마세요.

2026-12-04 기준 등록 API는 HTTP 200을 반환했고 OpenWebUI DB에 Tool ID
`hackyhappy_reservation_addon`이 저장된 것을 확인했습니다. 따라서 **Tool
레코드 등록은 완료된 상태**입니다.

## 7. Tool Valve 설정

Tool 소스의 Valve 정의:

``` python
class Valves(BaseModel):
    API_BASE_URL: str = Field(
        default="http://reservation-addon-api:8000"
    )
    API_TOKEN: str = Field(default="")
```

필요한 값:

  Valve            값
  ---------------- ---------------------------------------------
  `API_BASE_URL`   `http://reservation-addon-api:8000`
  `API_TOKEN`      Addon의 `RESERVATION_API_TOKEN`과 동일한 값

`API_TOKEN`은 관리자 토큰이 아니라 Tool이 사용하는 Addon 사용자 API
토큰이어야 합니다. 실제 토큰은 OpenWebUI 설정에 안전하게 입력하고 문서나
GitHub에 기록하지 않습니다.

### 7.1 2026-12-04 현재 미해결 사항

Tool 등록 후 Valve 설정을 API로 업데이트하려는 시도는 HTTP 401을
반환했습니다. Valve spec 조회는 JSON `null`을 반환했습니다. DB에는 Tool
소스와 `Valves` 클래스가 존재하지만 Valve 설정 저장과 실제 Tool 호출은
아직 확인되지 않았습니다.

따라서 다음을 구분해야 합니다.

-   Tool 등록: **완료 및 확인**
-   Tool 소스 저장: **완료 및 확인**
-   Valve 값 저장: **미확인 / HTTP 401 문제 조사 필요**
-   OpenWebUI 채팅에서 실제 Tool 호출: **미검증**

HTTP 401이 발생한다고 API 토큰을 새로 만들거나 기존 운영 토큰을 교체하지
마세요. OpenWebUI 관리자 인증과 Valve 라우터 구현을 먼저 점검해야
합니다. Valve 값이 저장됐다는 확인 없이 정상 작동한다고 판단하지 마세요.

## 8. OpenWebUI에서 최종 동작 확인

Valve 설정을 정상 저장한 뒤에만 다음 순서로 테스트합니다.

1.  OpenWebUI에서 관리자 계정으로 로그인합니다.
2.  Workspace / Tools 영역에서 `HackyHappy Reservation Addon`이 있는지
    확인합니다.
3.  Tool이 사용할 수 있는 상태인지 확인합니다.
4.  테스트 요청으로 후보 검색을 실행합니다.
5.  분석 기능으로 누락된 예약 정보를 확인합니다.
6.  예약 생성은 실제 예약 세부사항을 사용자에게 보여주고 명시적으로
    확인받은 경우에만 테스트합니다.
7.  예약 목록·상세·상태·이력 조회가 사용자 소유권에 맞게 제한되는지
    확인합니다.

예약 생성 API는 `confirmed=true`가 아니면 거부하도록 구현되어 있습니다.
다만 Tool 설정과 실제 사용자 확인 흐름을 별도로 검증해야 합니다. 테스트
단계에서는 실제 업체 예약, 전화, 결제, 발권을 실행하지 않습니다.

## 9. 운영 안전 및 Telegram 주의사항

-   기존 Telegram Bot Token과 Webhook을 재사용하며 두 번째 봇을 만들지
    않습니다.
-   기존 Telegram webhook을 변경하는 `setWebhook`, `deleteWebhook`,
    `getUpdates` 또는 polling 코드를 승인 없이 실행하지 않습니다.
-   Telegram Bridge 통합은 별도 단계입니다. Bridge Token은 기존 Telegram
    Bot Token과 다른 독립 비밀값이어야 합니다.
-   Telegram Bridge 연동을 위해 기존 Bridge `.env`, Nginx, webhook
    경로를 임의로 변경하지 않습니다.
-   Twilio는 기본 비활성화 및 Mock 모드를 유지합니다.
-   호텔·식당·병원·철도 검색은 실제 예약 가능성이나 예약 확정을 의미하지
    않습니다.
-   데이터베이스와 증거 파일은 동일한 백업 시점으로 함께 보존합니다.
-   `docker compose down -v`, Docker 전체 prune, 기존 운영 볼륨 삭제를
    실행하지 않습니다.

## 10. 문제 발생 시 수집할 정보

오류가 발생하면 추가 설치나 재시작을 반복하지 말고 아래의 비민감
상태부터 확인합니다.

``` bash
docker compose ps
curl -sS -o /dev/null -w 'Addon API HTTP %{http_code}\n' \
  http://127.0.0.1:8002/health
```

OpenWebUI 컨테이너 상태:

``` bash
docker ps --filter name=hackyhappy-openwebui-open-web-ui-1 \
  --format 'table {{.Names}}\t{{.Status}}'
```

로그를 공유할 때는 API 토큰, 관리자 키, Authorization 헤더, 사용자
개인정보, 예약 상세, 전화번호를 반드시 제거합니다.

------------------------------------------------------------------------

## 11. 2026-12-04 작업 완료 및 미완료 체크리스트

### 완료 및 확인된 항목

-   [x] Reservation Addon Docker 이미지 빌드
-   [x] Addon DB 마이그레이션 실행 (head
    `0010_telegram_bridge_outbox_enhancements`)
-   [x] Addon API 컨테이너 실행
-   [x] `127.0.0.1:8002/health` HTTP 200 확인
-   [x] OpenWebUI 컨테이너에서 `reservation-addon-api:8000/health` HTTP
    200 확인
-   [x] OpenWebUI Tool 소스 Python 구문 검사
-   [x] OpenWebUI Tool `hackyhappy_reservation_addon` 등록 HTTP 200
-   [x] OpenWebUI DB에 Tool 레코드 및 소스가 저장된 것 확인

### 아직 확인이 필요한 항목

-   [ ] Tool Valve spec API가 `null`을 반환하는 원인 조사
-   [ ] Valve 값 저장 성공 확인
-   [ ] OpenWebUI 채팅에서 Tool 실제 호출
-   [ ] 예약 소유권 및 사용자별 접근 경계의 실제 통합 확인
-   [ ] Telegram Bridge의 기존 webhook 오류 복구 및 Addon 연동 검증

**이 문서의 완료 체크는 2026-12-04까지 관찰된 결과에 한정됩니다. 미완료
항목을 완료로 간주하지 마세요.**
