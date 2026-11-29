from __future__ import annotations

from typing import Any
from xml.etree import ElementTree

from ...domain.models import CallLanguage, PhoneCallAvailability
from .state_machine import (
    ConversationStage,
    classify_availability,
    classify_confirmation,
    extract_alternative_schedule,
    extract_reservation_reference,
)


_TWILIO_LOCALE = {
    CallLanguage.KOREAN: "ko-KR",
    CallLanguage.ENGLISH: "en-US",
    CallLanguage.JAPANESE: "ja-JP",
    CallLanguage.CHINESE: "zh-CN",
}

_PROMPTS = {
    CallLanguage.KOREAN: {
        "intro": (
            "안녕하세요. 저는 AI 예약 보조 시스템입니다. "
            "{business}에 예약 문의를 드립니다. {inquiry} {script} {summary} "
            "확인할 사항은 다음과 같습니다. {questions} 요청 조건은 {limits}입니다. "
            "결제나 발권은 진행하지 않으며, 명시적인 확정 전에는 예약 확정으로 기록하지 않습니다. "
            "예약 가능 여부를 알려주시겠습니까?"
        ),
        "alternative": "요청한 조건으로 예약할 수 없다면 가능한 대체 날짜와 시간을 알려주시겠습니까?",
        "confirmation": "말씀하신 조건으로 예약이 확정되었습니까? 예약 확정 여부를 명확히 답변해 주세요.",
        "review": "답변을 명확히 확인하지 못했습니다. 예약을 확정하지 않고 담당자가 확인하겠습니다.",
        "confirmed": "예약 확정 사실을 확인했습니다. 감사합니다.",
        "not_confirmed": "예약이 확정되지 않은 것으로 기록했습니다. 감사합니다.",
        "availability": {
            "checkin_date": "체크인",
            "checkout_date": "체크아웃",
            "guests": "숙박 인원",
            "rooms": "객실 수",
            "room_type": "객실 종류",
            "breakfast": "조식",
            "reservation_date": "예약 날짜",
            "reservation_time": "예약 시간",
            "party_size": "인원",
            "reserver_name": "예약자 이름",
            "appointment_date": "진료 날짜",
            "appointment_time": "진료 시간",
            "department": "진료과",
        },
    },
    CallLanguage.ENGLISH: {
        "intro": (
            "Hello, I am an AI reservation assistant calling {business}. "
            "{inquiry} {script} {summary} I would like to ask: {questions} "
            "The requested limits are {limits}. I will not make payments or issue tickets. "
            "I will not report a booking as confirmed unless you explicitly confirm it. "
            "Is the requested booking available?"
        ),
        "alternative": "If the requested option is unavailable, what alternative dates and times can you offer?",
        "confirmation": "Is the reservation for those exact terms explicitly confirmed? Please state clearly whether it is booked.",
        "review": "I could not clearly understand the answer. I will not mark this as booked; a person will review it.",
        "confirmed": "Thank you. I have recorded your explicit confirmation.",
        "not_confirmed": "Thank you. I have recorded that the reservation is not confirmed.",
        "availability": {
            "checkin_date": "check-in",
            "checkout_date": "check-out",
            "guests": "guests",
            "rooms": "rooms",
            "room_type": "room type",
            "breakfast": "breakfast",
            "reservation_date": "reservation date",
            "reservation_time": "reservation time",
            "party_size": "party size",
            "reserver_name": "guest name",
            "appointment_date": "appointment date",
            "appointment_time": "appointment time",
            "department": "department",
        },
    },
    CallLanguage.JAPANESE: {
        "intro": (
            "こんにちは。AI予約アシスタントです。{business}に予約について問い合わせています。"
            "{inquiry} {script} {summary} 確認事項は次のとおりです。{questions} "
            "条件は{limits}です。支払いや発券は行いません。明確な確認がない限り予約確定とは記録しません。"
            "ご希望の予約は可能でしょうか。"
        ),
        "alternative": "ご希望の条件で予約できない場合、代わりの日付や時間を教えていただけますか。",
        "confirmation": "その条件で予約は明確に確定していますか。予約確定かどうかをはっきりお答えください。",
        "review": "回答を明確に確認できませんでした。予約確定とはせず、担当者が確認します。",
        "confirmed": "明確な予約確定を記録しました。ありがとうございます。",
        "not_confirmed": "予約未確定として記録しました。ありがとうございます。",
        "availability": {
            "checkin_date": "チェックイン日",
            "checkout_date": "チェックアウト日",
            "guests": "宿泊人数",
            "rooms": "部屋数",
            "room_type": "部屋タイプ",
            "breakfast": "朝食",
            "reservation_date": "予約日",
            "reservation_time": "予約時間",
            "party_size": "人数",
            "reserver_name": "予約者名",
            "appointment_date": "診療日",
            "appointment_time": "診療時間",
            "department": "診療科",
        },
    },
    CallLanguage.CHINESE: {
        "intro": (
            "您好，我是AI预约助理，来电咨询{business}的预约。{inquiry} {script} {summary} "
            "需要确认以下事项：{questions} 条件限制为{limits}。我不会进行付款或出票。"
            "在您明确确认之前，我不会记录为预约成功。请问所需预约是否可以安排？"
        ),
        "alternative": "如果无法按原条件预约，请告知可选的日期和时间。",
        "confirmation": "请明确确认这些条件的预约是否已经成功预订。",
        "review": "我未能明确理解答复，不会标记为预约成功，将由工作人员核实。",
        "confirmed": "已记录您明确确认的预约信息，谢谢。",
        "not_confirmed": "已记录预约尚未确认，谢谢。",
        "availability": {
            "checkin_date": "入住日期",
            "checkout_date": "退房日期",
            "guests": "入住人数",
            "rooms": "房间数",
            "room_type": "房间类型",
            "breakfast": "早餐",
            "reservation_date": "预约日期",
            "reservation_time": "预约时间",
            "party_size": "人数",
            "reserver_name": "预约人姓名",
            "appointment_date": "就诊日期",
            "appointment_time": "就诊时间",
            "department": "科室",
        },
    },
}


