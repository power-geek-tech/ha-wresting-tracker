"""Wrestler profiles are fetched on demand with reusable photo credits."""

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.wrestling_events.profiles import WrestlerProfiles

DIRECTORY = "https://wrestlingdb.org/api/wrestlers/"
COMMONS = "https://commons.wikimedia.org/w/api.php"


async def test_exact_alias_uses_credited_photo_without_result_content(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(
        DIRECTORY,
        params={"page": "1"},
        json={
            "results": [
                {
                    "id": 72,
                    "name": "Randy Savage",
                    "aliases": "Macho Man, Randy Poffo",
                    "debut_year": 1973,
                    "about": "Unrequested result material",
                    "image_url": "https://upload.wikimedia.org/wikipedia/commons/1/1e/Randy_Savage_1986.jpg",
                }
            ],
            "next": "https://wrestlingdb.org/api/wrestlers/?page=2",
        },
    )
    aioclient_mock.get(
        DIRECTORY,
        params={"page": "2"},
        json={
            "results": [{"id": 85, "name": "Hulk Hogan", "aliases": "Hulkster"}],
            "next": None,
        },
    )
    aioclient_mock.get(
        COMMONS,
        json={
            "query": {
                "pages": [
                    {
                        "title": "File:Randy Savage 1986.jpg",
                        "imageinfo": [
                            {
                                "thumburl": "https://thumb.wikimedia.org/wikipedia/commons/thumb/savage.jpg",
                                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Randy_Savage_1986.jpg",
                                "extmetadata": {
                                    "Artist": {"value": "<a>Rob DiCaterino</a>"},
                                    "LicenseShortName": {"value": "CC BY 2.0"},
                                    "LicenseUrl": {
                                        "value": "https://creativecommons.org/licenses/by/2.0/"
                                    },
                                },
                            }
                        ],
                    }
                ]
            }
        },
    )
    profiles = WrestlerProfiles(async_get_clientsession(hass))
    result = await profiles.async_get("Macho Man (c)")
    assert result["name"] == "Randy Savage"
    assert result["debut_year"] == 1973
    assert result["source"] == "https://wrestlingdb.org/wrestlers/72/"
    assert result["portrait"]["author"] == "Rob DiCaterino"
    assert "Unrequested result material" not in str(result)
    assert await profiles.async_get("Randy Savage") == result
    assert aioclient_mock.call_count == 3


async def test_ambiguous_alias_never_guesses(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(
        DIRECTORY,
        json={
            "results": [
                {"id": 1, "name": "First Wrestler", "aliases": "The Champion"},
                {"id": 2, "name": "Second Wrestler", "aliases": "The Champion"},
            ],
            "next": None,
        },
    )
    profiles = WrestlerProfiles(async_get_clientsession(hass))
    assert await profiles.async_get("The Champion") == {"status": "not_found"}
    assert aioclient_mock.call_count == 1
