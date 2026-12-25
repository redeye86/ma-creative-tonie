"""Tests of the page of the plugin: its files, its commands, its texts and the menu action."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp import web
from music_assistant_models.media_items import Album, Artist, ProviderMapping

from music_assistant.providers.creative_tonie import page as page_module
from music_assistant.providers.creative_tonie.library import ImageTokens, Library
from tests.test_provider import (  # the own-sources rule of the provider tests applies here too
    KEY,
    FakeCloud,
    _chapter,
    _provider,
    _track,
    usable_sources,  # noqa: F401
)

GERMAN = {
    "provider.creative_tonie.errors.draft_changed": "Der Entwurf wurde inzwischen geändert.",
    "provider.creative_tonie.page_texts.title": "Kreativ-Tonies",
}


def _request(
    method: str = "GET",
    query: dict[str, str] | None = None,
    body: Any = None,
    language: str = "de-DE,de;q=0.9,en;q=0.8",
) -> Any:
    """Stand in for a request of the page."""
    text = body if isinstance(body, str) else json.dumps(body)
    return SimpleNamespace(
        method=method,
        query=query or {},
        headers={"Accept-Language": language},
        text=AsyncMock(return_value=text),
    )


async def _page_provider(**kwargs: Any) -> Any:
    """Return a provider whose server knows a few German texts."""
    prov = await _provider(
        FakeCloud([_chapter("c1", "Lullaby", 100), _chapter("c2", "Story", 200)]), **kwargs
    )

    def translation(
        key: str,
        locale: str | None = None,
        owner: str | None = None,
        params: Any = None,  # noqa: ARG001 - the server passes it by name
    ) -> str | None:
        if not (locale or "").startswith("de"):
            return None
        full = key if key.startswith("provider.") else f"{owner}.{key}"
        return GERMAN.get(full)

    prov.mass.translations.ensure_locale_loaded = AsyncMock()
    prov.mass.translations.get_translation = MagicMock(side_effect=translation)
    prov.mass.get_providers = MagicMock(return_value=[])
    return prov


def _json(response: web.Response) -> Any:
    assert response.text is not None
    return json.loads(response.text)


async def test_the_page_comes_as_one_document() -> None:
    """The frame of the app only runs inline scripts and styles: both are put into the page."""
    prov = await _page_provider()

    page = await prov.handle_page_request(_request(), "")

    assert page.content_type == "text/html"
    assert isinstance(page.body, bytes)
    assert b'src="app.js"' not in page.body
    assert b'href="style.css"' not in page.body
    assert b"function followChanges" in page.body
    assert b"--ma-background" in page.body
    for path in ("app.js", "style.css", "../provider.py", "web/app.js", "manifest.json", "api/x"):
        with pytest.raises(web.HTTPNotFound):
            await prov.handle_page_request(_request(), path)


async def test_the_tonies_and_a_draft_come_as_json() -> None:
    """The page reads the tonies, the own sources, the change number and a draft."""
    prov = await _page_provider()

    tonies = _json(await prov.handle_page_request(_request(), "api/tonies"))
    draft = _json(await prov.handle_page_request(_request(query={"tonie": KEY}), "api/draft"))

    assert tonies["active"] == KEY
    assert tonies["sources"] == []
    assert tonies["changes"] == 0
    assert [e["title"] for e in draft["entries"]] == ["Lullaby", "Story"]


async def test_an_edit_of_an_old_draft_answers_a_conflict_in_the_language_of_the_page() -> None:
    """The server refuses an outdated edit; the page gets 409 and the text in German."""
    prov = await _page_provider()
    draft = await prov.get_draft(KEY)
    body = {"tonie": KEY, "version": draft["version"] - 1, "entries": []}

    response = await prov.handle_page_request(_request("POST", body=body), "api/draft/update")

    assert response.status == 409
    assert _json(response) == {"error": "Der Entwurf wurde inzwischen geändert.", "conflict": True}
    # without German the English text
    response = await prov.handle_page_request(
        _request("POST", body=body, language="en"), "api/draft/update"
    )
    assert _json(response)["error"] == "The draft changed in the meantime"


@pytest.mark.parametrize(
    "body",
    [
        "no json",
        [],
        {"version": 1, "entries": []},
        {"tonie": KEY, "version": "1", "entries": []},
        {"tonie": KEY, "version": 1, "entries": {}},
        {"tonie": KEY, "version": 1, "entries": [], "tempo": "fast"},
    ],
)
async def test_a_mistyped_edit_is_refused(body: Any) -> None:
    """An edit that misses or mistypes a value answers 400 and changes nothing."""
    prov = await _page_provider()

    response = await prov.handle_page_request(_request("POST", body=body), "api/draft/update")

    assert response.status == 400
    assert (await prov.get_draft(KEY))["dirty"] is False


async def test_a_command_that_changes_the_draft_needs_a_post() -> None:
    """A link the page follows can not change a draft."""
    prov = await _page_provider()

    for path in ("api/draft/update", "api/save", "api/draft/discard"):
        with pytest.raises(web.HTTPNotFound):
            await prov.handle_page_request(_request(query={"tonie": KEY}), path)
    with pytest.raises(web.HTTPMethodNotAllowed):
        await prov.handle_page_request(_request("DELETE"), "api/save")


async def test_an_unknown_tonie_answers_not_found() -> None:
    """A draft of a tonie the account does not have answers 404."""
    prov = await _page_provider()

    response = await prov.handle_page_request(_request(query={"tonie": "h1/gone"}), "api/draft")

    assert response.status == 404


async def test_the_texts_come_in_the_language_of_the_browser() -> None:
    """The page gets its texts from the server, in the first language the browser asks for."""
    prov = await _page_provider()

    texts = _json(await prov.handle_page_request(_request(), "api/texts"))

    assert texts == {"title": "Kreativ-Tonies"}
    prov.mass.translations.ensure_locale_loaded.assert_awaited_with("de_DE")
    # each text of the page in strings.json is asked for
    asked = {call.args[0] for call in prov.mass.translations.get_translation.call_args_list}
    assert "provider.creative_tonie.page_texts.draft.save" in asked


@pytest.mark.parametrize(
    ("header", "locale"),
    [("de-DE,de;q=0.9", "de_DE"), ("nl", "nl"), ("*", None), ("", None), ("x/../y", None)],
)
def test_the_locale_is_the_first_language_of_the_browser(header: str, locale: str | None) -> None:
    """Only a plain language tag is taken."""
    assert page_module._locale(_request(language=header)) == locale


def test_the_language_the_page_sends_comes_first() -> None:
    """The app passes on no headers of the browser, so the page sends its language itself."""
    assert page_module._locale(_request(query={"lang": "de-AT"}, language="en")) == "de_AT"
    assert page_module._locale(_request(query={"lang": "x/y"}, language="en")) is None


async def test_a_page_waits_for_the_next_change() -> None:
    """Asking for changes answers at once when the page is behind, and else on the next one."""
    prov = await _page_provider()
    draft = await prov.get_draft(KEY)
    await prov.update_draft(KEY, draft["version"], draft["entries"][:1])

    assert await prov.wait_for_change(0) == 1

    waiting = asyncio.create_task(prov.wait_for_change(1))
    await asyncio.sleep(0)
    assert not waiting.done()
    await prov.discard_draft(KEY)
    assert await asyncio.wait_for(waiting, 1) == 2


async def test_asking_for_changes_gives_up_after_a_while(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without a change the answer is the same number, so the page asks again."""
    prov = await _page_provider()
    monkeypatch.setattr("music_assistant.providers.creative_tonie.provider.WAIT_TIMEOUT", 0.01)

    response = await prov.handle_page_request(_request(query={"seen": "0"}), "api/wait")

    assert _json(response) == {"seen": 0}


