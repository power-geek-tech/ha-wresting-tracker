"""On-demand wrestler profiles and credited Wikimedia Commons portraits."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from html.parser import HTMLParser
import logging
import re
from time import monotonic
from typing import Any
from urllib.parse import unquote, urlsplit

import aiohttp

_LOGGER = logging.getLogger(__name__)
_OWDB = "https://wrestlingdb.org"
_COMMONS = "https://commons.wikimedia.org"
_WIKIDATA = "https://www.wikidata.org"
_USER_AGENT = "WrestlingTracker/0.5 (https://github.com/power-geek-tech/ha-wrestling-tracker)"
_DAY = 86400
_LICENSE = re.compile(
    r"https://creativecommons\.org/(?:licenses/(?:by|by-sa)/[1-4]\.0|publicdomain/zero/1\.0)"
    r"(?:/(?:deed(?:\.[a-z]+)?)?)?$",
    re.IGNORECASE,
)
_UPLOAD_HOSTS = {"upload.wikimedia.org", "thumb.wikimedia.org"}


def _https_path(value: Any, hosts: set[str]) -> str:
    if isinstance(value, str) and len(value) < 1500:
        try:
            url = urlsplit(value)
        except ValueError:
            return ""
        if url.scheme == "https" and url.netloc.casefold() in hosts:
            return url.path
    return ""


def _name(value: str) -> str:
    value = re.sub(r"\s*\((?:c|champion)\)\s*$", "", value.strip(), flags=re.IGNORECASE)
    return " ".join(value.casefold().split())


class _CreditText(HTMLParser):
    """Convert Commons attribution markup to displayable plain text."""

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _text(value: Any, limit: int = 120) -> str:
    return " ".join(value.split())[:limit] if isinstance(value, str) else ""


def _portrait(data: dict[str, Any]) -> dict[str, str] | None:
    pages = data.get("query", {}).get("pages", [])
    if not pages or not (images := pages[0].get("imageinfo")):
        return None
    image = images[0]
    metadata = image.get("extmetadata", {})

    def value(key: str) -> str:
        return _text(metadata.get(key, {}).get("value"), 1500)

    author = _CreditText()
    author.feed(value("Attribution") or value("Artist"))
    credit = _text("".join(author.parts), 300)
    license_url = value("LicenseUrl")
    license_name = value("LicenseShortName")
    source = image.get("descriptionurl")
    url = image.get("thumburl")
    if (
        not credit
        or not license_name
        or not _LICENSE.fullmatch(license_url)
        or value("Restrictions")
        or not _https_path(source, {"commons.wikimedia.org"}).startswith("/wiki/File:")
        or not _https_path(url, _UPLOAD_HOSTS).startswith("/wikipedia/commons/")
    ):
        return None
    return {
        "url": url,
        "author": credit,
        "license": license_name,
        "license_url": license_url,
        "title": _text(pages[0].get("title"), 200).removeprefix("File:"),
        "source": source,
    }


class WrestlerProfiles:
    """Fetch the public directory only after a profile is requested."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._session = session
        self._lock = asyncio.Lock()
        self._refresh_after = 0.0
        self._directory: dict[str, list[dict[str, Any]]] = {}
        self._aliases: dict[str, list[dict[str, Any]]] = {}
        self._portraits: dict[int, tuple[float, dict[str, str] | None]] = {}

    async def _json(self, url: str, params: dict[str, str]) -> dict[str, Any] | None:
        try:
            async with self._session.get(
                url,
                params=params,
                headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
                timeout=aiohttp.ClientTimeout(total=6),
                allow_redirects=False,
            ) as response:
                if response.status != 200:
                    _LOGGER.debug("Wrestler profile lookup HTTP %s from %s", response.status, url)
                    return None
                value = await response.json()
                return value if isinstance(value, dict) else None
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            _LOGGER.debug("Wrestler profile source unavailable at %s: %s", url, type(err).__name__)
            return None

    async def _refresh(self, now: float) -> None:
        if now < self._refresh_after:
            return
        self._refresh_after = now + 900
        directory = defaultdict(list)
        aliases = defaultdict(list)
        for page in range(1, 11):
            result = await self._json(f"{_OWDB}/api/wrestlers/", {"page": str(page)})
            if result is None or not isinstance(result.get("results"), list):
                return
            for row in result["results"]:
                if not isinstance(row, dict) or type(row.get("id")) is not int:
                    continue
                name = _text(row.get("name"))
                if not name:
                    continue
                profile = {
                    "id": row["id"],
                    "name": name,
                    "aliases": [
                        alias
                        for alias in (
                            _text(part) for part in _text(row.get("aliases"), 900).split(",")
                        )
                        if alias
                    ],
                    "debut_year": row.get("debut_year"),
                    "image": row.get("image_url"),
                    "wiki": row.get("wikipedia_url"),
                }
                directory[_name(name)].append(profile)
                for alias in {_name(alias) for alias in profile["aliases"]} - {_name(name)}:
                    aliases[alias].append(profile)
            if not result.get("next"):
                break
        else:
            # Partial directories cannot disambiguate an alias across all pages.
            return
        self._directory = dict(directory)
        self._aliases = dict(aliases)
        self._refresh_after = now + _DAY
        self._portraits.clear()

    async def _photo(self, row: dict[str, Any]) -> dict[str, str] | None:
        image_path = _https_path(row["image"], {"upload.wikimedia.org"})
        title = (
            unquote(image_path.rsplit("/", 1)[-1])
            if image_path.startswith("/wikipedia/commons/") and "/thumb/" not in image_path
            else ""
        )
        wiki_path = _https_path(row["wiki"], {"en.wikipedia.org"})
        if not title and wiki_path.startswith("/wiki/"):
            response = await self._json(
                f"{_WIKIDATA}/w/api.php",
                {
                    "action": "wbgetentities",
                    "sites": "enwiki",
                    "titles": unquote(wiki_path.removeprefix("/wiki/")),
                    "props": "claims",
                    "format": "json",
                },
            )
            entities = (response or {}).get("entities", {})
            entity = next(iter(entities.values()), {}) if len(entities) == 1 else {}
            images = entity.get("claims", {}).get("P18", [])
            for image in images:
                snak = image.get("mainsnak", {})
                if image.get("rank") != "deprecated" and snak.get("datatype") == "commonsMedia":
                    title = snak.get("datavalue", {}).get("value")
                    break
        if not isinstance(title, str) or not title or len(title) > 300 or "|" in title:
            return None
        response = await self._json(
            f"{_COMMONS}/w/api.php",
            {
                "action": "query",
                "format": "json",
                "formatversion": "2",
                "prop": "imageinfo",
                "iiprop": "url|extmetadata",
                "iiextmetadatafilter": (
                    "Artist|Attribution|LicenseShortName|LicenseUrl|Restrictions"
                ),
                "iiurlwidth": "320",
                "titles": f"File:{title}",
            },
        )
        return _portrait(response) if response else None

    async def async_get(self, name: str) -> dict[str, Any]:
        """Resolve only an exact ring name or an unambiguous exact alias."""
        async with self._lock:
            now = monotonic()
            await self._refresh(now)
            key = _name(name)
            matches = self._directory.get(key) or self._aliases.get(key, [])
            if len(matches) != 1:
                return {"status": "unavailable" if not self._directory else "not_found"}
            row = matches[0]
            wrestler_id = row["id"]
            cached = self._portraits.get(wrestler_id)
            if cached is None or now >= cached[0]:
                portrait = await self._photo(row)
                self._portraits[wrestler_id] = (now + (_DAY if portrait else 900), portrait)
            else:
                portrait = cached[1]
            debut = row["debut_year"]
            return {
                "status": "ok",
                "name": row["name"],
                "aliases": row["aliases"],
                "debut_year": debut if type(debut) is int and 1800 <= debut <= 2100 else None,
                "source": f"{_OWDB}/wrestlers/{wrestler_id}/",
                "portrait": portrait,
            }
