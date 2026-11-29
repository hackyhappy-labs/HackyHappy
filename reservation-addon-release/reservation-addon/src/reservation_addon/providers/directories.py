from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from contextlib import asynccontextmanager
from html import unescape
from typing import Any

import httpx


NAVER_LOCAL_SEARCH_URL = "https://openapi.naver.com/v1/search/local.json"
HIRA_HOSPITAL_SEARCH_URL = (
    "https://apis.data.go.kr/B551182/hospInfoServicev2/getHospBasisList"
)


class DirectoryProviderError(RuntimeError):
    """A configured public directory returned an unusable response."""


class NaverLocalSearchProvider:
    def __init__(
        self,
        client_id: str,
        client_secret: str,
        client: httpx.AsyncClient | None = None,
    ):
        self.client_id = client_id
        self.client_secret = client_secret
        self.client = client

    async def search(self, query: str, *, display: int = 5) -> list[dict[str, Any]]:
        try:
            async with _http_client(self.client) as client:
                response = await client.get(
                    NAVER_LOCAL_SEARCH_URL,
                    params={"query": query, "display": min(max(display, 1), 5)},
                    headers={
                        "X-Naver-Client-Id": self.client_id,
                        "X-Naver-Client-Secret": self.client_secret,
                    },
                )
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError):
            raise DirectoryProviderError("Naver local search failed") from None

        items = payload.get("items") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            raise DirectoryProviderError("Naver local search response is invalid")
        if not all(isinstance(item, dict) for item in items):
            raise DirectoryProviderError("Naver local search response is invalid")
        return [
            {
                "name": _strip_html(item.get("title")),
                "category": _strip_html(item.get("category")),
                "description": _strip_html(item.get("description")),
                "address": item.get("address", ""),
                "road_address": item.get("roadAddress", ""),
                "source_url": item.get("link", ""),
            }
            for item in items
        ]


class HiraHospitalDirectoryProvider:
    def __init__(
        self,
        service_key: str,
        client: httpx.AsyncClient | None = None,
    ):
        self.service_key = service_key
        self.client = client

    async def search(self, hospital_name: str, *, page: int = 1, rows: int = 5) -> list[dict[str, Any]]:
        try:
            async with _http_client(self.client) as client:
                response = await client.get(
                    HIRA_HOSPITAL_SEARCH_URL,
                    params={
                        "ServiceKey": self.service_key,
                        "pageNo": page,
                        "numOfRows": min(max(rows, 1), 10),
                        "yadmNm": hospital_name,
                    },
                )
                response.raise_for_status()
                if "json" in response.headers.get("content-type", "").casefold():
                    payload = response.json()
                    items = _hira_json_items(payload)
                else:
                    items = _hira_xml_items(response.text)
        except (httpx.HTTPError, ValueError, ET.ParseError):
            raise DirectoryProviderError("HIRA hospital directory search failed") from None

        if isinstance(items, dict):
            items = [items]
        if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
            raise DirectoryProviderError("HIRA hospital directory response is invalid")

        return [
            {
                "name": item.get("yadmNm", ""),
                "address": item.get("addr", ""),
                "telephone": item.get("telno", ""),
                "homepage": item.get("hospUrl", ""),
                "provider_id": item.get("ykiho", ""),
            }
            for item in items
        ]


def _hira_json_items(payload: Any) -> Any:
    try:
        body = payload["response"]["body"]
        items = body.get("items", {})
        if not items:
            return []
        if isinstance(items, dict):
            result = items.get("item", [])
            return [] if result in (None, "") else result
        raise DirectoryProviderError("HIRA hospital directory response is invalid")
    except (KeyError, TypeError, AttributeError) as exc:
        raise DirectoryProviderError("HIRA hospital directory response is invalid") from exc


def _hira_xml_items(payload: str) -> list[dict[str, str]]:
    root = ET.fromstring(payload)
    result_code = _xml_value(root, "resultCode")
    if result_code and result_code != "00":
        raise DirectoryProviderError("HIRA hospital directory search failed")
    items_container = next(
        (node for node in root.iter() if _local_name(node.tag) == "items"),
        None,
    )
    if items_container is None:
        raise DirectoryProviderError("HIRA hospital directory response is invalid")
    items = [node for node in items_container if _local_name(node.tag) == "item"]
    return [
        {
            _local_name(child.tag): child.text or ""
            for child in item
        }
        for item in items
    ]


def _xml_value(root: ET.Element, name: str) -> str | None:
    return next(
        (
            node.text
            for node in root.iter()
            if _local_name(node.tag) == name and node.text is not None
        ),
        None,
    )


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


@asynccontextmanager
async def _http_client(client: httpx.AsyncClient | None):
    if client is not None:
        yield client
    else:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as managed_client:
            yield managed_client


def _strip_html(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    # Naver documents HTML tags around matching terms; remove markup, not text.
    return unescape(re.sub(r"<[^>]*>", "", value))
