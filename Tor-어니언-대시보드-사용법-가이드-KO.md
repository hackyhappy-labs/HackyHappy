# HackyHappy Labs — Tor 어니언 보안관제 대시보드 사용법 가이드

> 대상: HackyHappy Labs 플랫폼 운영자(관리자)
> 범위: 보안관제 대시보드를 **Tor 어니언(.onion)** 주소로 켜고, **Tor 브라우저**로 접속해 사용하는 전체 절차와 문제 해결
> 최종 업데이트: 2026-12-24

---

## 0. 한눈에 보기 (요약)

| 단계 | 할 일 | 수단 |
|---|---|---|
| 1 | 어니언 서빙 **ON** | OpenWebUI 채팅 "어니언 켜줘" 또는 도구 밸브 `onion_enabled` 체크 |
| 2 | **.onion 주소** 확인 | 채팅 "어니언 상태" 또는 서버에서 `cat ~/HackyHappy-OpenWebUI/onion-share/hostname` |
| 3 | **토큰** 확인 | 서버에서 `grep '^SECURITY_DASHBOARD_TOKEN=' ~/HackyHappy-OpenWebUI/.env` |
| 4 | **Tor 브라우저**로 접속 | `http://<주소>.onion/security/dashboard?token=<토큰>` |
| 5 | 사용 후 **OFF** | 채팅 "어니언 꺼줘" (권장) |

접속 URL 형식:
```
http://<32자+>.onion/security/dashboard?token=<토큰>
```

> ✅ 현재 빌드: 어니언에서도 **토큰이 있으면 조회·다운로드·업로드·삭제·정리 모두 가능**합니다(`SECURITY_DASHBOARD_ONION_WRITE=1` 기본). **토큰 없이** 공유 폴더만 보고 올리는 공개 페이지 `http://<주소>.onion/shared` 도 있습니다 — **7장**.

---

## 1. 개념 — 이게 뭔가

보안관제 대시보드는 서버의 보안 이벤트(Docker·SSH·Nginx·CrowdSec 탐지)를 사람이 보는 **웹 페이지**입니다. 이벤트 조회·등급별 집계·검색, 기록 **정리/삭제**, **파일 업로드(미디어 관리)** 를 제공합니다.

이 대시보드는 두 가지 방법으로 접근합니다.

- **로컬 접근(기본):** `http://127.0.0.1:8000/security/dashboard?token=<토큰>` — `openapi-tools`가 `127.0.0.1`에만 바인딩되어 외부에서는 못 봅니다. 원격이면 SSH 터널(`ssh -L 8000:127.0.0.1:8000 <서버>`)을 권장. (현재 빌드는 어니언에서도 토큰이 있으면 업로드·삭제가 됩니다. 로컬 전용 접속은 **6장**.)
- **Tor 어니언 접근(선택, 이 문서 주제):** 전용 `security-dashboard`·`tor-dashboard` 컨테이너를 통해 **.onion 주소**로 접근. 포트 개방·공개 도메인 없이, Tor 네트워크로만 도달합니다.

> 🔐 **왜 Tor인가:** 공인 IP·도메인·포트포워딩 없이, 추적이 어려운 경로로 관리자만 접근하게 하려는 용도입니다. 어니언으로 **노출되는 표면은 토큰으로 잠긴 대시보드 하나뿐**이며, `openapi-tools`(8000) 전체는 노출되지 않습니다.

---

## 2. 사전 준비물

