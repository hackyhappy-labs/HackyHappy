from __future__ import annotations

import re
from enum import StrEnum

from ...domain.models import CallLanguage, PhoneCallAvailability, PhoneCallStatus


class ConversationStage(StrEnum):
    AVAILABILITY = "availability"
    ALTERNATIVE = "alternative"
    CONFIRMATION = "confirmation"
    COMPLETED = "completed"
    REQUIRES_REVIEW = "requires_review"


CALL_TRANSITIONS: dict[PhoneCallStatus, set[PhoneCallStatus]] = {
    PhoneCallStatus.QUEUED: {
        PhoneCallStatus.INITIATED,
        PhoneCallStatus.RINGING,
        PhoneCallStatus.IN_PROGRESS,
        PhoneCallStatus.COMPLETED,
        PhoneCallStatus.NO_ANSWER,
        PhoneCallStatus.BUSY,
        PhoneCallStatus.FAILED,
        PhoneCallStatus.CANCELLED,
        PhoneCallStatus.REQUIRES_REVIEW,
    },
    PhoneCallStatus.INITIATED: {
        PhoneCallStatus.RINGING,
        PhoneCallStatus.IN_PROGRESS,
        PhoneCallStatus.COMPLETED,
        PhoneCallStatus.NO_ANSWER,
        PhoneCallStatus.BUSY,
        PhoneCallStatus.FAILED,
        PhoneCallStatus.CANCELLED,
        PhoneCallStatus.REQUIRES_REVIEW,
    },
    PhoneCallStatus.RINGING: {
        PhoneCallStatus.IN_PROGRESS,
        PhoneCallStatus.COMPLETED,
        PhoneCallStatus.NO_ANSWER,
        PhoneCallStatus.BUSY,
        PhoneCallStatus.FAILED,
        PhoneCallStatus.CANCELLED,
        PhoneCallStatus.REQUIRES_REVIEW,
    },
    PhoneCallStatus.IN_PROGRESS: {
        PhoneCallStatus.COMPLETED,
        PhoneCallStatus.FAILED,
        PhoneCallStatus.CANCELLED,
        PhoneCallStatus.REQUIRES_REVIEW,
    },
}

TWILIO_STATUS_MAP = {
    "queued": PhoneCallStatus.QUEUED,
    "initiated": PhoneCallStatus.INITIATED,
    "ringing": PhoneCallStatus.RINGING,
    "in-progress": PhoneCallStatus.IN_PROGRESS,
    "answered": PhoneCallStatus.IN_PROGRESS,
    "completed": PhoneCallStatus.COMPLETED,
    "no-answer": PhoneCallStatus.NO_ANSWER,
    "busy": PhoneCallStatus.BUSY,
    "failed": PhoneCallStatus.FAILED,
    "timeout": PhoneCallStatus.REQUIRES_REVIEW,
    "timed-out": PhoneCallStatus.REQUIRES_REVIEW,
    "canceled": PhoneCallStatus.CANCELLED,
    "cancelled": PhoneCallStatus.CANCELLED,
}

