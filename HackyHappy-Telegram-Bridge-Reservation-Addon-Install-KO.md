# HackyHappy Telegram Bridge + Reservation Addon 통합 설치 안내서

-   배포 파일:
    `HackyHappy-telegram-bridge-reservation-addon-integrated-20261203.tar.gz`
-   대상 환경: Ubuntu 24.04 LTS, Docker Engine, Docker Compose
-   기준 저장소: `hackyhappy-labs/HackyHappy`
-   문서 상태: **설치 전 절차 안내 / 실제 VPS 설치 미검증**

> **중요:** 이 문서는 통합 패키지의 구성과 안전한 설치 순서를
> 안내합니다. 2026-12-03 기준으로 패키지의 셸 문법·압축 무결성·일부
> 테스트 결과는 확인되었지만, 실제 VPS에서 통합 설치 및 Telegram 실전
> 송수신까지 검증된 상태는 아닙니다. 특히 기존 Telegram 봇의
> Webhook/Polling을 건드리지 않는 안전한 설치 절차가 먼저 확인되어야
> 합니다. 아래의 주의사항을 지키고, 검토되지 않은 설치 스크립트를 그대로
> 실행하지 마세요.

## 1. 설치 목표와 구성

이 통합 패키지는 기존 HackyHappy Telegram 봇을 재사용하여 OpenWebUI 대화
기능과 Reservation Addon을 연결하는 것을 목표로 합니다.

``` text
Telegram 사용자
      |
      v
기존 Telegram Bot / Telegram Bridge
      |                         |
      v                         v
OpenWebUI / 해피해키 AI       Reservation Addon API
                                |
                                v
                     예약 요청·상태·취소·알림 처리
```

핵심 원칙:

-   Telegram 봇은 **기존 봇 하나만** 사용합니다.
-   기존 Bot Token을 새로 발급하거나 두 번째 봇을 만들지 않습니다.
-   기존 Webhook 또는 Polling 설정을 임의로 변경하지 않습니다.
-   설치 과정에서 `setWebhook`, `deleteWebhook`, `getUpdates`를 임의
    호출하지 않습니다.
-   예약 실행·전화·결제·열차표 발권 등 외부 실행은 사용자 승인 없이
    진행하지 않습니다.
-   기존 OpenWebUI, Browser Agent, Twilio 설정 및 Docker 네트워크를
    임의로 초기화하지 않습니다.
-   `.env`, 토큰, API 키, PIN, Bridge Token은 터미널 출력이나 채팅에
    붙여넣지 않습니다.

## 2. 패키지 파일과 무결성 확인

패키지가 서버의 사용자 홈에 있다고 가정합니다.

``` bash
cd "$HOME"

ARCHIVE="$HOME/HackyHappy-telegram-bridge-reservation-addon-integrated-20261203.tar.gz"

test -s "$ARCHIVE" || {
  echo "패키지 파일을 찾을 수 없습니다: $ARCHIVE"
  exit 1
}

sha256sum "$ARCHIVE"
tar -tzf "$ARCHIVE" | head -100
```

기준 SHA256:

``` text
7afef9936eaeeef7b46579fc564b01e41a4e20d1ecea759942e1e9026258a55c
```

실제 계산값이 위 값과 다르면 압축을 풀거나 설치하지 말고 파일을 다시
받으세요.

## 3. 안전한 작업 디렉터리에 압축 해제

기존 운영 디렉터리에 바로 덮어쓰지 않습니다.

``` bash
WORK="$HOME/hh-integrated-inspect-20261203"
mkdir -p "$WORK"

tar -xzf "$ARCHIVE" -C "$WORK"

echo "===== 압축 해제된 최상위 파일 ====="
find "$WORK" -maxdepth 3 -type f | sort | head -200
```

예상 주요 구성:

