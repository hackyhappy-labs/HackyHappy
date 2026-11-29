# HackyHappy Reservation Add-on

HackyHappy 본체와 분리된 FastAPI 예약 엔진입니다. 공통 예약 레코드와 유형별 Adapter를 사용하며 기존 HackyHappy 소스, 운영 Twilio/Telegram 시스템, OpenWebUI 설치 및 운영 파일을 수정하지 않습니다. OpenWebUI는 수동 등록하는 add-on tool로 연결하며, Telegram은 기존 봇과 분리된 선택 기능입니다.

## 로컬 실행

```bash
cd reservation-addon
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
alembic upgrade head
uvicorn reservation_addon.app:app --reload
```

관리자 인증은 기존 `RESERVATION_ADMIN_TOKEN`과 `RESERVATION_ADMIN_ID` 설정을 유지합니다. 사용자별 인증에는 `RESERVATION_USER_TOKEN_HASHES`에 `{ "user-id": "sha256(token)" }` JSON 맵을 설정합니다. 원문 사용자 토큰은 저장하지 않으며, 해시 비교로 인증된 사용자 주체를 결정합니다. 토큰은 32자 이상의 무작위 값으로 생성하세요. 기존 `RESERVATION_API_TOKEN`은 `RESERVATION_API_USER_ID`에 연결된 단일 사용자 호환 모드로 남아 있습니다. 이를 여러 사람과 공유하지 마세요. 관리자 판정은 관리자 토큰으로 하고 `X-Admin-Actor`는 인증된 관리자 ID와 일치하는지 확인합니다.

## 공통 엔진 및 Adapter

호텔, 식당, 병원, 코레일(KTX), SRT가 `reservation_id`, `reservation_type`, `provider`, `user_request`, `reservation_details`, 예약 상태, 전화 승인 상태, 증거, 생성·수정 시각을 공유합니다. 기존 `id`, `kind`, `status`, `details`, `phone_approval_status`도 호환 필드로 유지합니다.

각 유형은 별도 Adapter(`HotelAdapter`, `RestaurantAdapter`, `HospitalAdapter`, `KorailReservationAdapter`, `SrtReservationAdapter`)를 사용합니다. 검색, 요청 준비, 결과 처리는 공통 계약을 따릅니다. 업체·병원 검색과 Korail 운행계획 조회는 공식 API 자격증명을 설정한 경우에만 조회용 GET 요청을 합니다. 이는 예약 가용성 확인이나 예약 실행이 아닙니다. SRT는 공개 API가 발매 통계용이고 공식 시간표 파일은 정적 데이터이므로 Mock 검색을 유지합니다.

Provider 제출·변경·취소는 관리자 승인 레코드와 멱등성 키를 사용하며, 예약 실행용 Adapter는 아직 연결되지 않았습니다. 외부 결과나 관리자 입력만으로 확정하지 않고, 서버에서 검증한 증거 파일을 해당 작업에 연결해야 예약 상태가 바뀝니다. KTX 좌석 재고·가용성, Korail 발권, SRT 실시간 시간표·좌석 재고, 호텔·식당 예약 플랫폼, 병원 예약 슬롯은 연결되지 않았습니다.

조회 전용 연동 설정은 모두 선택 사항입니다. Korail은 공공데이터포털 `한국철도공사_열차운행정보`의 운행계획 API URL(전체 HTTPS operation URL)과 `RESERVATION_RAIL_SERVICE_KEY`가 함께 설정되어야 활성화됩니다. 이 API는 여객 열차 운행계획이며 좌석 재고나 발권 API가 아닙니다. 호텔·식당 업체 검색은 Naver 지역 검색 API의 `RESERVATION_NAVER_CLIENT_ID`와 `RESERVATION_NAVER_CLIENT_SECRET`, 병원 디렉터리 검색은 HIRA 병원정보서비스의 `RESERVATION_HIRA_SERVICE_KEY`를 사용합니다. 검색은 후보 정보만 반환하며 업체 번호 검증, 실제 예약 가능 여부, 예약 실행을 의미하지 않습니다. API 키는 환경변수로만 제공하고 로그나 응답에 포함하지 마세요.