_NEGATIVE = (
    "예약 불가",
    "예약 가능하지 않",
    "예약이 어렵",
    "예약은 어렵",
    "예약이 안",
    "예약할 수 없",
    "예약할 수 없습니다",
    "자리가 없",
    "방이 없",
    "객실이 없",
    "마감",
    "불가능",
    "not available",
    "fully booked",
    "sold out",
    "no availability",
)
_POSITIVE = (
    "예약 가능",
    "예약할 수 있",
    "자리 있습니다",
    "가능합니다",
    "가능해요",
    "available",
)
_UNCERTAIN = (
    "확실하지",
    "잘 모르",
    "가능할 것 같",
    "확인 필요",
    "확인 후",
    "확인해 봐야",
    "확답할 수 없",
    "예약 가능 여부는 확인",
    "might be",
    "may be",
    "possibly",
    "not sure",
    "maybe",
    "check first",
    "need to check",
    "不确定",
    "可能会",
    "应该可以",
    "わかりません",
    "かもしれません",
)
_LANGUAGE_AVAILABILITY = {
    CallLanguage.ENGLISH: (
        ("not available", "unavailable", "fully booked", "sold out", "no availability"),
        ("available", "we have availability", "a table is available"),
    ),
    CallLanguage.JAPANESE: (
        ("予約不可", "空いていません", "満席", "満室", "予約できません"),
        ("予約可能", "空いています", "空きがあります", "可能です"),
    ),
    CallLanguage.CHINESE: (
        ("无法预约", "没有空位", "已满", "售罄", "没有房间"),
        ("可以预约", "有空位", "可以预订", "有房间", "有座位"),
    ),
}
_DATE_PATTERNS = {
    CallLanguage.KOREAN: (
        re.compile(r"(?<!\d)20\d{2}[-/.]\d{1,2}[-/.]\d{1,2}(?!\d)"),
        re.compile(r"(?<!\d)\d{1,2}\s*월\s*\d{1,2}\s*일"),
        re.compile(r"오늘|내일|모레"),
    ),
    CallLanguage.ENGLISH: (
        re.compile(r"(?<!\d)20\d{2}[-/.]\d{1,2}[-/.]\d{1,2}(?!\d)"),
        re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b"),
        re.compile(
            r"\b(?:today|tomorrow|the day after tomorrow|"
            r"(?:this|next)\s+(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday))\b",
            re.IGNORECASE,
        ),
    ),
    CallLanguage.JAPANESE: (
        re.compile(r"(?<!\d)20\d{2}[-/.]\d{1,2}[-/.]\d{1,2}(?!\d)"),
        re.compile(r"\d{1,2}\s*月\s*\d{1,2}\s*日"),
        re.compile(r"今日|明日|明後日"),
    ),
    CallLanguage.CHINESE: (
        re.compile(r"(?<!\d)20\d{2}[-/.]\d{1,2}[-/.]\d{1,2}(?!\d)"),
        re.compile(r"\d{1,2}\s*月\s*\d{1,2}\s*日"),
        re.compile(r"今天|明天|后天"),
    ),
}
_TIME_PATTERNS = {
    CallLanguage.KOREAN: re.compile(
        r"(?<!\d)(?:(?:오전|오후|아침|저녁|밤|정오)\s*)?"
        r"\d{1,2}(?::\d{2}|\s*시(?:\s*\d{1,2}\s*분)?)"
    ),
    CallLanguage.ENGLISH: re.compile(
        r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b|"
        r"\b(?:1[0-2]|0?[1-9])(?::[0-5]\d)?\s*(?:am|pm)\b",
        re.IGNORECASE,
    ),
    CallLanguage.JAPANESE: re.compile(r"\d{1,2}\s*時(?:\s*\d{1,2}\s*分)?"),
    CallLanguage.CHINESE: re.compile(r"(?:上午|下午|晚上)?\s*\d{1,2}\s*点(?:\s*\d{1,2}\s*分)?"),
}
_REFERENCE_PATTERN = re.compile(
    r"(?:예약\s*번호|확인\s*번호|reference(?:\s*(?:number|#))?|"
    r"reservation\s*(?:number|#)|booking\s*(?:reference|number)|"
    r"confirmation\s*(?:number|#)|予約番号|確認番号|预订号|预约编号|确认号)"
    r"\s*[:：은는は为是]?\s*([A-Za-z0-9-]{3,32})",
    re.IGNORECASE,
)
_SENSITIVE_SPEECH = re.compile(
    r"카드\s*번호|신용\s*카드|비밀번호|인증번호|일회용\s*비밀번호|"
    r"\botp\b|cvv|cvc|credit\s*card|card\s*number|password|"
    r"verification\s*code|one[- ]time\s+(?:password|code)|"
    r"暗証番号|カード番号|验证码|银行卡密码|信用卡号|一次性密码",
    re.IGNORECASE,
)
_LONG_NUMERIC_SECRET = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
_PHONE_NUMBER = re.compile(r"(?<!\d)(?:\+?\d{1,3}[\s().-]?)?(?:\d[\s().-]?){9,14}\d(?!\d)")