1. **Tor 브라우저** — 일반 브라우저(크롬/엣지/사파리)는 `.onion`을 열 수 없습니다. [torproject.org](https://www.torproject.org/download/)에서 설치.
2. **어니언이 설치·구성되어 있어야 함** — 설치 끝에 자동 생성됩니다. 안 되어 있으면 서버에서:
   ```bash
   cd ~/HackyHappy-OpenWebUI && ./enable-onion-dashboard.sh
   ```
3. **대시보드 토큰**(`SECURITY_DASHBOARD_TOKEN`) — 아래 4장 참조.
4. (채팅으로 켜고 끌 경우) OpenWebUI 도구 **`보안관제 어니언 대시보드`(`security_dashboard_onion`)** 가 모델에 활성화되어 있어야 함.

---

## 3. 어니언 서빙 켜기 (기본은 OFF)

보안을 위해 **서빙은 설치 직후 기본 OFF**입니다(온라인 즉시 노출 방지). 접속하려면 먼저 켜야 합니다.

### 방법 A — OpenWebUI 채팅 (권장)

채팅에 다음과 같이 입력:

- 켜기: **"어니언 켜줘"**
- 상태/주소 확인: **"어니언 상태"** 또는 **"어니언 주소 알려줘"**
- 끄기: **"어니언 꺼줘"**

정상이면 이런 식으로 반환됩니다:
```
🧅 보안관제 대시보드 어니언 주소:
xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx.onion
서빙 상태: 켜짐(ON)
(Tor 브라우저 + 대시보드 토큰 필요)
```

### 방법 B — 도구 밸브 직접

**Workspace → Tools → "보안관제 어니언 대시보드" → ⚙️ Valves → `onion_enabled` 체크 → 저장.**

> 참고: OpenWebUI 도구는 Docker 소켓이 없는 컨테이너에서 돌아, 밸브는 "서빙 허용/차단"(soft on/off)만 합니다. 컨테이너 자체를 완전히 내리려면 서버에서:
> ```bash
> cd ~/HackyHappy-OpenWebUI && docker compose stop tor-dashboard security-dashboard
> ```

---

## 4. 토큰 찾기

대시보드는 **토큰 없이는 접근이 거부**됩니다(fail-closed). 토큰은 `.env`에 있습니다.

```bash
grep '^SECURITY_DASHBOARD_TOKEN=' ~/HackyHappy-OpenWebUI/.env
```

출력 예:
```
SECURITY_DASHBOARD_TOKEN=3f9a1c... (48자리 16진수)
```

- **`=` 뒤의 값**이 토큰입니다.
- 이 값은 설치 시 **`openssl rand -hex 24`** 로 자동 생성된 **48자리(16진수) 랜덤 값**이며, 한번 생성되면 `.env`에 저장되어 **고정**입니다(재기동해도 유지).

> ⚠️ 토큰 값 자체는 공개 저장소·채팅·스크린샷에 올리지 마세요. 이 문서에는 **찾는 명령만** 두고, 값은 각자 서버에서 확인합니다.

---

## 5. Tor 브라우저로 접속

1. **Tor 브라우저**를 열고 "Connect"로 Tor 네트워크에 연결합니다.
2. 주소창에 다음 형식으로 입력:
   ```
   http://<어니언주소>.onion/security/dashboard?token=<토큰>
   ```
   예(값은 본인 것으로):
   ```
   http://xxxxxxxx...xxxx.onion/security/dashboard?token=3f9a1c...
   ```
3. 대시보드가 열리면 **조회·다운로드**는 물론, 토큰이 있으면 **업로드·삭제·이벤트 정리**까지 가능합니다.

> ✅ **현재 빌드는 어니언에서도 토큰이 있으면 쓰기(업로드·삭제·정리)가 허용**됩니다(`SECURITY_DASHBOARD_ONION_WRITE=1` 기본). 다시 읽기 전용으로 바꾸려면 `.env`에서 `SECURITY_DASHBOARD_ONION_WRITE=0` 으로 두고 재기동하세요. 토큰 없이 공유만 하려면 공개 `/shared` 페이지(7장).

> 💡 `http://`가 맞습니다(어니언은 Tor가 종단간 암호화하므로 `https` 인증서가 필요 없음). 첫 접속은 Tor 특성상 몇 초 느릴 수 있습니다.

---

## 6. 로컬 PC에서 관리자 대시보드 사용 (SSH 터널)

VPS에는 화면(브라우저)이 없고 로컬 대시보드(`openapi-tools`, `127.0.0.1:8000`)는 외부에 열려 있지 않으므로, **SSH 터널**로 그 포트를 내 PC로 가져와 **내 일반 브라우저**에서 엽니다. (쓰기 작업은 로컬·어니언 양쪽에서 토큰이 있으면 됩니다.)

### 6-1. (VPS) 토큰 확인
```bash
grep '^SECURITY_DASHBOARD_TOKEN=' ~/HackyHappy-OpenWebUI/.env
```
→ `=` 뒤 값이 토큰입니다. (채팅·공개 저장소에 올리지 마세요)

### 6-2. (내 PC) SSH 터널 열기
Windows PowerShell 또는 macOS/Linux 터미널에서:
```bash
ssh -L 8000:127.0.0.1:8000 <사용자>@<서버IP>
# 예: ssh -L 8000:127.0.0.1:8000 ikjepak72@203.0.113.10
```
- 비밀번호 입력 후 **이 창을 열어둔 채로** 둡니다(창을 닫으면 터널도 닫힘).
- 의미: 내 PC의 `localhost:8000` → VPS의 `127.0.0.1:8000` 로, **SSH 암호화 연결 안에서만** 연결됩니다(공개 포트 개방 아님).

### 6-3. (내 PC) 브라우저에서 열기 — 일반 브라우저 OK
주소창에:
```
http://127.0.0.1:8000/security/dashboard?token=<6-1의 토큰>
```
→ **관리자 대시보드**가 열립니다. 여기서는 **조회·다운로드는 물론 업로드·삭제·이벤트 정리까지 전부** 됩니다. (크롬/엣지/사파리 등 아무 브라우저나 — 토르 브라우저 아님)

### 6-4. 끝나면
터널을 연 **SSH 창을 닫으면** 접속이 닫힙니다.

### 접근 방식 비교
| 접근 | 여는 법 | 조회·다운로드 | 업로드·삭제·정리 |
|---|---|---|---|
| **어니언(외부, 토큰)** | 토르 브라우저 `.onion/security/dashboard?token=` | ✅ | ✅ (토큰 필요) |
| **공유 페이지(토큰 없이)** | 토르 브라우저 `.onion/shared` | ✅ | ⬆️ 업로드만(삭제 없음) |
| **로컬 관리자** | SSH 터널 → 일반 브라우저 `127.0.0.1:8000` | ✅ | ✅ |

> 💡 요약: 어니언+토큰이면 밖에서도 관리(업로드·삭제) 가능. 토큰 없이 보여주고 받기만 할 땐 `/shared`. 로컬 관리자는 SSH 터널.

---

## 7. 미디어 폴더 — 로컬 PC에서 업로드·보기 (scp)

대시보드의 "미디어 관리"가 다루는 실제 파일은 VPS 호스트의 **`~/HackyHappy-ai-share/`** 폴더에 있습니다. (대시보드 업로드본은 그 아래 **`dashboard-uploads/`**)

| 용도 | 호스트 경로(VPS) | 컨테이너 내부 경로 |
|---|---|---|
| 미디어 루트 | `~/HackyHappy-ai-share/` | `/app/media/` |
| 대시보드 업로드본 | `~/HackyHappy-ai-share/dashboard-uploads/` | `/app/media/dashboard-uploads/` |
| 🧅 어니언 공유(읽기전용) | `~/HackyHappy-ai-share/shared/` | `/app/media/shared/` |

> **올리는 방법** — ① 대시보드 업로드 버튼(어니언/로컬, 토큰 필요) → `dashboard-uploads/`, ② 공개 `/shared` 페이지(토큰 없이) → `shared/`, ③ 아래 `scp`로 폴더에 직접.

### 7-1. (내 PC → VPS) 파일 업로드
**Windows PowerShell:**
```powershell
# 파일 하나
scp "C:\Users\나\Downloads\사진.jpg" <사용자>@<서버IP>:~/HackyHappy-ai-share/dashboard-uploads/
# 폴더 통째로
scp -r "C:\Users\나\Downloads\미디어폴더" <사용자>@<서버IP>:~/HackyHappy-ai-share/
```
**macOS / Linux 터미널:**
```bash
scp ~/Downloads/사진.jpg <사용자>@<서버IP>:~/HackyHappy-ai-share/dashboard-uploads/
scp -r ~/Downloads/미디어폴더 <사용자>@<서버IP>:~/HackyHappy-ai-share/
```
예: `<사용자>@<서버IP>` = `ikjepak72@203.0.113.10`

### 7-2. (VPS → 내 PC) 목록 보기 / 내려받기
```bash
# 목록만 보기 (내 PC에서 실행)
ssh <사용자>@<서버IP> "ls -lh ~/HackyHappy-ai-share/dashboard-uploads/"

# 파일 하나 내려받기 (현재 폴더로)
scp <사용자>@<서버IP>:~/HackyHappy-ai-share/dashboard-uploads/사진.jpg .

# 폴더 통째로 내려받기
scp -r <사용자>@<서버IP>:~/HackyHappy-ai-share ./HackyHappy-ai-share
```
Windows PowerShell도 명령 형식은 동일합니다(로컬 경로만 `.` 또는 `C:\...`).

### 7-3. 어느 폴더가 어디서 보이나 (중요)

| 폴더 | 로컬 관리자 대시보드 | 어니언(Tor·외부) |
|---|---|---|
| `dashboard-uploads/` | ✅ 조회·다운로드·업로드·삭제 | ✅ 토큰 있으면 조회·다운로드·업로드·삭제 |
| `shared/` | ✅ 조회·다운로드 | ✅ 대시보드(토큰) 조회·다운로드 + 공개 `/shared`(토큰 없이) 조회·업로드 |

**토큰 없이** 외부에 보여주고 파일도 받고 싶으면 `shared/` + 공개 `/shared` 페이지를, 토큰으로 전체 관리하려면 어니언 대시보드를 쓰세요.

### 7-4. 🧅 공유 폴더 `/shared` — 토큰 없이 외부에서 보기·올리기

`shared/` 는 **토큰 없는 공개 페이지** `http://<주소>.onion/shared` 로 열립니다. 여기서는 **조회·다운로드 + 업로드**가 됩니다(삭제는 없음). 대시보드 안의 **"🧅 공유 보기 전용 폴더"** 패널에도 같은 파일이 표시됩니다.

**공유 폴더 주소(전체 URL) 바로 뽑기 (VPS에서):**
```bash
echo "http://$(cat ~/HackyHappy-OpenWebUI/onion-share/hostname)/shared"
```
→ 출력된 주소를 Tor 브라우저에 붙여넣으면 됩니다. (어니언 서빙 ON 상태여야 함)

**사용법**
1. **올리기**: 공개 `/shared` 페이지의 "파일 업로드" 버튼(토큰 없이), 또는 `scp <파일> <사용자>@<서버IP>:~/HackyHappy-ai-share/shared/`, 또는 VPS에서 직접 복사.
2. **보기/받기**: 위 주소를 Tor 브라우저로 열고 파일명 클릭 → 다운로드.
3. **로컬로 보기**: SSH 터널(6장) → `http://127.0.0.1:8000/shared`.
4. **폴더 이름 변경**(선택): `.env` 에 `SECURITY_DASHBOARD_VIEW_DIR=원하는이름` 추가 후 `cd ~/HackyHappy-OpenWebUI && docker compose up -d openapi-tools security-dashboard`.

> ⚠️ `/shared` 는 **토큰이 없어** 주소를 아는 사람은 누구나 조회·업로드합니다. 공개해도 되는 파일만 두고, 주소 유출 시 `./rotate-onion.sh` 로 교체하세요.

> 💡 권한 참고: 위 경로들은 설치 사용자(예: `ikjepak72`) 홈 아래라 `scp`가 바로 됩니다. 혹시 컨테이너가 파일을 못 읽으면 VPS에서 한 번: `chmod -R a+r ~/HackyHappy-ai-share`

---

## 8. 끄기 / 주소 교체

- **끄기(권장, 사용 후):** 채팅 "어니언 꺼줘" 또는 밸브 `onion_enabled` 해제. 이러면 어니언 접속은 `503`으로 차단됩니다.
- **새 랜덤 주소로 교체:**
  ```bash
  cd ~/HackyHappy-OpenWebUI && ./rotate-onion.sh
  ```
  교체하면 **기존 `.onion` 주소는 즉시 무효**가 됩니다.
- **토큰 교체:** `.env`의 `SECURITY_DASHBOARD_TOKEN=` 값을 새 값(`openssl rand -hex 24`)으로 바꾼 뒤:
  ```bash
  cd ~/HackyHappy-OpenWebUI && docker compose up -d security-dashboard openapi-tools
  ```
  기존 토큰이 든 URL은 즉시 무효가 됩니다.

---

## 9. 문제 해결

### 9-1. "어니언 상태"가 `401 Unauthorized`로 뜸

> `어니언 토글 적용 오류: 401 Client Error: Unauthorized for url: http://openapi-tools:8000/security/onion-toggle`

**원인:** 도구 밸브의 `security_api_secret` 이 서버 `.env`의 **`API_SECRET`** 과 다릅니다. (신규 설치는 자동 설정되지만, 구버전에서 업그레이드한 서버는 수동 설정이 필요합니다.)

**해결:**
1. 서버에서 값 확인:
   ```bash
   grep '^API_SECRET=' ~/HackyHappy-OpenWebUI/.env
   ```
2. OpenWebUI에서 그 값을 밸브에 입력:
   **Workspace → Tools → "보안관제 어니언 대시보드" → ⚙️ Valves → `security_api_secret`** 에 붙여넣고 저장.
3. 채팅에서 다시 "어니언 상태".

> `API_SECRET`(밸브에 넣는 내부 인증값)과 `SECURITY_DASHBOARD_TOKEN`(대시보드 접속 토큰)은 **서로 다른 값**입니다. 혼동 주의.
> 값을 맞췄는데도 401이면, 컨테이너가 같은 값을 들고 있는지 확인:
> ```bash
> docker compose exec open-webui printenv API_SECRET
> ```

### 9-2. 접속 화면별 증상

| 증상 | 원인 | 조치 |
|---|---|---|
| `503 Service Unavailable` | 어니언 서빙 OFF | 채팅 "어니언 켜줘" 또는 밸브 `onion_enabled` 체크 |
| `401` / `403` | 토큰 불일치·누락 | URL의 `?token=<값>`이 `.env`의 `SECURITY_DASHBOARD_TOKEN`과 일치하는지 |
| 페이지 안 열림 / 연결 실패 | Tor 미연결 또는 주소 오타 | Tor 브라우저 연결 확인, `.onion` 주소 재확인(`cat onion-share/hostname`) |
| "어니언 서비스가 아직 설정되지 않았습니다" | 어니언 컨테이너 미설치 | 서버에서 `./enable-onion-dashboard.sh` |
| 일반 브라우저에서 안 열림 | `.onion`은 Tor 전용 | **Tor 브라우저**로 열기 |

### 9-3. 삭제·업로드 버튼이 안 보임

- 삭제·업로드는 **토큰 필수**입니다. `.env`에 `SECURITY_DASHBOARD_TOKEN`이 있고 접속 URL에 `?token=`으로 전달됐는지 확인하세요.
- 어니언에서 버튼이 없으면: `.env`의 `SECURITY_DASHBOARD_ONION_WRITE=1` 인지 확인하세요(`0`/미설정이면 어니언은 읽기 전용).

---

## 10. 보안 수칙

- 삭제·업로드·어니언 노출은 모두 **토큰 필수**이며, 프록시 경유 외부 요청은 `403`, 모든 삭제는 **감사 이벤트**로 기록됩니다.
- **토큰이 들어간 전체 URL**은 그 자체로 접속·삭제·업로드 권한이므로, 링크·캡처로 공유하지 마세요.
- 사용하지 않을 때는 **서빙 OFF**가 안전합니다(상시 노출 금지).
- 실제 **방화벽 IP 차단 해제**는 이 대시보드가 아니라 **CrowdSec** 소관입니다:
  ```bash
  sudo cscli decisions delete --ip <IP>
  ```
- 토큰/시크릿이 노출된 정황이 있으면 즉시 **토큰 교체**(8장)와 **주소 교체**(`rotate-onion.sh`)를 하세요.

---

## 11. 빠른 명령 모음 (서버에서)

```bash
# 어니언 주소 확인
cat ~/HackyHappy-OpenWebUI/onion-share/hostname

# 공유 폴더(토큰 없음) 전체 URL 바로 뽑기
echo "http://$(cat ~/HackyHappy-OpenWebUI/onion-share/hostname)/shared"

# 대시보드 토큰 확인 (접속 URL ?token= 에 사용)
grep '^SECURITY_DASHBOARD_TOKEN=' ~/HackyHappy-OpenWebUI/.env

# 도구 밸브용 내부 시크릿 확인 (401 해결 시 security_api_secret 에 입력)
grep '^API_SECRET=' ~/HackyHappy-OpenWebUI/.env

# 어니언 설치/활성화 (미설치 시)
cd ~/HackyHappy-OpenWebUI && ./enable-onion-dashboard.sh

# 새 랜덤 어니언 주소로 교체
cd ~/HackyHappy-OpenWebUI && ./rotate-onion.sh

# 어니언 컨테이너 완전 중지
cd ~/HackyHappy-OpenWebUI && docker compose stop tor-dashboard security-dashboard

# 미디어 폴더에 파일 업로드 (내 PC에서)
scp <파일> <사용자>@<서버IP>:~/HackyHappy-ai-share/dashboard-uploads/

# 미디어 폴더 목록 보기 / 폴더 통째로 내려받기 (내 PC에서)
ssh <사용자>@<서버IP> "ls -lh ~/HackyHappy-ai-share/dashboard-uploads/"
scp -r <사용자>@<서버IP>:~/HackyHappy-ai-share ./HackyHappy-ai-share
```

접속 URL(최종):
```
http://<어니언주소>.onion/security/dashboard?token=<SECURITY_DASHBOARD_TOKEN 값>
```

---

*이 문서의 명령·경로는 설치 폴더가 `~/HackyHappy-OpenWebUI` 임을 전제로 합니다. 더 자세한 어니언 애드온 동작은 번들의 `onion-dashboard/README-ONION-DASHBOARD-KO.md` 를 참조하세요.*
