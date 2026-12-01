# HackyHappy Reservation Add-on VPS 설치 안내서 (한국어)

버전: 0.1.0

이 문서는 GitHub에 게시한 `reservation-addon-release` 폴더를 Ubuntu
VPS에 내려받아 별도 서비스로 설치하기 위한 안내서입니다.

> **중요:** 이 절차는 예약 애드온 전용입니다. 기존 HackyHappy/OpenWebUI/
> Twilio/Telegram 컨테이너, 네트워크, 볼륨, 데이터베이스를 임의로
> 삭제하거나 변경하지 마세요. 설치 전에 `install.sh`, `lib/common.sh`,
> `reservation-addon/compose.yaml`을 검토하세요. `.env`를 공개하거나
> GitHub에 올리지 마세요. 실제 전화, 예약, 결제, 발권은 별도 승인과
> 연동 검증 전까지 실행하지 마세요. 이 문서는 VPS 설치 검증 완료를
> 의미하지 않습니다.

## 1. 준비 사항

-   Ubuntu VPS 및 SSH 접속 권한
-   Git
-   Docker Engine 및 Docker Compose 플러그인
-   애드온 전용 설정값(관리자 토큰, 인증 관련 값 등)
-   GitHub 저장소에 게시된
    `reservation-addon/reservation-addon-release/` 폴더

Ubuntu 패키지 목록을 갱신하고 필수 도구를 설치합니다.

``` bash
sudo apt update
sudo apt upgrade -y
sudo apt install -y git curl wget ca-certificates openssl
```

Docker가 아직 설치되지 않았다면 Ubuntu용 Docker 공식 설치 안내에 따라
Docker Engine과 Compose 플러그인을 설치하세요. 기존 운영 Docker 환경이
있다면 Docker를 재설치하거나 초기화하지 마세요.

설치 여부를 확인합니다.

``` bash
docker --version
docker compose version
git --version
```

## 2. GitHub에서 프로젝트 받기

아래 예시는 저장소가 공개되어 있고 기본 브랜치에 파일이 게시되어 있는
경우입니다. 저장소 주소와 브랜치가 다르면 명령을 그에 맞게 바꾸세요.

``` bash
cd "$HOME"
git clone https://github.com/hackyhappy-labs/HackyHappy.git
cd HackyHappy/reservation-addon/reservation-addon-release
```

이미 저장소를 내려받았다면 `git clone`을 반복하지 말고 해당 작업 트리의
`reservation-addon/reservation-addon-release` 폴더로 이동하세요.

폴더 구조를 확인합니다.

``` bash
pwd
ls -la
find . -maxdepth 3 -type f | sort
```

최소한 다음 항목이 있어야 합니다.

-   `install.sh`
-   `lib/common.sh`
-   `.env.example`
-   `reservation-addon/`
-   `reservation-addon/Dockerfile`
-   `reservation-addon/compose.yaml`

## 3. 배포 파일 무결성 확인

패키지의 `SHA256SUMS`가 현재 디렉터리의 파일들을 대상으로 작성된 경우
다음을 실행합니다.

``` bash
sha256sum -c SHA256SUMS
```

`FAILED`가 나오거나 검사 대상 파일이 없으면 설치를 중단하고 올바른 배포
파일을 다시 받으세요. 체크섬 파일이 아카이브 내부 파일이 아닌 다른
경로를 가리키는 경우, 해당 파일이 있는 디렉터리에서 검사해야 합니다.

## 4. 환경설정 파일 만들기

릴리스 폴더의 `.env.example`을 애드온 실행 디렉터리의 `.env`로
복사합니다.

``` bash
cp reservation-addon/.env.example reservation-addon/.env
chmod 600 reservation-addon/.env
```

`.env` 파일이 이미 존재한다면 덮어쓰지 마세요. 기존 설정을 백업하고
필요한 항목만 수동으로 병합하세요.

편집기로 설정을 입력합니다.

``` bash
nano reservation-addon/.env
```

