from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...assistant.analyzer import (
    _extract_date,
    _extract_party_size,
    _extract_time,
    analyze_request,
)
from ...config import Settings
from ...domain.models import ReservationCreate, ReservationStatus, ReservationType
from ...domain.phones import normalize_phone_number
from ...persistence.models import (
    PhoneCallPlanRow,
    TelegramConversationRow,
    TelegramUpdateRow,
)
from ...persistence.repository import ReservationRepository, to_record
from ...persistence.twilio_repository import (
    TwilioCallRepository,
    to_phone_call_owner_record,
)
from ...providers.adapters import get_adapter
from .outbox import NotificationOutbox

_FIELD_PROMPTS = {
    "hotel_name": "호텔 이름을 알려주세요.",
    "phone_number": "업체의 전화번호를 알려주세요. (개인 휴대전화가 아닌 업체 연락처)",
    "checkin_date": "체크인 날짜를 알려주세요. (예: YYYY-MM-DD)",
    "checkout_date": "체크아웃 날짜를 알려주세요. (예: YYYY-MM-DD)",
    "guests": "숙박 인원을 알려주세요. (예: 2명)",
    "rooms": "객실 수를 알려주세요. (예: 1개)",
    "room_type": "원하는 객실 종류를 알려주세요.",
    "breakfast": "조식 포함 여부를 알려주세요. (예: 포함 또는 불포함)",
    "budget_ceiling": "1박 예산 상한을 원화로 알려주세요. (예: 150000원)",
    "restaurant_name": "식당 이름을 알려주세요.",
    "reservation_date": "예약 날짜를 알려주세요. (예: 내일 또는 2026-05-10)",
    "reservation_time": "예약 시간을 알려주세요. (예: 오후 7시)",
    "party_size": "예약 인원수를 알려주세요. (예: 2명)",
    "reserver_name": "예약자 이름을 알려주세요.",
    "hospital_name": "병원 이름을 알려주세요.",
    "appointment_date": "희망 진료 날짜를 알려주세요.",
    "appointment_time": "희망 진료 시간을 알려주세요.",
    "department": "희망 진료과를 알려주세요.",
    "origin": "출발역을 알려주세요.",
    "destination": "도착역을 알려주세요.",
    "travel_date": "출발 날짜를 알려주세요.",
    "departure_time": "희망 출발 시간을 알려주세요.",
    "passengers": "승객 수를 알려주세요. (예: 2명)",
    "valid_reservation_details": "해당 예약 정보를 확인할 수 없습니다. 예약 조건을 다시 입력해 주세요.",
}
_DATE_FIELDS = {"checkin_date", "checkout_date", "reservation_date", "appointment_date", "travel_date"}
_TIME_FIELDS = {"reservation_time", "appointment_time", "departure_time"}
_COUNT_FIELDS = {"guests", "rooms", "party_size", "passengers", "budget_ceiling"}
_TRUE_WORDS = {"예", "네", "응", "포함", "있음", "yes", "y", "true"}
_FALSE_WORDS = {"아니요", "아니오", "아니", "불포함", "없음", "no", "n", "false"}


def redact_expired_conversations(
    session: Session, now: datetime | None = None
) -> None:
    now = now or datetime.now(timezone.utc)
    rows = session.scalars(
        select(TelegramConversationRow).where(
            TelegramConversationRow.expires_at <= now,
            TelegramConversationRow.user_request != "",
        )
    ).all()
    for row in rows:
        if row.state in {"awaiting_details", "awaiting_confirmation"}:
            row.state = "expired"
        row.user_request = ""
        row.collected_information = {}
        row.missing_fields = []
        row.intake_form = {}