def _language(value: CallLanguage | str) -> CallLanguage:
    try:
        return value if isinstance(value, CallLanguage) else CallLanguage(value)
    except ValueError:
        return CallLanguage.KOREAN


def initial_state(language: CallLanguage | str = CallLanguage.KOREAN) -> dict[str, Any]:
    return {
        "stage": ConversationStage.AVAILABILITY.value,
        "language": _language(language).value,
        "availability": PhoneCallAvailability.UNKNOWN.value,
        "booking_confirmed": None,
        "alternative_schedule": None,
        "requires_review": False,
    }


def advance(
    state: dict[str, Any],
    utterance: str,
    accept_alternatives: bool,
    language: CallLanguage | str | None = None,
) -> dict[str, Any]:
    result = dict(state)
    language = _language(language or result.get("language", CallLanguage.KOREAN.value))
    result["language"] = language.value
    stage = result.get("stage")
    if not utterance.strip() or len(utterance) > 1000:
        return _requires_review(result)

    if stage == ConversationStage.AVAILABILITY.value:
        availability = classify_availability(utterance, language)
        result["availability"] = availability.value
        if availability == PhoneCallAvailability.AVAILABLE:
            result["stage"] = ConversationStage.CONFIRMATION.value
        elif availability == PhoneCallAvailability.UNAVAILABLE:
            result["stage"] = ConversationStage.ALTERNATIVE.value
        else:
            return _requires_review(result)
    elif stage == ConversationStage.ALTERNATIVE.value:
        schedule = extract_alternative_schedule(utterance, language)
        if schedule is None:
            no_alternatives = {
                CallLanguage.KOREAN: ("대안 없음", "다른 시간 없음"),
                CallLanguage.ENGLISH: ("no alternative", "no other times"),
                CallLanguage.JAPANESE: ("代替案はありません", "他の時間はありません"),
                CallLanguage.CHINESE: ("没有其他时间", "没有替代方案"),
            }[language]
            if any(phrase in utterance.casefold() for phrase in no_alternatives):
                result["booking_confirmed"] = False
                result["stage"] = ConversationStage.COMPLETED.value
            else:
                return _requires_review(result)
        else:
            result["alternative_schedule"] = schedule
            if accept_alternatives:
                result["availability"] = PhoneCallAvailability.AVAILABLE.value
                result["stage"] = ConversationStage.CONFIRMATION.value
            else:
                return _requires_review(result)
    elif stage == ConversationStage.CONFIRMATION.value:
        confirmed = classify_confirmation(utterance, language)
        if confirmed is None:
            return _requires_review(result)
        result["booking_confirmed"] = confirmed
        if confirmed:
            result["reservation_reference"] = extract_reservation_reference(utterance)
        result["stage"] = ConversationStage.COMPLETED.value
    else:
        return _requires_review(result)

    return result


def _requires_review(state: dict[str, Any]) -> dict[str, Any]:
    result = dict(state)
    result["stage"] = ConversationStage.REQUIRES_REVIEW.value
    result["requires_review"] = True
    return result


def prompt_for_state(
    state: dict[str, Any],
    business_name: str,
    call_script: str,
    reservation_summary: str,
    reservation_inquiry: str,
    questions: list[str],
    price_and_condition_limits: str,
    language: CallLanguage | str = CallLanguage.KOREAN,
) -> str:
    language = _language(language)
    prompts = _PROMPTS[language]
    stage = state.get("stage")
    if stage == ConversationStage.AVAILABILITY.value:
        return prompts["intro"].format(
            business=business_name,
            inquiry=reservation_inquiry,
            script=call_script,
            summary=reservation_summary,
            questions=" ".join(questions),
            limits=price_and_condition_limits,
        )
    if stage == ConversationStage.ALTERNATIVE.value:
        return prompts["alternative"]
    if stage == ConversationStage.CONFIRMATION.value:
        return prompts["confirmation"]
    if state.get("requires_review"):
        return prompts["review"]
    if state.get("booking_confirmed") is True:
        return prompts["confirmed"]
    return prompts["not_confirmed"]