``` text
HackyHappy/
├── setup-telegram-bridge-calendar-hackyhappy-paths.sh
├── telegram-bridge-source/
│   └── bot/
│       ├── telegram_bot.py
│       ├── reservation_bridge.py
│       ├── bridge_queue.py
│       ├── requirements.txt
│       ├── Dockerfile
│       └── entrypoint.sh
└── reservation-addon-release/
    ├── install.sh
    ├── .env.example
    ├── reservation-addon/
    ├── docs/
    └── ...
```

실제 파일 구성은 패키지 버전에 따라 달라질 수 있으므로 `find` 결과를
기준으로 확인하세요.

## 4. 설치 전 VPS 상태 확인

이 단계는 읽기 전용입니다. 컨테이너를 중지하거나 설정을 바꾸지 않습니다.

``` bash
echo "===== Docker 컨테이너 ====="
sudo docker ps -a --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}'

echo
echo "===== Docker 네트워크 ====="
sudo docker network ls

echo
echo "===== HackyHappy Compose 상태 ====="
if [ -f "$HOME/HackyHappy-OpenWebUI/docker-compose.yml" ]; then
  sudo docker compose -f "$HOME/HackyHappy-OpenWebUI/docker-compose.yml" ps
else
  echo "기본 HackyHappy Compose 파일을 찾지 못했습니다."
fi

echo
echo "===== 기존 Telegram Bridge 컨테이너 ====="
sudo docker ps -a --filter name=telegram --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}'
```

다음 항목을 확인한 뒤 진행합니다.

-   OpenWebUI가 정상 실행 중인지
-   Browser Agent가 정상 실행 중인지
-   이미 실행 중인 Telegram Bridge가 있는지
-   Browser Agent 설치 과정에서 만들어진 Telegram 임시 컨테이너가 있는지
-   기존 Bridge가 연결된 Docker 네트워크 이름이 무엇인지

**네트워크 이름을 추측해서 설정하지 마세요.** 실제 `docker network ls`와
컨테이너의 네트워크 연결을 확인해야 합니다.

## 5. Telegram Bridge 설치 시 주의사항

패키지 안의 다음 파일은 기존 설치 흐름을 포함한 스크립트입니다.

``` text
setup-telegram-bridge-calendar-hackyhappy-paths.sh
```

**2026-12-03 검토 기준으로 이 파일을 그대로 실행하지 마세요.**

기존 스크립트에는 다음과 같은 동작이 포함되어 있는 것으로
확인되었습니다.

-   Telegram Bot Token을 다시 입력받는 절차
-   도메인 설정에 따라 Webhook 모드를 선택하는 절차
-   Telegram `setWebhook` API 호출 구간
-   Polling 모드에서 `drop_pending_updates=True`를 사용하는 구간
-   기존 설치 디렉터리를 덮어쓸 때 Compose 서비스를 내리고 디렉터리를
    교체하는 절차
-   HackyHappy `.env`를 수정하고 일부 서비스를 재생성하는 절차

이 동작은 기존 운영 봇의 Webhook/Polling, 대기 중인 업데이트, 기존
설정에 영향을 줄 수 있습니다.

### Bridge 설치를 진행하기 전에 필요한 안전 조건

설치 스크립트 또는 별도 배포 절차를 검토하여 아래 조건을 모두 충족해야
합니다.

1.  기존 Telegram Bot Token을 재입력하거나 출력하지 않을 것
2.  `setWebhook`, `deleteWebhook`, `getUpdates`를 호출하지 않을 것
3.  기존 Webhook/Polling 수신 프로세스를 중복 실행하지 않을 것
4.  기존 `.env`, 데이터, 로그, 비밀키를 보존할 것
5.  기존 관리자 인증, PIN, 재전송 방지, 긴급 차단, 권한 제한을 유지할 것
6.  Bridge Queue 암호화 키가 없거나 잘못되면 안전하게 실패할 것
7.  Bridge가 기존 봇의 업데이트 수신을 담당하고 Addon은 Bridge Outbox를
    통해 알림을 전달할 것