관리자 토큰과 사용자 인증 설정 등 필수 항목을 입력합니다. 값의 이름과
형식은 `reservation-addon/.env.example` 및
`reservation-addon/docs/deployment.md`를 기준으로 하세요. 일반 사용자의
토큰 원문은 `.env`에 저장하지 말고 `RESERVATION_USER_TOKEN_HASHES`에
SHA-256 해시만 설정합니다. `RESERVATION_ADMIN_TOKEN`, 사용자 토큰,
Telegram Bridge 토큰은 서로 다른 용도이므로 재사용하지 마세요.

저장 후 권한을 다시 확인합니다.

``` bash
chmod 600 reservation-addon/.env
ls -l reservation-addon/.env
```

`.env`에 실제 비밀정보가 들어 있으므로 터미널 화면이나 공개 로그에
내용을 출력하지 마세요.

## 5. 설치 스크립트 검토 및 실행

실행 권한을 부여합니다.

``` bash
chmod +x install.sh
```

실행 전 스크립트를 읽어 애드온 전용 리소스만 다루는지 확인합니다.

``` bash
less install.sh
less lib/common.sh
less reservation-addon/compose.yaml
```

특히 다음을 확인하세요.

-   Compose 프로젝트명, 컨테이너명, 네트워크명, 볼륨명이 기존 HackyHappy
    서비스와 겹치지 않는지
-   기존 컨테이너/네트워크/볼륨을 삭제하거나 변경하는 명령이 없는지
-   `docker compose down -v`, 전역 prune, 기존 운영 DB 삭제 등의 명령이
    없는지
-   포트가 기존 서비스와 충돌하지 않는지
-   데이터베이스가 영속 볼륨에 저장되는지

검토가 끝났고 `.env` 설정이 완료된 경우에만 실행합니다.

``` bash
./install.sh
```

설치 스크립트가 오류를 출력하면 같은 명령을 반복 실행하거나 기존 운영
서비스를 중지하지 마세요. 오류 메시지에서 토큰, 비밀번호, API 키 등
비밀정보를 가린 뒤 원인을 확인하세요.

## 6. 설치 후 확인

설치 스크립트가 안내하는 프로젝트명은
`hackyhappy-reservation-addon`이며 서비스는 `migrate`, `api`,
`notification-worker`입니다. API는 호스트의 `127.0.0.1:8000`에서
컨테이너 포트 `8000`으로 연결됩니다. 공개 인터넷에 포트 8000을 직접
노출하지 말고 HTTPS reverse proxy를 별도로 구성하세요.

``` bash
docker compose \
  --project-directory "$PWD/reservation-addon" \
  --project-name hackyhappy-reservation-addon \
  -f "$PWD/reservation-addon/compose.yaml" ps
docker compose \
  --project-directory "$PWD/reservation-addon" \
  --project-name hackyhappy-reservation-addon \
  -f "$PWD/reservation-addon/compose.yaml" \
  logs --tail=100 api migrate notification-worker
```

Compose 전용 네트워크는 `hackyhappy-reservation-addon-net`입니다. 기존
HackyHappy/OpenWebUI 네트워크와 자동 공유하거나 OpenWebUI 컨테이너를
자동 연결하지 않습니다. OpenWebUI는 해당 런타임에서 도달 가능한 HTTPS
reverse proxy 주소를 사용해야 합니다. 다른 컨테이너 네트워크에 직접
연결하려면 별도 검토와 변경 승인이 필요합니다.

상태 확인 시 다음을 확인합니다.

-   예약 애드온 컨테이너가 정상 실행 중인지
-   재시작 반복 또는 오류 로그가 없는지
-   데이터베이스 영속 볼륨이 연결되어 있는지
-   기존 HackyHappy 서비스가 계속 정상 실행 중인지

실제 API 및 연동 동작은 별도의 VPS 검증 단계에서 확인해야 합니다. Mock
응답이나 미연결 Provider는 실제 예약 연동으로 간주하지 마세요.

## 7. 업데이트 및 백업

업데이트 전에는 반드시 백업을 만드세요. 제공된 스크립트의 사용법을 먼저
확인합니다.

``` bash
./backup.sh --help
./update.sh --help
```

위 스크립트가 `--help` 옵션을 지원하지 않는다면 실행하지 말고 파일의
사용법을 읽으세요.