## 철도 요청

`rail_request`에는 출발역, 도착역, 날짜, 선택 출발 시각, 인원, 좌석 선호(`any`, `window`, `aisle`, `forward`, `quiet`)를 저장합니다. 코레일 및 SRT Provider는 분리되어 있습니다. Korail 조회 설정 시 공개 운행계획을 조회하지만 데이터 계약상 KTX 전용 필터와 실시간 좌석 재고는 제공하지 않습니다. SRT의 공개 조회 API는 발매 통계이고 공식 운임·시간표 자료는 1회성 XLSX 데이터입니다. 실제 좌석 조회, 발권, 결제, OTP, CAPTCHA, 본인 인증, 취소는 구현하지 않았습니다.

## 확인 및 전화 보안

예약 확정에는 관리자 인증과 실제 증거 파일 바이트의 SHA-256 일치가 필요합니다. 해시 문자열만으로 확정할 수 없습니다. 전화 승인과 예약 상태는 별도입니다. 승인 대상 번호와 통화 계획은 결정 시 스냅샷으로 보존하며 발신 연동은 없습니다. 전화 승인 전에는 발신 상태로 넘어갈 수 없습니다.

취소 완료도 `cancel_requested` 이후 취소 확인 파일의 SHA-256 검증을 거치며, 취소 증거는 확정 증거와 별도로 저장됩니다. 발신 전 승인 철회도 가능합니다.

신규 예약은 인증 주체 ID를 소유자로 저장합니다. 사용자는 본인 예약 목록·상세·상태·승인 결과·이력을 조회하고 초안 예약을 수정하며 확정 예약의 취소를 요청할 수 있습니다. 소유자가 불명확한 기존 예약은 관리자만 조회합니다. 관리자 생성 예약의 소유자는 인증된 관리자 ID입니다.

Twilio 전화 예약은 승인된 호텔·식당·병원 예약만 대상으로 하며, 기본 설정은 Mock 모드입니다. 실제 발신은 기본 비활성화되어 있습니다. 콜백 서명 검증, 설정, API 경로 및 안전 경계는 [`docs/api.md`](docs/api.md)를 참고하세요.

## 채팅 인터페이스

- **OpenWebUI:** 기존 tool/API 경로에 사용자 토큰과 OpenWebUI 사용자-예약 주체 매핑을 적용합니다. OpenWebUI 도구 등록과 User Valves 설정은 관리자가 직접 수행합니다. OpenWebUI 본체나 설치 스크립트는 이 패키지에 포함되지 않습니다. 설정 절차는 [`docs/assistant.md`](docs/assistant.md)를 참고하세요.
- **Telegram:** 별도의 Bot Token과 HTTPS webhook을 사용하는 선택 통합입니다. 사용자 ID는 명시적으로 예약 소유자에 매핑되며, 사용자 확인 후에만 관리자 승인 대기 요청을 생성합니다. 메시지는 영속 outbox를 통해 별도 worker가 전달합니다. 기존 운영 Telegram bot은 사용하거나 변경하지 않습니다. 자세한 내용은 [`docs/telegram.md`](docs/telegram.md)를 참고하세요.

## 배포 및 복구

독립 Docker Compose 배포, Alembic 마이그레이션, 볼륨 백업 및 비파괴 복구 절차는 [`docs/deployment.md`](docs/deployment.md)에 있습니다. `compose.yaml`은 예약 애드온만 실행하며 기존 HackyHappy/OpenWebUI/Telegram/Twilio Compose 프로젝트와 별개입니다. Compose 실행 자체는 실제 VPS 설치 승인이 아닙니다.