def outcome_summary(state: dict[str, Any]) -> str:
    language = _language(state.get("language", CallLanguage.KOREAN.value))
    availability = state.get("availability")
    confirmed = state.get("booking_confirmed")
    alternative = state.get("alternative_schedule")
    summaries = {
        CallLanguage.KOREAN: {
            "available": "업체가 예약 가능하다고 응답했습니다.",
            "unavailable": "업체가 요청 조건으로 예약할 수 없다고 응답했습니다.",
            "unknown": "업체의 예약 가능 여부를 확인하지 못했습니다.",
            "confirmed": "업체가 예약을 명시적으로 확정했습니다.",
            "not_confirmed": "업체의 명시적 예약 확정은 확인되지 않았습니다.",
            "review": "통화 결과에 관리자 확인이 필요합니다.",
        },
        CallLanguage.ENGLISH: {
            "available": "The business reported availability.",
            "unavailable": "The business reported the requested option is unavailable.",
            "unknown": "Availability could not be determined.",
            "confirmed": "The business explicitly confirmed the booking.",
            "not_confirmed": "No explicit booking confirmation was recorded.",
            "review": "The call outcome requires administrator review.",
        },
        CallLanguage.JAPANESE: {
            "available": "店舗は予約可能と回答しました。",
            "unavailable": "希望条件では予約できないとの回答でした。",
            "unknown": "予約可能か確認できませんでした。",
            "confirmed": "店舗が予約を明確に確定しました。",
            "not_confirmed": "明確な予約確定は記録されていません。",
            "review": "通話結果は管理者の確認が必要です。",
        },
        CallLanguage.CHINESE: {
            "available": "商家表示可以预约。",
            "unavailable": "商家表示无法满足所需条件。",
            "unknown": "无法确认是否可以预约。",
            "confirmed": "商家已明确确认预约。",
            "not_confirmed": "未记录到商家明确确认预约。",
            "review": "通话结果需要管理员核实。",
        },
    }[language]
    summary = summaries.get(availability, summaries["unknown"])
    summary += " " + summaries["confirmed" if confirmed is True else "not_confirmed"]
    if isinstance(alternative, str) and alternative:
        prefix = {
            CallLanguage.KOREAN: "대안",
            CallLanguage.ENGLISH: "Alternative",
            CallLanguage.JAPANESE: "代替案",
            CallLanguage.CHINESE: "替代方案",
        }[language]
        summary += f" {prefix}: {alternative}"
    if state.get("requires_review"):
        summary += " " + summaries["review"]
    return summary[:1000]


def reservation_summary(
    reservation_type: str,
    details: dict[str, Any],
    language: CallLanguage | str = CallLanguage.KOREAN,
) -> str:
    fields: tuple[str, ...]
    if reservation_type == "hotel":
        fields = ("checkin_date", "checkout_date", "guests", "rooms", "room_type", "breakfast")
    elif reservation_type == "restaurant":
        fields = ("reservation_date", "reservation_time", "party_size", "reserver_name")
    elif reservation_type == "hospital":
        fields = ("appointment_date", "appointment_time", "department", "reserver_name")
    else:
        return ""
    labels = _PROMPTS[_language(language)]["availability"]
    return " ".join(
        f"{labels[field]}: {details[field]}"
        for field in fields
        if field in details and details[field] not in (None, "")
    )


def twiml_gather(
    prompt: str,
    action_url: str,
    language: CallLanguage | str = CallLanguage.KOREAN,
) -> str:
    locale = _TWILIO_LOCALE[_language(language)]
    response = ElementTree.Element("Response")
    gather = ElementTree.SubElement(
        response,
        "Gather",
        {
            "input": "speech",
            "action": action_url,
            "method": "POST",
            "language": locale,
            "speechTimeout": "auto",
            "timeout": "5",
        },
    )
    say = ElementTree.SubElement(gather, "Say", {"language": locale})
    say.text = prompt
    return ElementTree.tostring(response, encoding="unicode")


def twiml_hangup(
    prompt: str, language: CallLanguage | str = CallLanguage.KOREAN
) -> str:
    response = ElementTree.Element("Response")
    say = ElementTree.SubElement(response, "Say", {"language": _TWILIO_LOCALE[_language(language)]})
    say.text = prompt
    ElementTree.SubElement(response, "Hangup")
    return ElementTree.tostring(response, encoding="unicode")
