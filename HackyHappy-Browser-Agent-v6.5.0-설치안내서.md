# HackyHappy Browser Agent v6.5.0 설치 안내서

-   대상 패키지: `HackyHappy-Browser-Agent-v6.5.0.zip`
-   설치 방식: HackyHappy 본체 설치 후 최초 설치 또는 기존 Browser Agent
    업그레이드
-   작성 기준: 패키지 내부 `README-KO.md`,
    `install-browser-agent-v6.5.0.sh`,
    `upgrade-browser-agent-v6.5.0.sh`, `verify-package.sh`

------------------------------------------------------------------------

## 1. 설치 개요

이 패키지는 기존 Browser Agent를 별도로 설치하지 않은 상태에서도 Browser
Agent를 최초 설치할 수 있으며, 기존 `browser-agent` 서비스가 감지되면
업그레이드 경로로 전환합니다.

설치 스크립트는 다음 환경을 전제로 합니다.

-   HackyHappy 본체 설치가 완료되어 있어야 합니다.
-   본체 설치 디렉터리에 `docker-compose.yml`과 `.env`가 있어야 합니다.
-   Docker 및 Docker Compose 플러그인을 사용할 수 있어야 합니다.
-   Compose 구성에 `open-webui` 서비스가 있어야 합니다.
-   기본 본체 경로는 `~/HackyHappy-OpenWebUI`입니다.

> **중요:** 실제 본체 설치 경로가 기본 경로와 다르면 명령에 `OWUI_DIR`
> 환경변수를 지정해야 합니다. 설치 경로를 확인하지 않고 기본 경로로
> 실행하지 마세요.

## 2. 패키지 업로드

Windows에서 `HackyHappy-Browser-Agent-v6.5.0.zip`을 VPS의 사용자 홈
디렉터리(`/home/ikjepak72/`)에 업로드합니다.

SSH로 VPS에 접속한 뒤 압축을 풉니다.

``` bash
cd "$HOME" || exit 1
unzip -o HackyHappy-Browser-Agent-v6.5.0.zip
cd "$HOME/HackyHappy-Browser-Agent-v6.5.0" || exit 1
```

압축 해제 후 주요 파일은 다음과 같습니다.

``` text
HackyHappy-Browser-Agent-v6.5.0/
├── browser-agent/
│   ├── agent_server.py
│   ├── openwebui_tool.py
│   ├── Dockerfile
│   ├── entrypoint.sh
│   └── multi_agent/
├── install-browser-agent-v6.5.0.sh
├── upgrade-browser-agent-v6.5.0.sh
├── verify-package.sh
├── README-KO.md
└── CHANGELOG.md
```

## 3. HackyHappy 본체 설치 경로 확인

먼저 본체 디렉터리를 확인합니다.

``` bash
echo "===== 기본 경로 확인 ====="
ls -ld "$HOME/HackyHappy-OpenWebUI" 2>/dev/null || true

echo
echo "===== 홈 디렉터리의 후보 설치 폴더 ====="
find "$HOME" -maxdepth 3 -type f -name docker-compose.yml -print 2>/dev/null
```

이 안내서의 이후 명령에서는 실제 본체 경로를 `OWUI_DIR`에 지정합니다.

예를 들어 본체가 `~/HackyHappy-OpenWebUI`에 설치되어 있다면:

``` bash
export OWUI_DIR="$HOME/HackyHappy-OpenWebUI"
```

본체가 `~/HackyHappy`에 설치되어 있다면:

``` bash
export OWUI_DIR="$HOME/HackyHappy"
```

위 경로는 예시입니다. 실제 `docker-compose.yml`과 `.env`가 있는
디렉터리를 사용하세요.

필수 파일을 확인합니다.

``` bash
test -f "$OWUI_DIR/docker-compose.yml" || {
  echo "오류: docker-compose.yml을 찾을 수 없습니다."
  exit 1
}

test -f "$OWUI_DIR/.env" || {
  echo "오류: .env를 찾을 수 없습니다."
  exit 1
}

docker compose version
```

## 4. 패키지 정적 검사

``` bash
cd "$HOME/HackyHappy-Browser-Agent-v6.5.0" || exit 1
bash verify-package.sh
```

검사에서 오류가 나오면 실제 설치를 진행하지 말고 결과를 확인합니다.

## 5. 최초 설치 사전 점검

