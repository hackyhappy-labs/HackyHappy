from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic import ValidationError

from ..domain.models import ProviderSelection, RailReservationDetails, ReservationType
from ..providers.adapters import get_adapter


_SERVICE_TERMS = {
    ReservationType.HOTEL: ("호텔", "숙박", "hotel"),
    ReservationType.RESTAURANT: ("식당", "레스토랑", "맛집", "restaurant"),
    ReservationType.HOSPITAL: ("병원", "진료", "clinic", "hospital"),
    ReservationType.RAIL_KORAIL: ("ktx", "코레일", "기차", "열차"),
    ReservationType.RAIL_SRT: ("srt",),
}

_FIELD_LABELS = {
    "hotel_name": "호텔명", "phone_number": "업체 전화번호", "checkin_date": "체크인 날짜",
    "checkout_date": "체크아웃 날짜", "guests": "숙박 인원", "rooms": "객실 수",
    "room_type": "객실 종류", "breakfast": "조식 여부", "budget_ceiling": "예산 상한",
    "restaurant_name": "식당명", "reservation_date": "예약 날짜", "reservation_time": "예약 시간",
    "party_size": "인원수", "reserver_name": "예약자 이름", "hospital_name": "병원명",
    "appointment_date": "희망 진료 날짜", "appointment_time": "희망 진료 시간",
    "department": "진료과", "origin": "출발역", "destination": "도착역",
    "travel_date": "출발 날짜", "departure_time": "희망 출발 시간", "passengers": "승객 수",
}

_REQUIRED = {
    ReservationType.HOTEL: (
        "hotel_name", "phone_number", "checkin_date", "checkout_date", "guests", "rooms",
        "room_type", "breakfast", "budget_ceiling",
    ),
    ReservationType.RESTAURANT: ("restaurant_name", "reservation_date", "reservation_time", "party_size", "reserver_name", "phone_number"),
    ReservationType.HOSPITAL: ("hospital_name", "appointment_date", "appointment_time", "department", "reserver_name", "phone_number"),
    ReservationType.RAIL_KORAIL: ("origin", "destination", "travel_date", "departure_time", "passengers"),
    ReservationType.RAIL_SRT: ("origin", "destination", "travel_date", "departure_time", "passengers"),
}


class AssistantAnalyzeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    reservation_type: ReservationType | None = None
    collected_information: dict[str, Any] = Field(default_factory=dict)


class AssistantProviderSearchRequest(BaseModel):
    reservation_type: ReservationType
    query: str | None = Field(default=None, min_length=1, max_length=160)
    region: str | None = Field(default=None, max_length=100)
    rail_request: RailReservationDetails | None = None

    @field_validator("query", "region")
    @classmethod
    def validate_search_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("search text must not be blank")
        if "@" in value or re.search(r"\+?\d[\d\s().-]{7,}\d", value):
            raise ValueError("search text must not contain contact information")
        return value

    @model_validator(mode="after")
    def validate_search_mode(self):
        rail_type = self.reservation_type in {
            ReservationType.RAIL_KORAIL,
            ReservationType.RAIL_SRT,
        }
        if self.reservation_type == ReservationType.OTHER:
            raise ValueError("unsupported reservation type")
        if rail_type and (self.rail_request is None or self.query or self.region):
            raise ValueError("rail search requires rail_request only")
        if not rail_type and (self.rail_request is not None or not self.query):
            raise ValueError("business search requires a query and no rail_request")
        return self


class AssistantCreateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    reservation_type: ReservationType
    service_name: str | None = Field(default=None, max_length=160)
    reservation_details: dict[str, Any]
    provider_selection: ProviderSelection | None = None
    confirmed: bool = False
    idempotency_key: str = Field(min_length=8, max_length=128)


def _detect_type(text: str) -> ReservationType | None:
    lowered = text.casefold()
    if any(term in lowered for term in _SERVICE_TERMS[ReservationType.RAIL_SRT]):
        return ReservationType.RAIL_SRT
    for service_type, terms in _SERVICE_TERMS.items():
        if any(term in lowered for term in terms):
            return service_type
    return None


