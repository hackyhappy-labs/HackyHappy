"""Optional OpenWebUI tool. Register manually; this file changes no WebUI settings."""

from typing import Any
from urllib.parse import quote, urlsplit

import httpx
from pydantic import BaseModel, Field


class Tools:
    class Valves(BaseModel):
        RESERVATION_ADDON_URL: str = Field(
            default="http://reservation-addon:8000",
            description="Internal base URL of the reservation add-on API.",
        )

    class UserValves(BaseModel):
        RESERVATION_USER_TOKEN: str = Field(
            default="",
            description=(
                "Your individual reservation-addon user token. It is sent only as a Bearer "
                "credential to the configured reservation-addon URL. Do not use an admin token."
            ),
            json_schema_extra={"input": {"type": "password"}},
        )

    def __init__(self):
        self.valves = self.Valves()

    @staticmethod
    def _user_token(__user__: dict | None) -> str:
        valves = (__user__ or {}).get("valves") or {}
        if isinstance(valves, dict):
            token = valves.get("RESERVATION_USER_TOKEN", "")
        else:
            token = getattr(valves, "RESERVATION_USER_TOKEN", "")
        if not isinstance(token, str) or len(token) < 32:
            raise ValueError("개인 예약 사용자 토큰을 OpenWebUI 사용자 설정에 등록해 주세요.")
        return token

    @staticmethod
    def _openwebui_user_id(__user__: dict | None) -> str:
        user_id = (__user__ or {}).get("id")
        if not isinstance(user_id, str) or not user_id or len(user_id) > 160:
            raise ValueError("OpenWebUI 사용자 식별 정보를 확인할 수 없습니다.")
        return user_id

    def _request(self, method: str, path: str, __user__: dict, **kwargs: Any) -> Any:
        base = (self.valves.RESERVATION_ADDON_URL or "").rstrip("/")
        if not base.startswith(("https://", "http://")):
            return {"error": "예약 엔진 주소 설정이 유효하지 않습니다."}
        try:
            response = httpx.request(
                method,
                f"{base}{path}",
                headers={
                    "Authorization": f"Bearer {self._user_token(__user__)}",
                    "X-OpenWebUI-User-ID": self._openwebui_user_id(__user__),
                },
                timeout=15,
                allow_redirects=False,
                **kwargs,
            )
        except (httpx.HTTPError, ValueError):
            return {"error": "예약 엔진에 연결하지 못했습니다. 예약은 생성되지 않았습니다."}
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail", "")
            except (ValueError, AttributeError):
                detail = ""
            return {"error": "예약 요청을 처리하지 못했습니다.", "status_code": response.status_code,
                    "detail": detail}
        try:
            return response.json()
        except ValueError:
            return {"error": "예약 엔진 응답을 해석하지 못했습니다."}

    def reservation_analyze_request(
        self,
        text: str,
        __user__: dict,
        reservation_type: str | None = None,
        collected_information: dict | None = None,
    ) -> Any:
        """Analyze a booking request and return missing fields/questions. This never creates a booking."""
        payload = {"text": text, "collected_information": collected_information or {}}
        if reservation_type:
            payload["reservation_type"] = reservation_type
        return self._request("POST", "/api/v1/assistant/reservations/analyze", __user__, json=payload)

    def reservation_search_providers(
        self,
        reservation_type: str,
        __user__: dict,
        query: str | None = None,
        region: str | None = None,
        rail_request: dict | None = None,
    ) -> Any:
        """Search public provider directories or rail run plans; this never books."""
        payload: dict[str, Any] = {"reservation_type": reservation_type}
        if query is not None:
            payload["query"] = query
        if region is not None:
            payload["region"] = region
        if rail_request is not None:
            payload["rail_request"] = rail_request
        return self._request(
            "POST", "/api/v1/assistant/providers/search", __user__, json=payload
        )

    @staticmethod
    def _selection_request_details(
        reservation_type: str,
        reservation_details: dict,
        provider_selection: dict | None,
    ) -> dict:
        details = dict(reservation_details)
        if not isinstance(provider_selection, dict):
            return details
        name_field = {
            "hotel": "hotel_name",
            "restaurant": "restaurant_name",
            "hospital": "hospital_name",
        }.get(reservation_type)
        if name_field and isinstance(provider_selection.get("name"), str):
            details.setdefault(name_field, provider_selection["name"])
        if reservation_type in {"rail_korail", "rail_srt"}:
            selected_data = provider_selection.get("selected_data")
            search_context = (
                selected_data.get("search_context")
                if isinstance(selected_data, dict)
                else None
            )
            if isinstance(search_context, dict):
                for field in ("origin", "destination", "travel_date"):
                    if field in search_context:
                        details.setdefault(field, search_context[field])
        return details

    @staticmethod
    def _selection_confirmation_text(
        reservation_type: str, selection: dict | None
    ) -> str:
        if not isinstance(selection, dict):
            return ""

        def display(value: Any) -> str:
            if not isinstance(value, str):
                return ""
            value = " ".join(value.split())
            for character in "`*_~|<>[]":
                value = value.replace(character, "")
            return value[:240]

        lines = [
            "선택한 검색 결과 (출처·연락처 미검증, 관리자 확인 필요):",
            f"- 업체/결과: {display(selection.get('name'))}",
        ]
        if selection.get("address"):
            lines.append(f"- 주소: {display(selection.get('address'))}")
        if selection.get("telephone"):
            lines.append(f"- 검색된 업체 전화번호(미검증): {display(selection.get('telephone'))}")
        for field, label in (
            ("directory_url", "디렉터리 페이지"),
            ("homepage_url", "업체 홈페이지"),
        ):
            value = selection.get(field)
            if isinstance(value, str) and value.startswith("https://"):
                try:
                    parsed = urlsplit(value)
                except ValueError:
                    continue
                if parsed.hostname and not parsed.username and not parsed.password:
                    lines.append(f"- {label}: {value[:500]}")
        if reservation_type == "rail_korail":
            lines.append("- Korail 공식 사이트: https://www.korail.com")
            selected_data = selection.get("selected_data")
            record = selected_data.get("record") if isinstance(selected_data, dict) else None
            if isinstance(record, dict):
                lines.append("- 선택한 공개 운행계획 정보:")
                for key, value in list(record.items())[:12]:
                    lines.append(f"  - {display(str(key))}: {display(str(value))}")
        lines.append("- 검색 결과는 예약 가능 여부나 예약 완료를 뜻하지 않습니다.")
        return "\n".join(lines)

    @staticmethod
    def _intake_confirmation_text(analysis: dict) -> str:
        intake = analysis.get("intake_form")
        if not isinstance(intake, dict):
            return ""
        fields = (
            ("search_result_source", "검색 출처"),
            ("requested_date", "희망 날짜"),
            ("requested_time", "희망 시간"),
            ("party_size", "인원"),
        )
        lines = [
            f"- {label}: {intake[field]}"
            for field, label in fields
            if intake.get(field) not in (None, "")
        ]
        lines.append("- 예상 비용: 확인되지 않음")
        if intake.get("phone_call_required"):
            lines.append("- 다음 단계: 관리자 검토 후 전화 또는 수동 예약 채널 확인")
        else:
            lines.append("- 다음 단계: 공식 예약 채널에서 별도 확인 필요")
        return "\n".join(lines)

    async def reservation_create_request(
        self,
        text: str,
        reservation_type: str,
        service_name: str,
        reservation_details: dict,
        idempotency_key: str,
        __user__: dict,
        provider_selection: dict | None = None,
        __event_call__=None,
    ) -> Any:
        """Show a native confirmation dialog, then submit a request (not a completed booking)."""
        if __event_call__ is None:
            return {"error": "대화 UI에서 사용자 확인을 받을 수 없어 예약 요청을 접수하지 않았습니다."}
        request_details = self._selection_request_details(
            reservation_type, reservation_details, provider_selection
        )
        analysis_information = dict(request_details)
        if isinstance(provider_selection, dict) and isinstance(
            provider_selection.get("source"), str
        ):
            analysis_information["search_result_source"] = provider_selection["source"]
        if isinstance(provider_selection, dict) and isinstance(
            provider_selection.get("telephone"), str
        ):
            analysis_information["provider_contact_candidate"] = provider_selection["telephone"]
        analysis = self._request(
            "POST",
            "/api/v1/assistant/reservations/analyze",
            __user__,
            json={
                "text": text,
                "reservation_type": reservation_type,
                "collected_information": analysis_information,
            },
        )
        if not isinstance(analysis, dict) or not analysis.get("ready_for_confirmation"):
            return analysis
        summary = analysis.get("summary") or "예약 요청"
        selection_summary = self._selection_confirmation_text(
            reservation_type, provider_selection
        )
        intake_summary = self._intake_confirmation_text(analysis)
        confirmation = await __event_call__(
            {
                "type": "confirmation",
                "data": {
                    "title": "예약 요청 접수 확인",
                    "message": (
                        f"{summary}\n\n{selection_summary}\n\n"
                        f"{intake_summary}\n\n"
                        "이 요청은 관리자 검토 대기 상태로 접수됩니다. "
                        "외부 예약, 전화, 결제는 아직 실행되지 않습니다."
                    ),
                },
            }
        )
        if confirmation is not True and not (
            isinstance(confirmation, dict) and confirmation.get("confirmed") is True
        ):
            return {"cancelled": True, "message": "사용자 확인이 없어 예약 요청을 접수하지 않았습니다."}
        payload = {
            "text": text,
            "reservation_type": reservation_type,
            "service_name": (
                provider_selection.get("name")
                if isinstance(provider_selection, dict)
                and reservation_type in {"hotel", "restaurant", "hospital"}
                else service_name
            ),
            "reservation_details": request_details,
            "confirmed": True,
            "idempotency_key": idempotency_key,
        }
        if provider_selection is not None:
            payload["provider_selection"] = provider_selection
        return self._request("POST", "/api/v1/assistant/reservations", __user__, json=payload)

    def reservation_list(self, __user__: dict, limit: int = 50, offset: int = 0) -> Any:
        """List only reservations belonging to the authenticated user."""
        return self._request(
            "GET", "/api/v1/assistant/reservations", __user__,
            params={"limit": limit, "offset": offset}
        )

    def reservation_get_details(self, reservation_id: str, __user__: dict) -> Any:
        """Get a reservation owned by the authenticated user."""
        return self._request(
            "GET", f"/api/v1/assistant/reservations/{quote(reservation_id, safe='')}", __user__
        )

    def reservation_get_status(self, reservation_id: str, __user__: dict) -> Any:
        """Get the owner-visible status of a reservation."""
        return self._request(
            "GET", f"/api/v1/assistant/reservations/{quote(reservation_id, safe='')}/status", __user__
        )

    def reservation_get_history(self, reservation_id: str, __user__: dict) -> Any:
        """Get the owner's event history; administrator-only event fields are filtered by the API."""
        return self._request(
            "GET", f"/api/v1/assistant/reservations/{quote(reservation_id, safe='')}/events", __user__
        )

    def reservation_get_phone_call_result(
        self, reservation_id: str, __user__: dict
    ) -> Any:
        """Get the owner's phone-call outcome without exposing provider credentials or call SID."""
        return self._request(
            "GET",
            f"/api/v1/assistant/reservations/{quote(reservation_id, safe='')}/phone-call",
            __user__,
        )

    def reservation_cancel_request(self, reservation_id: str, __user__: dict, note: str = "") -> Any:
        """Request cancellation for an owned reservation. This does not claim cancellation completed."""
        return self._request(
            "POST",
            f"/api/v1/assistant/reservations/{quote(reservation_id, safe='')}/cancel-request",
            __user__,
            json={"note": note},
        )
