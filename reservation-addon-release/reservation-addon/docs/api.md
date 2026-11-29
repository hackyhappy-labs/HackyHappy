# Reservation Add-on API v1

모든 `/api/v1` 경로는 Bearer 인증이 필요합니다. 단, Twilio 웹훅은 Twilio 서명을, 선택 Telegram 웹훅은 `X-Telegram-Bot-Api-Secret-Token`을 검증합니다. 사용자별 토큰은 `RESERVATION_USER_TOKEN_HASHES` JSON 맵에 주체 ID와 SHA-256 해시로 등록합니다. 원문 사용자 토큰은 DB나 설정에 저장하지 않습니다. 토큰은 32자 이상의 무작위 값으로 만드세요.

```bash
python -c 'import getpass, hashlib; print(hashlib.sha256(getpass.getpass("User token: ").encode()).hexdigest())'
```

예: `RESERVATION_USER_TOKEN_HASHES='{"alice":"<64-character-sha256-hex>"}'`. `X-User-ID` 등 임의 요청 헤더는 신원에 사용하지 않습니다. 기존 `RESERVATION_API_TOKEN`은 `RESERVATION_API_USER_ID`에 묶이는 단일 사용자 호환 모드로 남아 있습니다. 여러 사용자가 공유하지 말고 사용자별 해시로 이전하세요. 관리자 인증은 기존 `RESERVATION_ADMIN_TOKEN` 및 `RESERVATION_ADMIN_ID` 설정을 유지합니다.

AI/OpenWebUI 전용 API는 숨겨진 OpenWebUI user context에서 전달한 ID도 검사합니다. `RESERVATION_OPENWEBUI_USER_SUBJECTS`는 `{"<OpenWebUI-user-id>":"<reservation-subject>"}` 매핑이며, Bearer 토큰으로 인증된 주체와 매핑 대상이 일치해야 합니다. 이 매핑은 일대일이어야 하며 비어 있거나 중복된 주체 매핑은 거부됩니다. 해당 헤더만으로 인증되지는 않습니다.

일반 사용자는 본인 소유 예약만 조회·수정·취소 요청할 수 있고 관리자는 전체 예약을 조회·수정합니다. 소유자가 불명확한 기존 예약은 사용자에게 404, 관리자에게만 조회됩니다. 일반 사용자 응답에는 내부 `owner_id`, 내부 승인 정보, 증거 메타데이터가 포함되지 않습니다. 전화번호부, 통화 계획 작성·결정, 관리자 상태 변경, 증거 조회/업로드 및 전체 목록은 관리자 전용입니다.

소유자 이력에서는 내부 메모와 증거 해시를 숨깁니다. 본인 예약의 상태 변경, 수정, 승인 결과만 표시합니다.

## 공통 예약

`POST /api/v1/reservations`는 다음 공통 필드를 생성합니다.

```json
{
  "reservation_type": "rail_srt",
  "provider": "srt",
  "user_request": "아침 시간 부산행 좌석",
  "rail_request": {
    "origin": "수서",
    "destination": "부산",
    "travel_date": "2027-03-08",
    "departure_time": "08:30:00",
    "passengers": 2,
    "seat_preference": "window"
  },
  "idempotency_key": "client-generated-key"
}
```

유형은 `hotel`, `restaurant`, `hospital`, `rail_korail`, `rail_srt`, `other`입니다. 기존 `kind`, `business_type`, `details`, `hotel_request` 입력도 지원합니다. 철도 유형의 `kind`는 `rail`, 일반 업체 유형은 `general`로 매핑되며, 응답은 기존 필드와 함께 `reservation_id`, `reservation_type`, `user_request`, `reservation_details`, `reservation_status`, `approval_status`를 제공합니다. 소유자는 인증 토큰에서 결정되고 요청 본문이나 헤더로 지정할 수 없습니다. 서로 다른 공통 상세와 유형 상세가 함께 제출되면 422로 거부합니다.

