from __future__ import annotations

import httpx


class TelegramDeliveryError(RuntimeError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class TelegramBotClient:
    def __init__(self, bot_token: str, timeout_seconds: float = 10):
        if not bot_token:
            raise TelegramDeliveryError("telegram_not_configured")
        self._base_url = f"https://api.telegram.org/bot{bot_token}"
        self._timeout_seconds = timeout_seconds

    async def deliver(self, action: str, payload: dict) -> None:
        if action not in {"send_message", "answer_callback_query"}:
            raise TelegramDeliveryError("unsupported_telegram_action")
        try:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                response = await client.post(
                    f"{self._base_url}/{self._method(action)}",
                    json=payload,
                )
                if response.status_code >= 500:
                    raise TelegramDeliveryError("telegram_service_unavailable")
                if response.status_code >= 400:
                    raise TelegramDeliveryError("telegram_request_rejected")
                try:
                    result = response.json()
                except ValueError:
                    raise TelegramDeliveryError("invalid_telegram_response") from None
                if not isinstance(result, dict) or result.get("ok") is not True:
                    raise TelegramDeliveryError("telegram_delivery_rejected")
        except httpx.HTTPError:
            raise TelegramDeliveryError("telegram_network_error") from None

    @staticmethod
    def _method(action: str) -> str:
        return {
            "send_message": "sendMessage",
            "answer_callback_query": "answerCallbackQuery",
        }[action]
