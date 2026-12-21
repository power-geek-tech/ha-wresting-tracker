"""Logos of individual shows (Raw, SmackDown, Dynamite…), from Wikimedia Commons.

TheSportsDB has one league per promotion, so it only has the promotion's
logo. The logos of the shows themselves come from Wikimedia Commons, where
each file has a license and an author. They are not copied into this
repository: dashboards load them from Commons, at a standard thumbnail width.

Curated on 2026-12-21 from Wikidata's "logo image" (P154) of each TV program,
keeping the current logo (preferred rank or latest start date). An outdated
logo is left out on purpose (Saturday Night's Main Event's is from 2006, Royal
Rumble's from 2015): a show without an entry keeps the promotion's logo.

Every logo is a trademark of its owner. It is shown only to identify the show.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from urllib.parse import quote

COMMONS_FILE_URL = "https://commons.wikimedia.org/wiki/Special:FilePath/{file}?width={width}"
COMMONS_PAGE_URL = "https://commons.wikimedia.org/wiki/File:{file}"
# A standard Commons thumbnail step: enough for a ~140 px logo on a 2x screen.
LOGO_WIDTH = 330


@dataclass(frozen=True, slots=True)
class ShowLogo:
    """A show logo on Wikimedia Commons."""

    key: str
    promotion: str
    label: str
    file: str
    license: str
    license_url: str | None
    author: str
    # Normalized series names this logo is for (see normalize_series).
    series: tuple[str, ...] = ()
    # Or: a pattern on the show name (events that are not numbered series).
    name_pattern: str | None = None

    @property
    def url(self) -> str:
        """Thumbnail URL (Commons redirects it to the rendered PNG/JPEG)."""
        return COMMONS_FILE_URL.format(file=quote(self.file.replace(" ", "_")), width=LOGO_WIDTH)

    @property
    def page(self) -> str:
        """The file's page on Commons (license, author, history)."""
        return COMMONS_PAGE_URL.format(file=quote(self.file.replace(" ", "_")))

    def credit(self) -> dict[str, str | None]:
        """Attribution, as the license asks."""
        return {
            "title": self.file,
            "author": self.author,
            "license": self.license,
            "license_url": self.license_url,
            "source": self.page,
        }


SHOW_LOGOS: tuple[ShowLogo, ...] = (
    ShowLogo(
        key="wwe_raw",
        promotion="wwe",
        label="WWE Raw",
        file="WWE RAW Logo 2025.svg",
        license="Public domain",
        license_url=None,
        author="WWE",
        series=("raw",),
    ),
    ShowLogo(
        key="wwe_smackdown",
        promotion="wwe",
        label="WWE SmackDown",
        file="WWE SmackDown (2024) Logo.svg",
        license="Public domain",
        license_url=None,
        author="AJKelley",
        series=("smackdown",),
    ),
    ShowLogo(
        key="wwe_nxt",
        promotion="wwe",
        label="WWE NXT",
        file="WWE NXT 2024 Logo.svg",
        license="Public domain",
        license_url=None,
        author="AJKelley",
        series=("nxt",),
    ),
    ShowLogo(
        key="wwe_main_event",
        promotion="wwe",
        label="WWE Main Event",
        file="WWE Main Event 2026.png",
        license="Public domain",
        license_url=None,
        author="WWE",
        series=("main event",),
    ),
    ShowLogo(
        key="wwe_wrestlemania",
        promotion="wwe",
        label="WrestleMania",
        file="Wrestlemania Neutral Logo.svg",
        license="CC BY-SA 3.0",
        license_url="https://creativecommons.org/licenses/by-sa/3.0",
        author="Selezen (English Wikipedia)",
        name_pattern=r"^wrestlemania\b",
    ),
    ShowLogo(
        key="aew_dynamite",
        promotion="aew",
        label="AEW Dynamite",
        file="AEW Dynamite logo (simplified).jpg",
        license="CC BY-SA 4.0",
        license_url="https://creativecommons.org/licenses/by-sa/4.0",
        author="Nakita Kelley",
        series=("dynamite",),
    ),
    ShowLogo(
        key="tna_impact",
        promotion="tna",
        label="TNA iMPACT!",
        file="TNA Impact! 2024.png",
        license="Public domain",
        license_url=None,
        author="DarkVoidPictures",
        # TheSportsDB writes "TNA iMPACT #1" and "TNA Thursday Night iMPACT #1".
        series=("tna impact", "tna thursday night impact", "impact"),
    ),
)

_PUNCTUATION_RE = re.compile(r"[^\w\s]")
_SPACES_RE = re.compile(r"\s+")


def normalize_series(value: str) -> str:
    """Case, punctuation and spacing do not matter: "TNA iMPACT!" -> "tna impact"."""
    return _SPACES_RE.sub(" ", _PUNCTUATION_RE.sub(" ", value.casefold())).strip()


_BY_SERIES: dict[tuple[str, str], ShowLogo] = {
    (logo.promotion, series): logo for logo in SHOW_LOGOS for series in logo.series
}
_BY_NAME: tuple[tuple[str, re.Pattern[str], ShowLogo], ...] = tuple(
    (logo.promotion, re.compile(logo.name_pattern, re.IGNORECASE), logo)
    for logo in SHOW_LOGOS
    if logo.name_pattern
)


def logo_for(promotion: str, series: str | None, name: str) -> ShowLogo | None:
    """The logo of a show, or None when it has none (use the promotion's)."""
    if series:
        logo = _BY_SERIES.get((promotion, normalize_series(series)))
        if logo:
            return logo
    for owner, pattern, logo in _BY_NAME:
        if owner == promotion and pattern.search(name):
            return logo
    return None