반드시 본체 경로를 지정한 상태에서 사전 점검을 실행합니다.

``` bash
cd "$HOME/HackyHappy-Browser-Agent-v6.5.0" || exit 1
OWUI_DIR="$OWUI_DIR" bash install-browser-agent-v6.5.0.sh --dry-run
```

사전 점검은 설치 대상과 Compose 구성을 확인합니다. `--dry-run`
단계에서는 Browser Agent 파일, `.env`, Compose 파일 또는 컨테이너를
변경하지 않습니다.

사전 점검에서 본체 경로, Compose 구성, `open-webui` 서비스 관련 오류가
나오면 설치를 중단하고 먼저 본체 설치 상태를 확인합니다.

## 6. 최초 설치 실행

사전 점검이 정상 통과한 경우에만 실행합니다.

``` bash
cd "$HOME/HackyHappy-Browser-Agent-v6.5.0" || exit 1
OWUI_DIR="$OWUI_DIR" bash install-browser-agent-v6.5.0.sh
```

최초 설치 시 스크립트가 수행하는 작업:

1.  Browser Agent 소스 파일을 본체 디렉터리의 `browser-agent/`에
    설치합니다.
2.  `docker-compose.browser-agent.yml` 전용 Compose overlay를
    생성합니다.
3.  `.env`의 기존 `COMPOSE_FILE` 계층을 보존하면서 Browser Agent
    overlay를 추가합니다.
4.  `BROWSER_AGENT_API_KEY`, `BROWSER_INTERNAL_TOKEN`이 없을 때만
    생성합니다.
5.  Python AST 및 통합 Compose 구성을 검사합니다.
6.  `browser-agent` 이미지만 빌드합니다.
7.  `docker compose up -d --no-deps browser-agent`로 Browser Agent만
    시작합니다.
8.  최대 180초 동안 Browser Agent 헬스 엔드포인트를 확인합니다.

기존 API 키가 있으면 새 값으로 덮어쓰지 않습니다. `.env`는 권한
`0600`으로 설정됩니다.

## 7. 기존 Browser Agent가 설치된 경우

설치 스크립트가 Compose 구성에서 `browser-agent` 서비스를 발견하면
업그레이드 경로로 전환합니다.

업그레이드 사전 점검:

``` bash
cd "$HOME/HackyHappy-Browser-Agent-v6.5.0" || exit 1
OWUI_DIR="$OWUI_DIR" bash install-browser-agent-v6.5.0.sh --dry-run
```

사전 점검이 통과하면:

``` bash
OWUI_DIR="$OWUI_DIR" bash install-browser-agent-v6.5.0.sh
```

현재 패키지의 업그레이드 경로는 `browser-agent` 서비스 정의가 본체의
기본 `docker-compose.yml` 안에 있는 구성을 대상으로 합니다. 서비스
정의가 별도 Compose 파일에 있으면 스크립트가 자동 변경하지 않고
중단하므로, 그 경우에는 Compose 구성을 별도로 확인해야 합니다.

## 8. 설치 결과 확인

설치 후 다음 명령으로 서비스 상태를 확인합니다.

``` bash
cd "$OWUI_DIR" || exit 1

echo "===== Browser Agent 컨테이너 ====="
docker compose ps browser-agent

echo
echo "===== Browser Agent 헬스 확인 ====="
docker compose exec -T browser-agent python3 - <<'PY'
import urllib.request
url = "http://127.0.0.1:8001/health"
with urllib.request.urlopen(url, timeout=5) as response:
    print("HTTP", response.status)
    print(response.read().decode("utf-8", errors="replace"))
PY
```

호스트 포트는 Compose overlay에서 `127.0.0.1:8001`로 바인딩됩니다.
따라서 외부 인터넷에서 `8001` 포트로 직접 접속하는 구성이 아닙니다.

## 9. OpenWebUI Tool 등록 및 Valve 설정

Browser Agent 컨테이너 설치와 OpenWebUI Tool 등록은 별도 작업입니다.

1.  OpenWebUI 관리자 계정으로 접속합니다.
2.  **워크스페이스 → 도구**로 이동합니다.
3.  새 Tool을 등록하거나 기존 Browser Agent Tool을 엽니다.
4.  패키지의 `browser-agent/openwebui_tool.py` 전체 내용을 Tool 코드에
    반영하고 저장합니다.