async def test_images_are_only_served_by_their_token() -> None:
    """The page can only ask for an image the plugin gave it a token for."""
    prov = await _page_provider()
    prov.mass.metadata.get_thumbnail = AsyncMock(return_value=b"\x89PNG....")
    token = prov.images.token("https://example.com/lion.png", "http")

    response = await prov.handle_page_request(_request(), f"img/{token}")

    assert response.content_type == "image/png"
    prov.mass.metadata.get_thumbnail.assert_awaited_with(
        "https://example.com/lion.png", "http", size=page_module.THUMB_SIZE
    )
    with pytest.raises(web.HTTPNotFound):
        await prov.handle_page_request(_request(), "img/https://example.com/other.png")


async def test_the_menu_action_adds_to_the_last_used_tonie() -> None:
    """Add to Creative Tonie puts the tracks into the draft of the last used tonie."""
    prov = await _page_provider(
        tracks=[_track("mine", 60, "filesystem_local"), _track("streamed", 60, "spotify")]
    )

    result = await prov.handle_menu_action("add", "library://album/1", None)

    assert result is not None
    assert (result.translation_key, result.translation_args) == ("added_some", ["1", "Lion", "1"])
    # the app opens the page at that tonie, the slash of its key encoded in the query
    assert result.open_page == "?tonie=" + KEY.replace("/", "%2F")
    draft = await prov.get_draft(KEY)
    assert [e["title"] for e in draft["entries"]] == ["Lullaby", "Story", "mine"]