def _extract_date(text: str, today: date | None = None) -> str | None:
    today = today or date.today()
    iso = re.search(r"\b(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})\b", text)
    if iso:
        try:
            return date(int(iso[1]), int(iso[2]), int(iso[3])).isoformat()
        except ValueError:
            return None
    relative_days = {
        "오늘": 0,
        "today": 0,
        "tonight": 0,
        "the day after tomorrow": 2,
        "明後日": 2,
        "내일": 1,
        "tomorrow": 1,
        "모레": 2,
        "明日": 1,
        "今日": 0,
        "今天": 0,
        "明天": 1,
        "后天": 2,
    }
    for phrase, offset in relative_days.items():
        if phrase.casefold() in text.casefold():
            return (today + timedelta(days=offset)).isoformat()

    weekdays = {
        "월요일": 0, "monday": 0, "화요일": 1, "tuesday": 1,
        "수요일": 2, "wednesday": 2, "목요일": 3, "thursday": 3,
        "금요일": 4, "friday": 4, "토요일": 5, "saturday": 5,
        "일요일": 6, "sunday": 6,
    }
    normalized = text.casefold()
    for name, weekday in weekdays.items():
        if name not in normalized:
            continue
        if "다음 주" in text or re.search(r"\bnext\s+", normalized):
            monday = today - timedelta(days=today.weekday())
            return (monday + timedelta(days=7 + weekday)).isoformat()
        if "이번 주" in text or re.search(r"\bthis\s+", normalized):
            candidate = today - timedelta(days=today.weekday()) + timedelta(days=weekday)
            return candidate.isoformat() if candidate >= today else None
        return None

    month_day = re.search(r"(?<!\d)(\d{1,2})월\s*(\d{1,2})일", text)
    if month_day:
        month, day = int(month_day[1]), int(month_day[2])
    else:
        month_day = re.search(
            r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})\b",
            text,
            re.IGNORECASE,
        )
        if not month_day:
            return None
        month_names = {
            "january": 1, "february": 2, "march": 3, "april": 4,
            "may": 5, "june": 6, "july": 7, "august": 8,
            "september": 9, "october": 10, "november": 11, "december": 12,
        }
        month = month_names[month_day[1].casefold()]
        day = int(month_day[2])
    try:
        candidate = date(today.year, month, day)
    except ValueError:
        return None
    if candidate < today:
        try:
            candidate = date(today.year + 1, month, day)
        except ValueError:
            return None
    return candidate.isoformat()


def _extract_time(text: str) -> str | None:
    english = re.search(
        r"\b(?:at\s+)?(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*(am|pm)\b",
        text,
        re.IGNORECASE,
    )
    if english:
        hour, minute = int(english[1]), int(english[2] or 0)
        if english[3].casefold() == "pm" and hour < 12:
            hour += 12
        elif english[3].casefold() == "am" and hour == 12:
            hour = 0
        return f"{hour:02d}:{minute:02d}:00"

    korean_period = re.search(
        r"(오전|오후|아침|점심|저녁|밤|정오)\s*(\d{1,2})"
        r"(?:\s*시(?:\s*(\d{1,2})\s*분?)?|:(\d{2}))",
        text,
    )
    if korean_period:
        period, raw_hour = korean_period[1], int(korean_period[2])
        minute = int(korean_period[3] or korean_period[4] or 0)
        if period in {"오후", "점심", "저녁", "밤"} and raw_hour < 12:
            raw_hour += 12
        elif period in {"오전", "아침"} and raw_hour == 12:
            raw_hour = 0
        elif period == "정오":
            raw_hour = 12
        if raw_hour > 23 or minute > 59:
            return None
        return f"{raw_hour:02d}:{minute:02d}:00"

    clock = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", text)
    if clock:
        return f"{int(clock[1]):02d}:{int(clock[2]):02d}:00"

    korean = re.search(r"(?<!\d)(\d{1,2})\s*시(?:\s*(\d{1,2})\s*분?)?", text)
    if not korean:
        return None
    hour, minute = int(korean[1]), int(korean[2] or 0)
    if hour > 23 or minute > 59:
        return None
    return f"{hour:02d}:{minute:02d}:00"


def _extract_party_size(text: str) -> int | None:
    match = re.search(r"(?<!\d)(\d{1,2})\s*명", text)
    return int(match[1]) if match else None


