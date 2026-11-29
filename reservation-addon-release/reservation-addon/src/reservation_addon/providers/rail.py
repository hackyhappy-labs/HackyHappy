from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx

from ..domain.models import RailSeatPreference


class RailProvider(StrEnum):
    KORAIL = "korail"
    SR = "srt"


@dataclass(frozen=True)
class TimetableQuery:
    origin: str
    destination: str
    travel_date: date
    departure_time: time | None = None
    passengers: int = 1
    seat_preference: RailSeatPreference = RailSeatPreference.ANY


@dataclass(frozen=True)
class TrainOption:
    provider: RailProvider
    train_number: str
    origin: str
    destination: str
    departure_at: datetime
    arrival_at: datetime
    source: str
    passengers: int = 1
    seat_preference: RailSeatPreference = RailSeatPreference.ANY


class TimetableProvider(Protocol):
    async def search(self, query: TimetableQuery) -> list[TrainOption | dict[str, Any]]: ...


class TimetableProviderError(RuntimeError):
    """A configured timetable source returned an unusable response."""


class MockTimetableProvider:
    """Deterministic local fixture; never represents live inventory."""

    def __init__(self, provider: RailProvider):
        self.provider = provider

    async def search(self, query: TimetableQuery) -> list[TrainOption]:
        base = datetime.combine(query.travel_date, query.departure_time or time(9))
        code = "K" if self.provider == RailProvider.KORAIL else "S"
        return [
            TrainOption(
                provider=self.provider,
                train_number=f"{code}MOCK001",
                origin=query.origin,
                destination=query.destination,
                departure_at=base,
                arrival_at=base + timedelta(hours=3),
                source="mock",
                passengers=query.passengers,
                seat_preference=query.seat_preference,
            )
        ]


class KorailRunPlanProvider:
    """Read-only Korail passenger run-plan query using the public Data.go.kr API."""

    def __init__(
        self,
        endpoint: str,
        service_key: str,
        client: httpx.AsyncClient | None = None,
    ):
        parsed_endpoint = urlparse(endpoint)
        if (
            parsed_endpoint.scheme != "https"
            or not parsed_endpoint.hostname
            or parsed_endpoint.username is not None
            or parsed_endpoint.password is not None
        ):
            raise ValueError("Korail timetable endpoint must use HTTPS")
        self.endpoint = endpoint
        self.service_key = service_key
        self.client = client

    async def search(self, query: TimetableQuery) -> list[dict]:
        params = {
            "serviceKey": self.service_key,
            "pageNo": 1,
            "numOfRows": 100,
            "returnType": "JSON",
            "cond[run_ymd::GTE]": query.travel_date.strftime("%Y%m%d"),
            "cond[run_ymd::LTE]": query.travel_date.strftime("%Y%m%d"),
            "cond[dptre_stn_nm::EQ]": query.origin,
            "cond[arvl_stn_nm::EQ]": query.destination,
        }
        try:
            if self.client is not None:
                response = await self.client.get(self.endpoint, params=params)
                response.raise_for_status()
                payload = response.json()
            else:
                async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
                    response = await client.get(self.endpoint, params=params)
                    response.raise_for_status()
                    payload = response.json()
        except (httpx.HTTPError, ValueError):
            raise TimetableProviderError("Korail run-plan lookup failed") from None

        try:
            body = payload["response"]["body"]
            items = body.get("items", {}).get("item", [])
        except (KeyError, TypeError, AttributeError) as exc:
            raise TimetableProviderError("Korail run-plan response is invalid") from exc

        if items == {}:
            items = []
        if isinstance(items, dict):
            items = [items]
        if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
            raise TimetableProviderError("Korail run-plan response is invalid")
        return items


class OfficialTimetableBoundary:
    """HTTP boundary for an operator-approved timetable feed; no booking methods exist."""

    def __init__(self, provider: RailProvider, endpoint: str, client: httpx.AsyncClient | None = None):
        if not endpoint.startswith("https://"):
            raise ValueError("Official timetable endpoint must use HTTPS")
        self.provider = provider
        self.endpoint = endpoint
        self.client = client or httpx.AsyncClient(timeout=10.0, follow_redirects=False)

    async def search(self, query: TimetableQuery) -> list[TrainOption]:
        """Query an approved feed. Mapping stays explicit until official schema is supplied."""
        response = await self.client.get(
            self.endpoint,
            params={
                "origin": query.origin,
                "destination": query.destination,
                "date": query.travel_date.isoformat(),
            },
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("trains"), list):
            raise ValueError("Timetable feed must return an object containing a trains list")
        # Feed-specific normalization is deliberately not guessed without an approved schema.
        if payload["trains"]:
            raise ValueError("Configure a provider-specific schema mapper before using live feed data")
        return []