async def test_the_menu_action_tells_when_everything_was_added() -> None:
    """Without tracks left out the message does not mention any."""
    prov = await _page_provider(tracks=[_track("mine", 60, "filesystem_local")])

    result = await prov.handle_menu_action("add", "library://track/mine", None)

    assert result is not None
    assert (result.translation_key, result.translation_args) == ("added", ["1", "Lion"])
    assert result.open_page is not None


def _album(name: str, *instances: str) -> Album:
    return Album(
        item_id=name,
        provider="library",
        name=name,
        provider_mappings={
            ProviderMapping(item_id=name, provider_domain=i, provider_instance=i) for i in instances
        },
    )


async def test_the_library_lists_only_what_the_own_files_have() -> None:
    """The library lists the items of the own sources, and nothing without any."""
    mass = MagicMock()
    controller = mass.music.get_controller.return_value
    controller.library_items = AsyncMock(return_value=[_album("Own", "filesystem_local")])
    library = Library(mass, ImageTokens())

    result = await library.list_items("album", "o", 0, ["filesystem_local"])

    assert [row["name"] for row in result["items"]] == ["Own"]
    controller.library_items.assert_awaited_with(
        search="o", limit=101, offset=0, provider=["filesystem_local"]
    )
    assert await library.list_items("album", None, 0, []) == {"items": [], "more": False}


async def test_the_playlists_of_music_assistant_are_listed_too() -> None:
    """A playlist made in Music Assistant can hold own files."""
    mass = MagicMock()
    mass.get_providers.return_value = [
        SimpleNamespace(domain="builtin", instance_id="builtin"),
        SimpleNamespace(domain="spotify", instance_id="spotify--1"),
    ]
    controller = mass.music.get_controller.return_value
    controller.library_items = AsyncMock(return_value=[])
    library = Library(mass, ImageTokens())

    await library.list_items("playlist", None, 0, ["filesystem_local"])

    assert controller.library_items.await_args.kwargs["provider"] == [
        "filesystem_local",
        "builtin",
    ]


async def test_inside_an_artist_only_the_albums_of_own_files_show() -> None:
    """An artist of the own files may have albums of a streaming service: those are left out."""
    mass = MagicMock()
    artist = Artist(item_id="1", provider="library", name="Band", provider_mappings=set())
    mass.music.get_item_by_uri = AsyncMock(return_value=artist)
    mass.music.artists.albums = AsyncMock(
        return_value=[_album("Own", "filesystem_local"), _album("Streamed", "spotify")]
    )
    library = Library(mass, ImageTokens())

    result = await library.list_children("library://artist/1", ["filesystem_local"])

    assert result["name"] == "Band"
    assert [row["name"] for row in result["items"]] == ["Own"]


def test_the_server_lets_the_app_open_the_page_at_a_tonie() -> None:
    """The server only passes on a path that stays inside the page: the one of the action does."""
    from music_assistant.helpers import action_result  # noqa: PLC0415 - the server's own check

    assert action_result._is_relative_page_path("?tonie=" + KEY.replace("/", "%2F"))


async def test_an_older_server_only_gets_the_message(monkeypatch: pytest.MonkeyPatch) -> None:
    """A server before 2.12.0b3 does not know open_page: the action answers without it."""
    monkeypatch.setattr("music_assistant.providers.creative_tonie.provider.CAN_OPEN_PAGE", False)
    prov = await _page_provider(tracks=[_track("mine", 60, "filesystem_local")])

    result = await prov.handle_menu_action("add", "library://track/mine", None)

    assert result is not None
    assert result.translation_key == "added"
    assert result.open_page is None