def analyze_request(
    text: str,
    reservation_type: ReservationType | None = None,
    collected_information: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Conservatively extract obvious fields; all other details require user input."""
    service = reservation_type or _detect_type(text)
    if service is None or service == ReservationType.OTHER:
        return {
            "supported": False,
            "reservation_type": None,
            "message": "호텔, 식당, 병원, KTX 또는 SRT 중 예약 유형을 알려주세요.",
            "missing_fields": ["reservation_type"],
            "ready_for_confirmation": False,
        }

    details: dict[str, Any] = dict(collected_information or {})
    common_name_field = {
        ReservationType.HOTEL: "hotel_name",
        ReservationType.RESTAURANT: "restaurant_name",
        ReservationType.HOSPITAL: "hospital_name",
    }.get(service)
    if common_name_field and details.get("service_name"):
        details.setdefault(common_name_field, details["service_name"])
    date_field = {
        ReservationType.HOTEL: "checkin_date",
        ReservationType.RESTAURANT: "reservation_date",
        ReservationType.HOSPITAL: "appointment_date",
        ReservationType.RAIL_KORAIL: "travel_date",
        ReservationType.RAIL_SRT: "travel_date",
    }[service]
    time_field = {
        ReservationType.HOTEL: None,
        ReservationType.RESTAURANT: "reservation_time",
        ReservationType.HOSPITAL: "appointment_time",
        ReservationType.RAIL_KORAIL: "departure_time",
        ReservationType.RAIL_SRT: "departure_time",
    }[service]
    party_field = {
        ReservationType.HOTEL: "guests",
        ReservationType.RESTAURANT: "party_size",
        ReservationType.HOSPITAL: None,
        ReservationType.RAIL_KORAIL: "passengers",
        ReservationType.RAIL_SRT: "passengers",
    }[service]
    if details.get("preferred_date"):
        details.setdefault(date_field, details["preferred_date"])
    if time_field and details.get("preferred_time"):
        details.setdefault(time_field, details["preferred_time"])
    if party_field and details.get("party_size") is not None:
        details.setdefault(party_field, details["party_size"])
    contact = details.get("contact_information")
    if isinstance(contact, dict):
        if contact.get("phone_number"):
            details.setdefault("phone_number", contact["phone_number"])
        if contact.get("name"):
            details.setdefault("reserver_name", contact["name"])
    if details.get("special_requests") is None:
        details.pop("special_requests", None)
    source_info = details.pop("search_result_source", None)
    provider_contact_candidate = details.pop("provider_contact_candidate", None)
    selected_provider = details.pop("provider_selection", None)
    if not isinstance(source_info, str) and isinstance(selected_provider, dict):
        source_info = selected_provider.get("source")
    if not isinstance(source_info, str):
        source_info = None
    if service in {ReservationType.RAIL_KORAIL, ReservationType.RAIL_SRT}:
        route = re.search(
            r"([^\s,]+)에서\s*([^\s,]+?)(?:까지|(?:\s*(?:가는|행|로)))",
            text,
        )
        if not route:
            route = re.search(
                r"\bfrom\s+([A-Za-z][A-Za-z -]{1,60}?)\s+to\s+([A-Za-z][A-Za-z -]{1,60}?)(?:\s+(?:by|on|at|for|next|this|today|tomorrow)\b|\s+KTX\b|\s+SRT\b|$)",
                text,
                re.IGNORECASE,
            )
        if route:
            details.setdefault("origin", route[1])
            details.setdefault("destination", route[2])
        extracted_date = _extract_date(text)
        if extracted_date:
            details.setdefault("travel_date", extracted_date)
        extracted_time = _extract_time(text)
        if extracted_time:
            details.setdefault("departure_time", extracted_time)
        party_size = _extract_party_size(text)
        if party_size is not None:
            details.setdefault("passengers", party_size)
    elif service == ReservationType.RESTAURANT:
        extracted_date = _extract_date(text)
        extracted_time = _extract_time(text)
        party_size = _extract_party_size(text)
        if extracted_date:
            details.setdefault("reservation_date", extracted_date)
        if extracted_time:
            details.setdefault("reservation_time", extracted_time)
        if party_size is not None:
            details.setdefault("party_size", party_size)
    elif service == ReservationType.HOSPITAL:
        extracted_date = _extract_date(text)
        extracted_time = _extract_time(text)
        if extracted_date:
            details.setdefault("appointment_date", extracted_date)
        if extracted_time:
            details.setdefault("appointment_time", extracted_time)

    required = _REQUIRED[service]
    missing = [key for key in required if key not in details or details[key] in (None, "")]
    normalized = None
    validation_error = None
    if not missing:
        try:
            normalized = get_adapter(service).normalize(details)
            details = normalized
        except (ValidationError, ValueError):
            validation_error = "One or more reservation fields are invalid."
            missing = ["valid_reservation_details"]

    labels = [_FIELD_LABELS.get(field, field) for field in missing]
    if missing:
        next_question = f"예약 준비를 위해 {' · '.join(labels[:3])} 정보를 알려주세요."
    else:
        next_question = None
    name_field = common_name_field
    service_name = (
        str(details.get(name_field)) if name_field and details.get(name_field)
        else "KTX" if service == ReservationType.RAIL_KORAIL
        else "SRT" if service == ReservationType.RAIL_SRT
        else service.value
    )
    party_size = details.get(party_field) if party_field else None
    contact_information = {
        key: details[key]
        for key in ("reserver_name", "phone_number")
        if details.get(key)
    }
    summary_parts = [service_name]
    summary_fields = {
        ReservationType.HOTEL: (
            "checkin_date", "checkout_date", "guests", "rooms", "room_type",
            "breakfast", "budget_ceiling",
        ),
        ReservationType.RESTAURANT: (
            "reservation_date", "reservation_time", "party_size", "reserver_name",
        ),
        ReservationType.HOSPITAL: (
            "appointment_date", "appointment_time", "department", "reserver_name",
        ),
        ReservationType.RAIL_KORAIL: (
            "origin", "destination", "travel_date", "departure_time", "passengers",
            "seat_preference",
        ),
        ReservationType.RAIL_SRT: (
            "origin", "destination", "travel_date", "departure_time", "passengers",
            "seat_preference",
        ),
    }[service]
    summary_parts.extend(
        f"{_FIELD_LABELS.get(key, key)} {details[key]}"
        for key in summary_fields
        if details.get(key) is not None
    )
    intake_form = {
        "reservation_type": service.value,
        "provider_name": service_name,
        "provider_contact": details.get("phone_number"),
        "reserver_name": details.get("reserver_name"),
        "requested_date": details.get(date_field),
        "requested_time": details.get(time_field) if time_field else None,
        "party_size": party_size,
        "conditions": {
            key: details[key]
            for key in (
                "checkout_date", "guests", "rooms", "room_type", "breakfast",
                "budget_ceiling", "department", "seat_preference", "special_requests",
            )
            if details.get(key) not in (None, "")
        },
        "search_result_source": source_info,
        "provider_contact_candidate": (
            provider_contact_candidate[:32]
            if isinstance(provider_contact_candidate, str)
            else None
        ),
        "provider_contact_candidate_status": (
            "unverified" if provider_contact_candidate else "not_provided"
        ),
        "user_confirmed": False,
        "missing_information": labels,
        "estimated_cost": None,
        "phone_call_required": service
        in {
            ReservationType.HOTEL,
            ReservationType.RESTAURANT,
            ReservationType.HOSPITAL,
        },
    }
    return {
        "supported": True,
        "reservation_type": service.value,
        "service_name": service_name,
        "user_request": text.strip(),
        "reservation_details": details,
        "preferred_date": details.get(date_field),
        "preferred_time": details.get(time_field) if time_field else None,
        "party_size": party_size,
        "contact_information": contact_information,
        "special_requests": details.get("special_requests", ""),
        "missing_fields": missing,
        "next_question": next_question,
        "validation_error": validation_error,
        "ready_for_confirmation": not missing,
        "confirmation_required": True,
        "summary": None if missing else f"{' / '.join(summary_parts)}. 이 내용으로 예약 요청을 접수할까요?",
        "intake_form": intake_form,
    }