5.  Valve 설정에서 다음 값을 지정합니다.

  -----------------------------------------------------------------------
  Valve 항목                          설정값
  ----------------------------------- -----------------------------------
  `BROWSER_AGENT_URL`                 `http://browser-agent:8001`

  `BROWSER_AGENT_API_KEY`             본체 디렉터리 `.env`에 저장된
                                      `BROWSER_AGENT_API_KEY` 값

  `OPENWEBUI_API_KEY`                 캘린더 및 일부 OpenWebUI API 기능을
                                      사용할 때 사용하는 OpenWebUI API 키
  -----------------------------------------------------------------------

API 키를 채팅이나 일반 터미널 출력에 붙여넣지 마세요. OpenWebUI의 해당
Tool Valve 입력란에 안전하게 설정합니다.

## 10. LLM 및 검색 기능 설정

Multi-Agent 기능은 LLM 제공자 키가 필요합니다. 패키지 README는 `.env`의
`GROQ_API_KEY` 또는 다른 지원 LLM 제공자 키를 전제로 설명합니다.

네이버 Search API 기능을 사용하려면 다음 환경변수도 설정해야 합니다.

-   `NAVER_CLIENT_ID`
-   `NAVER_CLIENT_SECRET`

키가 설정되지 않은 경우 해당 외부 제공자 기능은 정상 동작하지 않을 수
있습니다. Browser Agent 기본 헬스 확인과 Multi-Agent/외부 검색 기능의
정상 동작은 별도로 검증해야 합니다.

## 11. 백업 및 변경 범위

설치 백업 기본 위치:

``` text
~/.local/share/hackyhappy-backups/
```

최초 설치 시 스크립트가 백업하는 항목은 기존 `.env`, 기존 Browser Agent
overlay, 기존 Browser Agent 코드(존재하는 경우)입니다.

패키지 문서가 명시한 주요 변경 범위:

-   Browser Agent 소스 디렉터리
-   `docker-compose.browser-agent.yml`
-   `.env`의 Browser Agent 키 및 `COMPOSE_FILE` 항목
-   Browser Agent 컨테이너 및 이미지

이 설치 단계에서 변경하지 않도록 설계된 항목:

-   본체 원본 `docker-compose.yml`
-   OpenWebUI DB 및 OpenWebUI 컨테이너
-   Telegram 봇 토큰, Webhook, Polling 설정
-   Twilio 설정
-   Reservation Addon API, DB, 승인 데이터

설치 중 오류가 발생하면 스크립트가 백업을 보존하고 복구를 시도합니다.
오류 발생 후에는 로그와 백업 경로를 확인하고, 상태를 확인하기 전 임의로
Docker 전체 초기화나 볼륨 삭제를 하지 마세요.

## 12. 리소스 설정

패키지 README 기준 기본 Compose 제한은 다음과 같습니다.

-   CPU: 2.5
-   메모리: 4 GB
-   Shared Memory: 1 GB

VPS 자원에 맞게 `docker-compose.browser-agent.yml`의 제한을 조정할 수
있습니다. 변경 전 해당 파일을 별도 백업하세요.

## 13. 검증 범위 및 주의사항

패키지 제작 시 수행한 검사는 Python AST, Bash 구문 및 패키지 내부 정적
검사입니다.

다음 항목은 실제 VPS에서 설치한 뒤 별도로 확인해야 합니다.

-   실제 Docker 이미지 빌드 성공 여부
-   Browser Agent 서버 실행 및 헬스 상태
-   Playwright/브라우저 작업
-   네이버 검색 API 호출
-   Multi-Agent LLM 호출
-   OpenWebUI Tool 호출 및 Valve 인증
-   사용자별 메모리 분리 동작

정적 검사 통과를 실제 VPS 런타임 검증 완료로 간주하지 않습니다.

------------------------------------------------------------------------

## 권장 설치 순서

1.  HackyHappy 본체 설치 및 상태 확인
2.  Browser Agent v6.5.0 ZIP 업로드
3.  패키지 검사 및 `--dry-run`
4.  Browser Agent 최초 설치 또는 업그레이드
5.  OpenWebUI Tool 코드 등록 및 Valve 설정
6.  Browser Agent 헬스 확인 및 브라우저 테스트
7.  Telegram 및 Reservation Addon 설치/연동
8.  전체 시스템 통합 테스트