def can_transition_call(current: PhoneCallStatus, target: PhoneCallStatus) -> bool:
    return current == target or target in CALL_TRANSITIONS.get(current, set())


def map_twilio_status(value: str) -> PhoneCallStatus | None:
    return TWILIO_STATUS_MAP.get(value.strip().lower())


def _language(value: CallLanguage | str) -> CallLanguage:
    try:
        return value if isinstance(value, CallLanguage) else CallLanguage(value)
    except ValueError:
        return CallLanguage.KOREAN


def classify_availability(
    value: str, language: CallLanguage | str = CallLanguage.KOREAN
) -> PhoneCallAvailability:
    normalized = " ".join(value.casefold().split())
    if not normalized:
        return PhoneCallAvailability.UNKNOWN
    language = _language(language)
    if any(phrase in normalized for phrase in _UNCERTAIN):
        return PhoneCallAvailability.UNKNOWN
    negative, positive = _LANGUAGE_AVAILABILITY.get(
        language, (_NEGATIVE, _POSITIVE)
    )
    if any(phrase in normalized for phrase in negative):
        return PhoneCallAvailability.UNAVAILABLE
    if any(phrase in normalized for phrase in positive):
        return PhoneCallAvailability.AVAILABLE
    return PhoneCallAvailability.UNKNOWN


def classify_confirmation(
    value: str, language: CallLanguage | str = CallLanguage.KOREAN
) -> bool | None:
    normalized = " ".join(value.casefold().split())
    if not normalized:
        return None
    language = _language(language)
    negative = {
        CallLanguage.KOREAN: (
            "아니요", "아닙니다", "아니오", "예약이 확정되지", "확정하지 않",
            "예약 취소", "확정이 어렵", "불가능", "예약 안 됐", "예약 안됐",
        ),
        CallLanguage.ENGLISH: ("no", "not confirmed", "not booked", "not reserved"),
        CallLanguage.JAPANESE: ("いいえ", "予約が確定していません", "予約できません", "確定していません"),
        CallLanguage.CHINESE: ("不可以", "没有确认", "无法预订", "尚未确认"),
    }[language]
    positive = {
        CallLanguage.KOREAN: (
            "예약이 확정되었습니다", "예약 확정되었습니다", "예약을 확정했습니다",
            "예약 확정했습니다", "예약 완료되었습니다", "예약됐습니다", "예약되었습니다",
        ),
        CallLanguage.ENGLISH: (
            "the reservation is confirmed", "your reservation is confirmed",
            "the reservation is booked", "we have booked the reservation",
            "your booking is complete",
        ),
        CallLanguage.JAPANESE: ("予約が確定しました", "予約を確定しました", "予約しました", "予約完了"),
        CallLanguage.CHINESE: ("已经确认", "预订成功", "已预订", "预约已确认"),
    }[language]
    if normalized in {"아니요", "아닙니다", "아니오", "no", "いいえ", "不"}:
        return False
    if any(phrase in normalized for phrase in negative):
        return False
    if any(phrase in normalized for phrase in positive):
        return True
    return None


def extract_alternative_schedule(
    value: str, language: CallLanguage | str = CallLanguage.KOREAN
) -> str | None:
    language = _language(language)
    date_match = next(
        (
            match.group(0)
            for pattern in _DATE_PATTERNS[language]
            if (match := pattern.search(value))
        ),
        None,
    )
    if date_match is None:
        return None
    time_match = _TIME_PATTERNS[language].search(value)
    return " ".join(
        part for part in (date_match, time_match.group(0) if time_match else None) if part
    )[:120]


def extract_reservation_reference(value: str) -> str | None:
    if (
        _SENSITIVE_SPEECH.search(value)
        or _LONG_NUMERIC_SECRET.search(value)
        or _PHONE_NUMBER.search(value)
    ):
        return None
    match = _REFERENCE_PATTERN.search(value)
    return match.group(1) if match else None