- `GET /api/v1/reservations` — 소유 사용자 예약 목록 또는 관리자 전체 목록. 유형·상태·페이지 필터 지원.
- `GET /api/v1/reservations/{id}` — 소유 예약 상세. 관리자는 전체 상세 조회.
- `GET /api/v1/reservations/{id}/events` — 소유 사용자 또는 관리자 예약 이력.
- `GET /api/v1/reservations/{id}/status` — 소유자 상태 조회. 관리자 응답에만 전화 승인 상태 포함.
- `GET /api/v1/reservations/{id}/approval-status` — 소유자는 승인 결과·시각, 관리자는 내부 스냅샷까지 조회.
- `GET /api/v1/assistant/reservations/{id}/phone-call` — OpenWebUI 사용자 매핑과 예약 소유권을 확인한 뒤 통화 결과 및 다음 조치를 반환합니다. Twilio Call SID와 음성 원문은 반환하지 않습니다.
- `GET /api/v1/reservations/{id}/evidence` — 관리자 전용 증거 메타데이터.
- `PATCH /api/v1/reservations/{id}` — 소유자 또는 관리자의 `draft` 예약 변경. 소유자 필드는 수정 불가.
- `POST /api/v1/reservations/{id}/cancel-request` — 소유자 취소 요청. 확정된 예약만 요청 가능.
- 기존 `POST /api/v1/reservations/{id}/transition` 및 `/evidence` 경로 유지.
- `POST /api/v1/webhooks/telegram` — 선택 Telegram bot webhook. Telegram webhook secret, private chat, 매핑된 Telegram 사용자 및 인증된 reservation subject를 검증합니다. Update ID deduplication 후 접수 대화를 저장하며, Telegram Bot API 요청은 notification worker가 수행합니다.

확정 상태는 제출된 해시값만으로 설정되지 않습니다. 관리자가 파일을 업로드하면 서버가 바이트의 SHA-256을 다시 계산하고 대조합니다. 파일 누락·불일치 시 확정을 거부합니다. 소유자 취소 요청 후 관리자가 취소 확인 파일을 같은 증거 API로 올리면 SHA-256 검증 후 `cancelled`가 되고, 취소 증거는 확정 증거와 별도로 저장됩니다. 직접 상태 전환으로 `confirmed` 또는 `cancelled`로 설정할 수 없습니다.

## Adapter 경계

등록 어댑터는 `validate`, `normalize`, `search`, `check_availability`, `prepare_request`, `submit`, `get_status`, `change`, `cancel`, `process_result` 공통 계약을 구현합니다. 실제 지원 여부는 유형별 `capabilities`에 명시되며, 미지원 연산은 `supported: false`와 `external_request_sent: false`로 반환합니다. `search`는 선택적으로 공식 디렉터리/운행계획 GET을 수행할 수 있지만, 예약 가용성·제출·변경·취소는 연결되지 않았습니다.

- `GET /api/v1/reservation-types/{type}/capabilities` — 일반 사용자도 조회 가능한 연동 상태와 연산별 지원 여부.
- `POST /api/v1/reservations/{id}/search` — 관리자 전용 Adapter 검색.
- `POST /api/v1/reservations/{id}/availability` — 관리자 전용 가용성 확인 경계.
- `POST /api/v1/reservations/{id}/prepare-request` — 관리자 전용 내부 요청 준비. 외부 요청을 보내지 않음.
- `POST /api/v1/reservations/{id}/process-result` — 관리자 전용 결과 해석. `confirmed` 응답도 증거가 없으면 예약을 확정하지 않음.

연동 자격증명이 없으면 호텔·식당·병원 검색은 `not_connected`, Korail·SRT 검색은 Mock으로 응답합니다. 환경설정 시:

- Korail은 공공데이터포털 [한국철도공사_열차운행정보](https://www.data.go.kr/data/15125762/openapi.do) 운행계획 API를 조회합니다. `RESERVATION_RAIL_TIMETABLE_URL`에는 포털에서 확인한 전체 HTTPS operation URL을, `RESERVATION_RAIL_SERVICE_KEY`에는 발급한 서비스 키를 설정합니다. 검색은 `run_ymd`, 출발역명, 도착역명으로 운행계획을 필터링하며 1페이지 최대 100건을 조회합니다. 응답은 적용된 필터와 최대 페이지 크기를 표시하고 100건이 반환되면 잘릴 수 있음을 알립니다. 출발 시각·인원·좌석 선호는 API 요청에 반영하지 않습니다. 결과에는 `live_timetable: true`가 표시되지만 `live_inventory`와 `live_booking`은 항상 false입니다. 공개 계약에 KTX 전용 필터가 확인되지 않아 여객열차 운행계획 결과가 KTX로 한정되지는 않습니다.
- 호텔·식당은 공식 [Naver 지역 검색 API](https://developers.naver.com/docs/serviceapi/search/local/local.md)를 통해 업체 후보를 찾습니다. `RESERVATION_NAVER_CLIENT_ID`와 `RESERVATION_NAVER_CLIENT_SECRET`가 필요합니다. 응답은 업체명·분류·설명·주소·검색 링크이며, 전화 필드는 반환하지 않습니다.
- 공식 숙박 예약 연동은 [Expedia Group Rapid](https://developers.expediagroup.com/rapid/lodging) 등의 파트너 API가 존재하지만 파트너 자격·API 접근이 필요합니다. 현재 자격과 이용 승인이 확인되지 않아 쇼핑·요금 조회·예약 API는 연결하지 않았습니다. Naver 지역 검색은 업체 검색에만 사용합니다.
- 식당 공개 데이터로는 [충청북도 음식업소정보](https://www.data.go.kr/data/15097607/openapi.do) 등 지역별 디렉터리가 확인되지만, 예약 슬롯이나 접수 API는 아닙니다. 현재는 Naver 지역 검색으로 업체 후보를 검색하고 실제 예약은 수동/전화 경로로 유지합니다.
- 병원은 공공데이터포털 [HIRA 병원정보서비스](https://www.data.go.kr/data/15001698/openapi.do)를 통해 기관명으로 디렉터리를 조회합니다. `RESERVATION_HIRA_SERVICE_KEY`가 필요합니다. 기관 검색은 진료 예약 슬롯이나 접수 가능 여부를 조회하지 않습니다.
- SRT 공개 [승차권 발매 API](https://www.data.go.kr/data/15108354/openapi.do)는 발매 통계이며 공식 [운임·시간표 자료](https://www.data.go.kr/data/15154727/fileData.do)는 정적 XLSX 파일입니다. 실시간 운행·잔여석 조회 계약은 확인되지 않아 SRT 검색은 Mock 상태를 유지합니다.

이 검색 API들은 후보 및 공개 운행계획 조회일 뿐 가용성, 좌석, 예약 성공을 뜻하지 않습니다. 모든 예약 제출·확정 및 취소는 기존 관리자 승인, 멱등성, 증거 검증 경계를 따릅니다. API 키는 환경변수로만 제공하며 응답이나 로그에 노출하지 않습니다.

`GET /api/v1/rail/timetable`은 `origin`, `destination`, `travel_date`, `provider=korail|srt`, `departure_time`, `passengers`, `seat_preference`를 받습니다. Korail 조회 설정이 없거나 SRT를 선택하면 Mock 결과이고, Korail 공식 API 설정이 유효하면 운행계획 GET 결과를 반환합니다. 이 경로는 인증된 사용자용 조회이며 예약 실행 기능은 없습니다.

### 사용자 검색 결과 선택 및 예약 요청

- `POST /api/v1/assistant/providers/search` — OpenWebUI 사용자 인증 및 사용자-ID 매핑을 적용하는 예약 전 검색 경로. 호텔·식당·병원은 업체명과 선택적 지역만 외부 디렉터리에 보내고, 철도는 출발역·도착역·날짜 등 철도 검색 조건만 전달합니다. 사용자 이름, 회신 전화번호, 예약 상세 전체는 검색 서비스에 보내지 않습니다.
- 응답 후보는 `reservation_assistant` 도구에서 대화 중 선택할 수 있습니다. 후보에는 `candidate_id`, 검색 출처, 업체명/주소, 검색 결과에 실제로 존재하는 업체 전화번호, 디렉터리 링크 또는 홈페이지가 포함될 수 있습니다. Naver 결과는 전화번호를 제공하지 않으며, 디렉터리 링크를 공식 예약 페이지로 간주하지 않습니다. HIRA의 홈페이지도 예약 기능이 확인된 주소로 간주하지 않습니다.
- Korail 공개 운행계획 결과는 열차 운행 정보일 뿐 KTX 전용, 좌석 재고, 예약 가능성을 보장하지 않습니다. SRT는 Mock 후보를 사용자 선택 결과로 제공하지 않고 SRT 공식 사이트로 이동하는 수동 경로만 반환합니다. KTX/Korail도 공식 사이트 링크는 안내하지만 외부 예약을 실행하지 않습니다.
- 선택 후보는 `/api/v1/assistant/reservations` 요청에 포함될 수 있고, `details.provider_selection`에 `verification_status: unverified`로 저장됩니다. `candidate_id`는 선택 데이터의 일관성 확인용 fingerprint일 뿐, 검색 출처의 서명이나 검증 증거가 아닙니다. 선택한 업체명과 예약 상세가 다르면 요청을 거부합니다. Korail 선택은 검색 시점의 출발역·도착역·날짜와 예약 요청이 일치해야 합니다.
- 기존 `confirmed: true`와 사용자 확인 절차를 그대로 요구하며, 생성된 예약은 `awaiting_admin` 상태로 관리자 검토 대기합니다. 검색 결과만으로 업체 전화번호부를 만들거나 전화 승인·발신을 하지 않습니다. 전화 경로는 관리자가 업체 연락처를 별도로 등록·검증하고 Call Plan을 승인한 뒤에만 진행할 수 있습니다.
- 관리자는 기존 Provider Operation 승인 및 멱등성 경로에서 선택 메타데이터를 검토할 수 있습니다. Provider submit이 연결되지 않은 유형은 계속 `not_connected`이며, 관리자가 확인한 수동 결과도 기존 결과·증거 API를 통해 기록하고 증거 검증 전에는 예약을 확정하지 않습니다.

### 관리자 승인 Provider 작업

Provider 실행은 예약의 `awaiting_admin` 상태만으로 허용되지 않습니다. 먼저 관리자가 아래 승인 경로에 작업 유형(`submit`, `change`, `cancel`), 결정, 고유한 `idempotency_key`를 제출해야 합니다. `change`와 `cancel`은 같은 예약의 완료된 제출 작업 ID를 지정합니다. 변경 요청 본문은 승인 스냅샷에 포함됩니다.

- `POST /api/v1/admin/reservations/{id}/provider-approvals` — 관리자 승인 또는 거절 결정.
- `POST /api/v1/admin/reservations/{id}/provider-operations` — 승인 ID와 별도의 고유 멱등성 키로 작업 시작.
- `GET /api/v1/admin/reservations/{id}/provider-operations` 및 `/{operation_id}` — 관리자 작업 이력·상태 조회.
- `POST /api/v1/admin/reservations/{id}/provider-operations/{operation_id}/result` — 관리자가 외부에서 확인한 결과를 기록. 이 결과 입력 자체는 Provider 확인으로 간주되지 않습니다.
- `POST /api/v1/admin/reservations/{id}/provider-operations/{operation_id}/evidence` — 파일 바이트의 SHA-256을 검증하고 해당 작업에 증거를 연결합니다. 제출 및 취소만 예약 상태를 각각 `confirmed` 및 `cancelled`로 전환하며, 변경 증거는 기존 예약 확정 상태를 유지합니다.

승인 시 예약·대상 Provider 작업·변경 요청의 지문을 저장하고 실행 직전에 다시 대조합니다. 예약당 진행 중 작업은 하나만 허용하며 승인별 실행 및 작업별 멱등성 키가 재사용됩니다. 네트워크 결과가 불명확하면 `unknown`으로 보존하고 자동 재시도하지 않습니다. 현재 모든 `submit`, `change`, `cancel`, 실시간 가용성 Adapter는 미연결이므로 실행 요청은 `not_connected`로 기록되고 외부 요청을 보내지 않습니다. 관리자가 별도로 확인한 수동 결과도 증거 업로드 전까지 예약을 확정하지 않습니다.

## 업체 전화번호부와 AI 통화 준비

업체 연락처와 통화 계획 경로는 모두 관리자 전용입니다.

- `POST/GET /api/v1/businesses` — 전화번호부 추가·목록.
- `POST /api/v1/businesses/{id}/verify-phone` — 자동 검색 출처 항목의 관리자 확인.
- `POST /api/v1/call-plans` — 업체·문의·대본·질문·가격 제한·대체 조건을 구조화.
- `POST /api/v1/call-plans/{id}/request-approval` — 관리자 승인 요청.
- `POST /api/v1/call-plans/{id}/decision` — 관리자 승인 또는 거절.
- `GET /api/v1/call-plans/{id}/approval` — 결정자·시각·번호·통화 계획 스냅샷.
- `POST /api/v1/call-plans/{id}/status` — 승인 후 수동 상태 기록. 발신하지 않음.
- `POST /api/v1/call-plans/{id}/revoke` — `calling` 전, 미사용 승인 철회.

승인 결정에는 관리자 Bearer 토큰과 인증된 관리자 식별자에 일치하는 `X-Admin-Actor`가 필요합니다. 한 통화 계획에는 승인 결정을 한 번만 기록합니다. 전화번호나 통화 계획이 승인 스냅샷과 달라지면 `calling` 전이를 거부합니다. 자동 검색 기능은 구현되어 있지 않으며 입력된 검색 출처 메타데이터는 관리자 검증 전 승인할 수 없습니다.

`idempotency_key`를 다른 요청 본문에 재사용하면 409를 반환합니다. 같은 요청의 재전송만 기존 예약을 돌려줍니다. 조건부 DB 갱신은 동시 상태 변경과 승인 중복을 막고, 충돌은 409로 응답합니다.

예약 생성·수정·상태 전환·취소 요청·확정/취소 증거·관리자 전화 승인/거절은 시각, 변경 주체, 변경 내용을 `reservation_events`에 기록합니다. 관리자는 메모를 포함한 전체 이력을 보고, 소유자는 본인 이력의 공개 가능한 상태와 승인 결과만 봅니다.

## 승인된 예약의 Twilio 전화

실제 발신은 기본 비활성화되어 있고 Mock 모드가 기본값입니다. Twilio SDK는 선택 의존성(`pip install -e '.[twilio]'`)이며, 설정이 없거나 SDK가 설치되지 않아도 앱은 시작됩니다. 실제 발신을 허용하려면 관리자가 별도로 `RESERVATION_TWILIO_MOCK_MODE=false`와 `RESERVATION_TWILIO_ENABLED=true`를 설정하고, 계정 SID·인증 토큰·E.164 발신 번호 및 HTTPS 공개 웹훅 기본 URL을 구성해야 합니다. 승인 유효기간은 `RESERVATION_TWILIO_APPROVAL_MAX_AGE_SECONDS`로 설정하며 기본 24시간입니다. 만료된 승인은 발신 없이 만료 처리되고, 새 관리자 결정 후에만 발신할 수 있습니다. 토큰은 로그나 DB에 쓰지 마세요. 개발과 테스트에서는 실제 자격 증명을 설정하지 마세요.

- `POST /api/v1/admin/reservations/{id}/phone-call` — 관리자 전용. `{ "idempotency_key": "<unique-random-key>" }`를 받습니다. 승인된 호텔·식당·병원 예약만 지원합니다. 예약 소유자, 예약 유형·상태, 승인 결정 및 승인 당시의 업체 번호·계획 스냅샷, 업체 번호 검증, 요청 상세를 다시 검증합니다. 예약당 시도는 하나만 허용하며 재시도는 자동 수행하지 않습니다.
- `GET /api/v1/admin/reservations/{id}/phone-call` — 관리자 전용 통화 상태와 결과.
- `GET /api/v1/assistant/reservations/{id}/phone-call` — 소유자 전용 통화 결과 및 다음 조치. 소유권은 기존 Bearer 토큰과 OpenWebUI 사용자 매핑으로 확인하며, Call SID와 음성 원문을 반환하지 않습니다.
- `POST /api/v1/webhooks/twilio/status/{call_id}` — 상태 콜백.
- `POST /api/v1/webhooks/twilio/voice/{call_id}` 및 `/gather` — TwiML 음성 대화와 Gather 후속 응답.

Twilio 콜백은 설정된 공개 HTTPS URL, `X-Twilio-Signature`, 폼 본문을 검증합니다. 인증 토큰이나 검증기 지원이 없으면 콜백을 거부합니다. 콜백 이벤트는 HMAC 키로 중복 방지하며, 통화 상태와 예약 확정 여부는 별도 저장합니다. 통화 연결 또는 종료만으로 예약을 확정하지 않으며, 업체가 명시적으로 확정하지 않거나 발화가 모호하면 검토 필요로 기록합니다. 승인된 통화 계획 언어(`ko-KR`, `en-US`, `ja-JP`, `zh-CN`)를 사용합니다. 통화 녹음과 음성 transcript는 저장하지 않고, 다국어 고정 프롬프트와 보수적인 상태 분류만 사용하며 외부 LLM은 호출하지 않습니다. 업체의 명시적인 통화 확정도 기존 확인 증거 검증 전에는 예약 상태를 `confirmed`로 변경하지 않습니다.

## DB 변경

Alembic `0003_unified_reservation_engine`은 기존 예약을 보존하면서 공통 예약 유형, 사용자 요청, 유형별 상세 및 철도 요청 컬럼을 추가하고 기존 레코드를 유형별로 백필합니다. `0004_cancellation_evidence`는 별도 취소 증거 JSON 컬럼을 추가합니다. `0005_user_reservation_ownership`는 nullable 소유자 ID 및 인덱스를 추가하고 예약 이력 actor 필드를 확장합니다. `0006_twilio_phone_calls`는 통화 기록과 중복 방지용 웹훅 이벤트 테이블을 추가합니다. `0007_provider_operations`는 Provider 승인 및 실행 이력을 별도 저장하고 예약별 진행 중 작업을 유일하게 제한합니다. `0008_phone_approval_history_and_language`는 전화 승인 갱신 이력과 통화 계획 언어를 추가합니다. `0009_telegram_and_notifications`는 Telegram intake 대화와 Update ID deduplication, 비동기 알림 outbox를 추가합니다. 모든 마이그레이션은 기존 예약 행을 초기화하거나 삭제하지 않습니다. 기존 레코드 소유자는 `NULL`로 두어 관리자만 조회할 수 있게 합니다. 롤백 시 소유자 컬럼과 인덱스는 제거하고, 저장된 주체 ID가 잘리지 않도록 이력 actor 컬럼의 확장 길이는 유지합니다.