8.  예약 기능은 개인 채팅과 승인 절차를 지킬 것

이 조건이 확인되기 전에는 Bridge 설치 명령을 실행하지 마세요. 기존 운영
봇이 아직 설치되지 않은 신규 환경과, 이미 운영 중인 봇을 재사용하는
환경은 설치 절차가 다릅니다.

## 6. Reservation Addon 구성 및 Bridge 모드

패키지의 Addon 설치 디렉터리는 다음과 같습니다.

``` text
reservation-addon-release/
```

확인할 파일:

``` text
reservation-addon-release/
├── install.sh
├── .env.example
├── lib/
└── reservation-addon/
    ├── Dockerfile
    ├── compose.yaml
    └── ...
```

Addon은 별도 API 서비스로 실행됩니다. 패키지 기준 API 포트는 호스트의
`127.0.0.1:8002`에서 컨테이너의 `8000`으로 연결되도록 구성되어 있습니다.
OpenAPI Tools가 이미 사용하는 `8000` 포트와 충돌하지 않도록 한
설정입니다.

### 6.1 환경 파일 준비

Bridge와 Addon 설치 절차를 검토하고 기존 환경을 확인한 다음 진행합니다.
`.env`가 이미 있다면 덮어쓰지 마세요.

신규 설치에서만 예시 파일을 복사합니다.

``` bash
cd "$WORK/HackyHappy/reservation-addon-release"

test ! -e reservation-addon/.env || {
  echo "기존 .env가 있습니다. 덮어쓰지 말고 설정을 검토하세요."
  exit 1
}

cp .env.example reservation-addon/.env
chmod 600 reservation-addon/.env
```

필요한 비밀값과 인증 설정은 `.env.example` 및 해당 릴리스 문서를
기준으로 설정합니다. 실제 비밀값을 이 문서나 셸 명령에 기록하지 마세요.

Bridge 연동 시 주요 모드 설정은 다음 의미를 가집니다.

``` env
RESERVATION_TELEGRAM_ENABLED=true
RESERVATION_TELEGRAM_MODE=bridge
```

Bridge Token은 Bridge와 Addon 양쪽에 동일한 비밀값으로 설정되어야 하며,
충분히 긴 임의의 비밀값을 사용해야 합니다. 실제 토큰은 화면
공유·로그·채팅에 노출하지 마세요.

`RESERVATION_TELEGRAM_USER_SUBJECTS` 및 관리자 Chat ID 관련 값은 실제
Telegram 사용자와 Addon 인증 주체의 매핑을 확인한 후 설정해야 합니다.
임의의 사용자 ID를 넣지 마세요.

### 6.2 Bridge 전용 네트워크 연결

Addon의 Bridge 연동에는 기존 Telegram Bridge 컨테이너가 연결된 Docker
네트워크가 필요합니다.

패키지에 포함된 네트워크 override 예시는 다음 구조입니다.

``` yaml
services:
  api:
    networks:
      reservation-addon: {}
      bridge-shared:
        aliases:
          - reservation-addon

networks:
  bridge-shared:
    external: true
    name: ${RESERVATION_BRIDGE_NETWORK:?Set the existing Telegram Bridge Docker network name}
```

`RESERVATION_BRIDGE_NETWORK`에는 실제 Bridge 컨테이너가 연결된 네트워크
이름을 사용합니다. 네트워크 이름을 추측하지 마세요.

기본 `install.sh`만 실행하면 Bridge 공유 네트워크 override가 자동
적용된다고 가정하면 안 됩니다. 실제 Compose 파일과 override 적용 방식을
먼저 확인해야 합니다.

### 6.3 Addon 실행

다음 명령은 **환경 파일, Bridge 공유 네트워크, 승인된 Compose 구성을
검토한 뒤에만** 실행합니다.

