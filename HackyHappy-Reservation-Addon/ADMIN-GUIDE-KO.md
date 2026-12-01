# 예약 애드온 관리자 안내서

## 인증과 사용자 준비

관리자 API는 `RESERVATION_ADMIN_TOKEN`으로 인증합니다. 사용자 토큰과 분리하고 승인된 비밀정보 관리 절차로 취급하세요. 일반 사용자는 `RESERVATION_USER_TOKEN_HASHES`의 해시와 OpenWebUI 사용자-예약 주체 매핑을 사용합니다. Telegram Bridge 토큰은 별도 서비스 간 인증이며 관리자 토큰을 대체하지 않습니다.

## 요청 검토 및 승인/거절

`GET /api/v1/reservations?status=awaiting_admin`으로 검토 대기 요청을 확인하고, 상세와 이벤트 이력을 검토합니다. 사용자 요청의 생성만으로 외부 예약이 실행되지는 않습니다.

- 제공자 작업은 `/api/v1/admin/reservations/{id}/provider-approvals`에서 `submit`, `change`, `cancel` 작업별 승인 또는 거절을 기록합니다. 이후 실행 엔드포인트는 별도 승인 ID와 멱등성 키를 요구합니다.
- 현재 예약 제출·변경·취소용 외부 provider adapter는 연결되지 않았습니다. 승인 레코드만으로 실제 예약이 실행되거나 확정되지 않습니다.
- 요청 자체를 거절할 때는 관리자 인증으로 `/api/v1/reservations/{id}/transition`에 허용된 상태(`failed` 등)를 기록할 수 있습니다. `confirmed`와 `cancelled`는 직접 상태 전환으로 설정할 수 없습니다.
- 전화 승인(`/api/v1/call-plans/{id}/decision`)은 Twilio 발신 계획에 대한 별도 절차이며 예약 요청 승인과 혼동하지 마세요. 실제 전화는 기본 비활성화/Mock 설정입니다.

모든 관리자 API는 관리자 Bearer 토큰을 요구합니다. 일부 전화 승인 결정 API는 `X-Admin-Actor`가 인증된 관리자 ID와 일치해야 합니다. 사용자용 OpenWebUI 도구에 관리자 토큰을 설정하지 마세요.

## 예약번호와 증거 관리

`reservation_id`는 애드온 내부 ID입니다. 외부 제공자 `reservation_number`는 운영자가 확인한 결과를 기록할 때 별도로 입력할 수 있지만, 단순 입력이나 성공 문자열만으로 예약 상태를 확정하지 않습니다.

확정 또는 취소 처리는 원본 증거 파일 바이트의 SHA-256을 서버가 다시 계산·검증하도록 업로드해야 합니다. `/api/v1/reservations/{id}/evidence` 및 제공자 작업 증거 엔드포인트가 이를 처리합니다. 업로드 시 관리자 인증, 참조 정보, 기대 SHA-256, 원본 파일 본문이 필요합니다. 파일·해시·예약 상세는 민감정보로 취급하고 보존 기간과 백업 접근을 제한하세요. 사용자 응답에는 내부 증거 메타데이터가 노출되지 않습니다.

## 이력과 보고

`GET /api/v1/reservations`는 관리자 전체 목록과 상태·유형 필터를 제공합니다. `/api/v1/reservations/{id}/events`에서 관리자 메모와 전체 변경 이력을 확인할 수 있습니다. 전용 통계 보고서나 CSV 내보내기는 현재 구현되어 있지 않습니다. 필요하면 인증·감사 통제가 적용된 내부 도구에서 API 결과를 처리하세요.

## Telegram Bridge

기존 메인 Bridge가 `/api/v1/integrations/telegram/updates`로 private-message/callback을 전달하고, outbox `/claim` 응답의 `send_message` 또는 `answer_callback_query`를 수행한 뒤 `/ack` 또는 허용된 오류 코드로 `/fail`을 호출하는 구조입니다. Bridge Bearer 토큰은 `RESERVATION_TELEGRAM_BRIDGE_TOKEN`; 사용자는 `RESERVATION_TELEGRAM_USER_SUBJECTS`에서 기존 인증 사용자 주체에 매핑됩니다.

애드온은 별도 Telegram bot token, webhook 등록, `getUpdates` 폴링, Telegram API 직접 호출을 하지 않습니다. 이 저장소에는 메인 Bridge 구현이 없으므로 현재 계약만 준비된 상태입니다. 연동 전에 메인 Bridge 팀과 payload, 재시도/ACK, 중복 update, 비밀정보 저장 방식을 검토하고 별도 통합 검증을 수행하세요. Bridge 인증은 예약 사용자/관리자 인증을 대신하지 않습니다.

## 예약 실행의 한계

호텔·식당·병원 실제 예약, KTX/SRT 좌석 예약, 결제 및 티켓 발권은 구현되어 있지 않습니다. 일부 공식 검색 API는 조회 후보만 제공하며 좌석/예약 가능성을 보장하지 않습니다. 관리자 승인, provider 결과 기록, 확인 증거를 서로 구분하고, 외부 provider 확인 없이 상태를 확정하지 마세요.