``` bash
less backup.sh
less update.sh
```

백업 및 업데이트는 실제 스크립트가 문서화한 절차와 옵션을 따르세요.
업데이트 전 `.env`와 데이터베이스 백업을 확인하고, 마이그레이션 실패 시
복구 절차를 먼저 확인하세요.

## 8. 제거

제거가 필요할 때는 먼저 스크립트의 동작을 확인합니다.

``` bash
less uninstall.sh
```

애드온 전용 컨테이너와 네트워크만 대상으로 하는지,
데이터베이스/볼륨/백업을 기본 보존하는지 확인하세요. 기존 HackyHappy
리소스나 데이터 삭제가 포함되어 있으면 실행하지 마세요.

## 9. 연동 관련 주의

-   **OpenWebUI:** 도구 등록 및 사용자 매핑은 별도 안내에 따라 관리자가
    수행할 수 있습니다.
-   **Telegram:** 기존 HackyHappy 메인 봇을 재사용하는 Bridge 계약입니다.
    별도 Bot 생성, 애드온 webhook 등록, `setWebhook`, 경쟁 `getUpdates`
    폴링, Telegram API 직접 호출은 하지 않습니다. 기존 Bridge가 private
    예약 메시지와 callback을 `POST /api/v1/integrations/telegram/updates`로
    전달해야 합니다. Bridge 전용 Bearer 인증
    (`RESERVATION_TELEGRAM_BRIDGE_TOKEN`)은 예약 사용자 인증
    (`RESERVATION_USER_TOKEN_HASHES`) 및 관리자 인증
    (`RESERVATION_ADMIN_TOKEN`)과 분리됩니다.
-   **Telegram Outbox:** Bridge는
    `POST /api/v1/integrations/telegram/outbox/claim`으로 전달물을
    가져와 기존 봇으로 전송한 뒤 성공 시 `/ack`, 실패 시 허용된 오류
    코드로 `/fail`을 호출해야 합니다. claim attempt와 90초 lease를
    보존하세요. 메인 Bridge 구현과 실제 relay 검증은 별도 작업이며
    아직 완료된 것으로 간주하지 않습니다.
-   **Telegram 설치 제한:** 애드온 설정명은
    `RESERVATION_TELEGRAM_ENABLED`,
    `RESERVATION_TELEGRAM_BRIDGE_TOKEN`,
    `RESERVATION_TELEGRAM_USER_SUBJECTS`,
    `RESERVATION_TELEGRAM_ADMIN_CHAT_IDS`입니다. 그러나 현재 release
    installer validator는 Telegram 활성화 시 이전 별도 봇/webhook 설정을
    검사합니다. 해당 구형 값을 추가해 우회하지 말고 설치 시 Telegram을
    비활성화 상태로 유지하세요. validator 수정 및 Bridge 실환경 검증 전에는
    Telegram을 활성화하지 마세요.
-   **Twilio:** 실제 전화 기능은 계정 자격증명과 명시적 설정/승인이
    필요합니다. 기본 비활성 또는 Mock 상태를 실제 통화 기능으로 오인하지
    마세요.
-   **Provider:** KTX/SRT, 호텔, 식당, 병원 검색 결과가 실제
    좌석/객실/진료 슬롯 또는 예약 가능성을 보장하지 않습니다. 미연결
    Provider는 실제 예약 연동이 아닙니다.

## 10. 문제 발생 시

1.  추가 설치/업데이트를 중단합니다.
2.  기존 HackyHappy 컨테이너를 임의로 중지하거나 삭제하지 않습니다.
3.  오류 메시지에서 비밀정보를 제거합니다.
4.  `docker compose ps`와 관련 서비스의 마지막 로그를 수집합니다.
5.  `INSTALL.md`, `VPS-INSTALL-KO.md`, `VPS-INSTALL-EN.md`,
    `BACKUP-RESTORE.md` 및 `reservation-addon/docs/telegram.md`를 확인합니다.

이 안내서는 설치 절차를 설명하기 위한 문서입니다. 실제 VPS 설치 및 운영
환경 검증이 완료되었다는 의미는 아닙니다.