``` bash
cd "$WORK/HackyHappy/reservation-addon-release"

bash -n install.sh
```

위 명령은 셸 문법만 검사하며 설치하지 않습니다.

실제 설치는 최종 검토된 Compose 구성과 환경 파일을 사용해야 합니다. 현재
패키지의 `install.sh` 단독 실행이 Bridge 공유 네트워크까지 구성하는 것은
아니므로, Bridge 연동 설정을 확인하지 않은 상태에서 실행하지 마세요.

## 7. 설치 후 검증 체크리스트

설치가 완료된 뒤 다음 항목을 각각 확인합니다.

### 기본 서비스

-   [ ] OpenWebUI 정상 응답
-   [ ] Browser Agent 정상 응답
-   [ ] Telegram Bridge 컨테이너 정상 실행
-   [ ] Reservation Addon API 정상 응답
-   [ ] Addon과 Bridge가 올바른 Docker 네트워크로 연결됨

### Telegram 기능

-   [ ] 기존 봇 하나만 사용
-   [ ] 기존 Webhook 또는 Polling 유지
-   [ ] 일반 AI 대화 정상 작동
-   [ ] 기존 관리자 인증 및 PIN 정상 작동
-   [ ] `/remind`, `/reminders`, `/cancel` 기존 기능 유지
-   [ ] `/reserve` 예약 요청 처리
-   [ ] `/reserve_status` 예약 상태 조회
-   [ ] `/reserve_list` 예약 목록 조회
-   [ ] `/reserve_cancel` 취소 요청 처리
-   [ ] 다른 사용자의 예약 정보에 접근할 수 없음
-   [ ] 중복 업데이트·중복 요청이 안전하게 처리됨

### 안전성

-   [ ] 승인 전 외부 예약 실행이 발생하지 않음
-   [ ] 승인 전 전화·결제·열차표 발권이 발생하지 않음
-   [ ] Bridge Token 불일치 시 요청 거부
-   [ ] Queue 암호화 설정 오류 시 안전하게 실패
-   [ ] 재시작 후 설정과 데이터 유지
-   [ ] 로그에 토큰·API 키·개인정보가 노출되지 않음

## 8. 설치 완료 판정 기준

다음 세 가지를 구분해 기록합니다.

-   **소스 검사 완료:** 파일 구성, Python/Bash 문법, YAML, 체크섬 등의
    정적 검사 통과
-   **서비스 설치 완료:** Docker Compose 서비스가 실제 VPS에서 정상 실행
-   **통합 검증 완료:** 기존 Telegram 봇, AI 대화, 관리자 인증, 예약
    요청·취소·알림을 실제로 확인

소스 검사만 통과한 상태를 실제 설치 성공 또는 통합 검증 완료라고
표시하지 않습니다.

## 9. 문제 발생 시 중단 원칙

다음 상황에서는 추가 설치나 재시작을 진행하지 말고 현재 상태와 로그를
먼저 확인합니다.

-   기존 Telegram 봇이 응답하지 않음
-   Webhook/Polling 설정이 예상과 달라짐
-   Telegram 업데이트가 중복 수신됨
-   Bridge 또는 Addon이 재시작을 반복함
-   Docker 네트워크 연결 오류가 발생함
-   인증 실패 또는 Queue 복호화 오류가 발생함

진단 자료를 공유할 때 `.env`, Bot Token, Bridge Token, API Key, PIN,
사용자 개인정보는 반드시 제외합니다.

------------------------------------------------------------------------

**현재 권장 순서:** 기본 HackyHappy와 Browser Agent 상태 확인 → 기존
Telegram Bridge의 실제 운영 방식 확인 → 기존 봇 설정을 보존하는 안전한
Bridge 배포 절차 확정 → Reservation Addon Bridge 모드 설정 → 통합 검증.

이 문서는 설치 순서를 정리한 안내서이며, 실제 VPS 설치 완료를 증명하는
문서는 아닙니다.