class TelegramReservationService:
    def __init__(self, session: Session, settings: Settings):
        self.session = session
        self.settings = settings
        self.outbox = NotificationOutbox(session)

    def handle_update(self, update: dict) -> None:
        update_id = update.get("update_id")
        if (
            type(update_id) is not int
            or update_id < 0
            or update_id > 9_223_372_036_854_775_807
        ):
            return
        if self.session.get(TelegramUpdateRow, update_id) is not None:
            return
        try:
            self.session.add(TelegramUpdateRow(update_id=update_id))
            self.session.flush()
        except IntegrityError:
            self.session.rollback()
            if self.session.get(TelegramUpdateRow, update_id) is not None:
                return
            raise
        redact_expired_conversations(self.session)

        message = update.get("message")
        callback = update.get("callback_query")
        if isinstance(message, dict):
            user, chat_id = self._private_user(message.get("from"), message.get("chat"))
            if user is not None:
                self._handle_message(update_id, user, chat_id, message.get("text"))
        elif isinstance(callback, dict):
            user, chat_id = self._private_user(
                callback.get("from"),
                (callback.get("message") or {}).get("chat")
                if isinstance(callback.get("message"), dict)
                else None,
            )
            callback_id = callback.get("id")
            if user is not None and isinstance(callback_id, str) and len(callback_id) <= 128:
                self.outbox.enqueue_callback_answer(
                    f"telegram-update:{update_id}:answer",
                    callback_id,
                    "요청을 처리했습니다.",
                )
                self._handle_callback(
                    update_id, user, chat_id, callback.get("data")
                )
        self.session.commit()

    def _private_user(
        self, sender: object, chat: object
    ) -> tuple[tuple[str, str] | None, str]:
        if not isinstance(sender, dict) or not isinstance(chat, dict):
            return None, ""
        user_id = sender.get("id")
        chat_id = chat.get("id")
        if (
            chat.get("type") != "private"
            or not isinstance(user_id, int)
            or user_id <= 0
            or len(str(user_id)) > 32
            or chat_id != user_id
        ):
            return None, ""
        telegram_user_id = str(user_id)
        owner_id = self.settings.telegram_user_subjects.get(telegram_user_id)
        if owner_id is None or not self._subject_is_authenticated(owner_id):
            return None, telegram_user_id
        return (telegram_user_id, owner_id), telegram_user_id

    def _subject_is_authenticated(self, owner_id: str) -> bool:
        return (
            owner_id in self.settings.user_token_hashes
            or (
                bool(self.settings.api_token)
                and owner_id == self.settings.api_user_id
            )
        ) and owner_id != self.settings.admin_id

    def _handle_message(
        self, update_id: int, user: tuple[str, str], chat_id: str, raw_text: object
    ) -> None:
        if not isinstance(raw_text, str):
            return
        text = raw_text.strip()
        if not text or len(text) > 4000:
            return
        telegram_user_id, owner_id = user
        event_key = f"telegram-update:{update_id}"
        if text in {"/start", "/help"}:
            self._reply(
                event_key,
                chat_id,
                "예약 요청을 자연어로 보내 주세요. 정보가 부족하면 항목별로 질문합니다. "
                "내용 확인 후 확인 버튼을 눌러야 관리자 승인 요청이 접수됩니다. "
                "/reservations로 내 예약을, /status <예약 ID>로 상태를 확인할 수 있습니다. "
                "/cancel은 현재 작성 중인 요청을 취소합니다.",
            )
            return
        if text == "/reservations":
            records = ReservationRepository(self.session).list(
                limit=10, owner_id=owner_id
            )
            if not records:
                self._reply(event_key, chat_id, "등록된 예약 요청이 없습니다.")
                return
            lines = [
                f"{record.id} · {record.provider[:80]} · {record.status.value}"
                for record in records
            ]
            self._reply(event_key, chat_id, "최근 예약 요청:\n" + "\n".join(lines))
            return
        if text.startswith("/status"):
            self._reply(event_key, chat_id, self._reservation_status(text, owner_id))
            return

        conversation = self.session.get(TelegramConversationRow, telegram_user_id)
        now = datetime.now(timezone.utc)
        if text == "/cancel":
            if conversation is not None and conversation.state in {
                "awaiting_details",
                "awaiting_confirmation",
            }:
                conversation.state = "cancelled"
                conversation.user_request = ""
                conversation.collected_information = {}
                conversation.missing_fields = []
                conversation.intake_form = {}
                conversation.updated_at = now
                message = "작성 중인 예약 요청을 취소했습니다."
            elif conversation is not None and conversation.state == "submitted":
                message = (
                    "이미 관리자 승인 대기 상태로 접수된 요청입니다. "
                    "이 명령으로는 접수된 예약을 취소하지 않습니다."
                )
            else:
                message = "취소할 작성 중 예약 요청이 없습니다."
            self._reply(event_key, chat_id, message)
            return
        if (
            conversation is not None
            and conversation.owner_id == owner_id
            and conversation.state == "awaiting_details"
            and not self._expired(conversation.expires_at, now)
        ):
            self._continue_intake(conversation, text, event_key, chat_id, now)
            return
        self._begin_intake(telegram_user_id, owner_id, text, event_key, chat_id, now)

    def _begin_intake(
        self,
        telegram_user_id: str,
        owner_id: str,
        text: str,
        event_key: str,
        chat_id: str,
        now: datetime,
    ) -> None:
        analysis = analyze_request(text)
        if not analysis.get("supported"):
            self._reply(event_key, chat_id, analysis["message"])
            return
        conversation = self.session.get(TelegramConversationRow, telegram_user_id)
        if conversation is None:
            conversation = TelegramConversationRow(
                telegram_user_id=telegram_user_id,
                owner_id=owner_id,
                request_id=str(uuid4()),
                idempotency_key=f"telegram-{uuid4()}",
                state="awaiting_details",
                reservation_type=analysis["reservation_type"],
                user_request=text,
                collected_information=analysis["reservation_details"],
                missing_fields=analysis["missing_fields"],
                intake_form=analysis["intake_form"],
                updated_at=now,
                expires_at=now + timedelta(seconds=self.settings.telegram_conversation_ttl_seconds),
            )
            self.session.add(conversation)
        else:
            conversation.owner_id = owner_id
            conversation.request_id = str(uuid4())
            conversation.idempotency_key = f"telegram-{uuid4()}"
            conversation.state = "awaiting_details"
            conversation.reservation_type = analysis["reservation_type"]
            conversation.user_request = text
            conversation.collected_information = analysis["reservation_details"]
            conversation.missing_fields = analysis["missing_fields"]
            conversation.intake_form = analysis["intake_form"]
            conversation.reservation_id = None
            conversation.updated_at = now
            conversation.expires_at = now + timedelta(seconds=self.settings.telegram_conversation_ttl_seconds)
        self._present_analysis(conversation, analysis, event_key, chat_id)

    def _continue_intake(
        self,
        conversation: TelegramConversationRow,
        answer: str,
        event_key: str,
        chat_id: str,
        now: datetime,
    ) -> None:
        missing_fields = list(conversation.missing_fields or [])
        if not missing_fields:
            conversation.state = "awaiting_confirmation"
            self._reply(event_key, chat_id, "내용 확인 버튼을 사용해 요청을 접수해 주세요.")
            return
        field = missing_fields[0]
        if field == "valid_reservation_details":
            conversation.state = "expired"
            conversation.user_request = ""
            conversation.collected_information = {}
            conversation.missing_fields = []
            conversation.intake_form = {}
            conversation.updated_at = now
            self._reply(
                event_key,
                chat_id,
                "예약 정보가 유효하지 않아 현재 요청을 종료했습니다. 조건을 포함해 새 요청을 보내 주세요.",
            )
            return
        value = self._parse_answer(field, answer)
        if value is None:
            self._reply(
                event_key,
                chat_id,
                _FIELD_PROMPTS.get(field, "요청 정보를 다시 입력해 주세요."),
            )
            return
        collected = dict(conversation.collected_information or {})
        collected[field] = value
        reservation_type = ReservationType(conversation.reservation_type)
        analysis = analyze_request(
            conversation.user_request,
            reservation_type,
            collected,
        )
        conversation.collected_information = analysis["reservation_details"]
        conversation.missing_fields = analysis["missing_fields"]
        conversation.intake_form = analysis["intake_form"]
        conversation.updated_at = now
        conversation.expires_at = now + timedelta(seconds=self.settings.telegram_conversation_ttl_seconds)
        self._present_analysis(conversation, analysis, event_key, chat_id)

    def _present_analysis(
        self,
        conversation: TelegramConversationRow,
        analysis: dict,
        event_key: str,
        chat_id: str,
    ) -> None:
        if not analysis.get("ready_for_confirmation"):
            fields = analysis.get("missing_fields") or []
            field = fields[0] if fields else "valid_reservation_details"
            self._reply(
                event_key,
                chat_id,
                _FIELD_PROMPTS.get(field, analysis.get("next_question") or "예약 정보를 다시 확인해 주세요."),
            )
            conversation.state = "awaiting_details"
            return
        conversation.state = "awaiting_confirmation"
        summary = analysis.get("summary") or "예약 요청 내용을 확인해 주세요."
        markup = {
            "inline_keyboard": [[
                {"text": "예약 요청 확인", "callback_data": f"confirm:{conversation.request_id}"},
                {"text": "취소", "callback_data": f"cancel:{conversation.request_id}"},
            ]]
        }
        self._reply(event_key, chat_id, summary, markup)

    @staticmethod
    def _parse_answer(field: str, answer: str):
        value = answer.strip()
        if not value or len(value) > 240:
            return None
        if field in _DATE_FIELDS:
            return _extract_date(value)
        if field in _TIME_FIELDS:
            return _extract_time(value)
        if field in _COUNT_FIELDS:
            if field == "budget_ceiling":
                amount = re.search(
                    r"(?<!\d)(\d[\d,]{0,11})(?:\s*(만원|만\s*원|원))?",
                    value,
                )
                if not amount:
                    return None
                won = int(amount[1].replace(",", ""))
                return won * 10_000 if amount[2] and "만" in amount[2] else won
            count = _extract_party_size(value)
            if count is not None:
                return count
            number = re.search(r"(?<!\d)(\d{1,2})(?!\d)", value)
            return int(number[1]) if number else None
        if field == "breakfast":
            normalized = value.casefold()
            if normalized in _TRUE_WORDS:
                return True
            if normalized in _FALSE_WORDS:
                return False
            return None
        if field == "phone_number":
            try:
                return normalize_phone_number(value)
            except ValueError:
                return None
        return value

    @staticmethod
    def _expired(expires_at: datetime, now: datetime) -> bool:
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        return expires_at <= now

    def _handle_callback(
        self,
        update_id: int,
        user: tuple[str, str],
        chat_id: str,
        callback_data: object,
    ) -> None:
        if not isinstance(callback_data, str) or len(callback_data) > 64:
            return
        action, separator, raw_request_id = callback_data.partition(":")
        if not separator or action not in {"confirm", "cancel"}:
            return
        try:
            request_id = UUID(raw_request_id)
        except ValueError:
            return
        telegram_user_id, owner_id = user
        conversation = self.session.get(TelegramConversationRow, telegram_user_id)
        event_key = f"telegram-update:{update_id}:reply"
        now = datetime.now(timezone.utc)
        if (
            conversation is None
            or conversation.owner_id != owner_id
            or conversation.request_id != str(request_id)
        ):
            self._reply(event_key, chat_id, "요청을 찾을 수 없거나 만료되었습니다.")
            return
        if action == "cancel":
            if conversation.state in {"awaiting_details", "awaiting_confirmation"}:
                conversation.state = "cancelled"
                conversation.user_request = ""
                conversation.collected_information = {}
                conversation.missing_fields = []
                conversation.intake_form = {}
                conversation.updated_at = now
                message = "작성 중인 예약 요청을 취소했습니다."
            elif conversation.state == "submitted":
                message = (
                    "이미 관리자 승인 대기 상태로 접수된 요청입니다. "
                    "이 버튼으로는 접수된 예약을 취소하지 않습니다."
                )
            else:
                message = "요청 작성이 이미 종료되었거나 만료되었습니다."
            self._reply(event_key, chat_id, message)
            return
        if conversation.state == "submitted" and conversation.reservation_id:
            self._reply(
                event_key,
                chat_id,
                f"예약 요청이 이미 접수되었습니다. 예약 ID: {conversation.reservation_id}",
            )
            return
        if conversation.state != "awaiting_confirmation" or self._expired(
            conversation.expires_at, now
        ):
            self._reply(event_key, chat_id, "확인 요청이 만료되었습니다. 예약 내용을 다시 보내 주세요.")
            return
        self._submit_conversation(conversation, owner_id, event_key, chat_id, now)

    def _submit_conversation(
        self,
        conversation: TelegramConversationRow,
        owner_id: str,
        event_key: str,
        chat_id: str,
        now: datetime,
    ) -> None:
        reservation_type = ReservationType(conversation.reservation_type)
        analysis = analyze_request(
            conversation.user_request,
            reservation_type,
            conversation.collected_information or {},
        )
        if not analysis.get("ready_for_confirmation"):
            conversation.state = "awaiting_details"
            conversation.missing_fields = analysis.get("missing_fields", [])
            self._present_analysis(conversation, analysis, event_key, chat_id)
            return
        intake_form = dict(analysis["intake_form"])
        intake_form["user_confirmed"] = True
        provider = (
            "srt" if reservation_type == ReservationType.RAIL_SRT
            else "korail" if reservation_type == ReservationType.RAIL_KORAIL
            else analysis["service_name"]
        )
        try:
            request = ReservationCreate(
                reservation_type=reservation_type,
                provider=provider,
                user_request=conversation.user_request,
                reservation_details=analysis["reservation_details"],
                details={"intake_form": intake_form},
                idempotency_key=conversation.idempotency_key,
            )
            normalized = get_adapter(reservation_type).validate(
                request.reservation_details or {}
            )
            if normalized != request.reservation_details:
                request = request.model_copy(update={"reservation_details": normalized})
            repository = ReservationRepository(self.session)
            record = repository.create(request, actor=owner_id, owner_id=owner_id)
            if record.status == ReservationStatus.DRAFT:
                row = repository.get(record.id)
                if row is not None:
                    record = repository.transition(
                        row,
                        ReservationStatus.AWAITING_ADMIN,
                        owner_id,
                        "Telegram user confirmed the reservation intake",
                    )
        except (ValidationError, ValueError):
            self._reply(
                event_key,
                chat_id,
                "예약 정보를 확인할 수 없어 접수하지 못했습니다. 내용을 다시 입력해 주세요.",
            )
            return
        conversation.state = "submitted"
        conversation.reservation_id = str(record.id)
        conversation.updated_at = now
        self._reply(
            event_key,
            chat_id,
            f"예약 요청이 관리자 승인 대기 상태로 접수되었습니다. 예약 ID: {record.id}",
        )
        self.outbox.enqueue(
            f"reservation:{record.id}:submitted",
            self.settings.telegram_admin_chat_ids,
            f"새 예약 요청이 관리자 승인 대기 중입니다. 예약 ID: {record.id}",
        )

    def _reservation_status(self, command: str, owner_id: str) -> str:
        _, _, raw_id = command.partition(" ")
        try:
            reservation_id = UUID(raw_id.strip())
        except ValueError:
            return "사용법: /status <예약 ID>"
        repository = ReservationRepository(self.session)
        reservation = repository.get(reservation_id, owner_id=owner_id)
        if reservation is None:
            return "예약을 찾을 수 없습니다."
        record = to_record(reservation)
        result = f"{record.provider} · 상태: {record.status}"
        call = TwilioCallRepository(self.session).get_by_reservation(reservation_id)
        if call is not None:
            plan = self.session.get(PhoneCallPlanRow, call.call_plan_id)
            if plan is not None and plan.entity is not None:
                owner_record = to_phone_call_owner_record(
                    call, plan.entity.name, reservation, plan.language
                )
                result += (
                    f"\n전화 상태: {owner_record.status.value}"
                    f"\n업체 응답: {owner_record.outcome_summary}"
                    f"\n업체의 명시적 확정 답변 기록: {'있음' if owner_record.booking_confirmed is True else '없음/미확인'}"
                    f"\n다음 조치: {owner_record.next_action}"
                )
                if owner_record.reservation_reference:
                    result += f"\n예약번호: {owner_record.reservation_reference}"
        return result

    def _reply(
        self,
        event_key: str,
        chat_id: str,
        text: str,
        reply_markup: dict | None = None,
    ) -> None:
        if not self.settings.telegram_enabled:
            return
        self.outbox.enqueue(
            event_key,
            [chat_id],
            text[:4000],
            reply_markup=reply_markup,
        )
