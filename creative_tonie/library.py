"""
The library as the page of the plugin shows it: only what the user's own files hold.

The page runs sandboxed and can not use the API of the app, so the plugin lists the library
for it. Every list is limited to the music sources of the user's own files (and playlists made
in Music Assistant, which can hold them too); inside an album, artist or playlist only the items
of those sources are shown.
"""

from __future__ import annotations

import asyncio
import secrets
from collections import OrderedDict
from typing import TYPE_CHECKING, Any

from music_assistant_models.enums import MediaType, ProviderType
from music_assistant_models.media_items import Album, Artist, Playlist, Track

if TYPE_CHECKING:
    from music_assistant_models.media_items import MediaItemType

    from music_assistant.mass import MusicAssistant

# the kinds of the library panel, by the name the page uses
KINDS = {
    "album": MediaType.ALBUM,
    "playlist": MediaType.PLAYLIST,
    "artist": MediaType.ARTIST,
    "track": MediaType.TRACK,
}
PAGE_SIZE = 100
# what is inside an album, artist or playlist is shown up to this many items
MAX_CHILDREN = 1000
MAX_IMAGE_TOKENS = 5000
# the domain of the playlists made in Music Assistant
BUILTIN_DOMAIN = "builtin"


class ImageTokens:
    """
    Short random tokens for the images the page shows.

    The page can only ask for images by these tokens, so it can not make the server read a path
    or address it likes.
    """

    def __init__(self) -> None:
        """Initialize an empty token store."""
        self._tokens: OrderedDict[str, tuple[str, str]] = OrderedDict()
        self._by_image: dict[tuple[str, str], str] = {}

    def token(self, path: str, provider: str) -> str:
        """
        Return the token of an image, the same one each time.

        :param path: The path or address of the image.
        :param provider: The provider that can read the image ("http" for an address).
        """
        key = (path, provider)
        if (token := self._by_image.get(key)) is not None:
            self._tokens.move_to_end(token)
            return token
        token = secrets.token_urlsafe(9)
        self._tokens[token] = key
        self._by_image[key] = token
        while len(self._tokens) > MAX_IMAGE_TOKENS:
            _, old = self._tokens.popitem(last=False)
            self._by_image.pop(old, None)
        return token

    def item_token(self, item: MediaItemType) -> str | None:
        """Return the token of the thumb of a media item, None when it has none."""
        image = getattr(item, "image", None)
        return None if image is None else self.token(image.path, image.provider)

    def resolve(self, token: str) -> tuple[str, str] | None:
        """Return the path and provider of the image of a token."""
        return self._tokens.get(token)


class Library:
    """Lists the library of the user's own files for the page."""

    def __init__(self, mass: MusicAssistant, images: ImageTokens) -> None:
        """
        Initialize the library listing.

        :param mass: The Music Assistant server.
        :param images: The tokens the images are shown by.
        """
        self.mass = mass
        self.images = images

    async def list_items(
        self, kind: str, search: str | None, offset: int, sources: list[str]
    ) -> dict[str, Any]:
        """
        Return a page of the library items of a kind that the own files have.

        :param kind: album, playlist, artist or track.
        :param search: Only items matching this text, when given.
        :param offset: The number of items to skip.
        :param sources: The instances of the user's own files.
        """
        if not sources:
            return {"items": [], "more": False}
        media_type = KINDS.get(kind, MediaType.ALBUM)
        if media_type == MediaType.PLAYLIST:
            # the playlists made in Music Assistant can hold own files as well
            sources = [
                *sources,
                *(
                    p.instance_id
                    for p in self.mass.get_providers(ProviderType.MUSIC)
                    if p.domain == BUILTIN_DOMAIN
                ),
            ]
        controller = self.mass.music.get_controller(media_type)
        items = await controller.library_items(
            search=search or None, limit=PAGE_SIZE + 1, offset=offset, provider=sources
        )
        return {
            "items": [self._row(item) for item in items[:PAGE_SIZE]],
            "more": len(items) > PAGE_SIZE,
        }

    async def list_children(self, uri: str, sources: list[str]) -> dict[str, Any]:
        """
        Return the items of an album, playlist or artist that the own files have.

        An album or artist of the own files may also have items of a streaming service, and a
        playlist tracks of any source: those are left out.

        :param uri: The album, playlist or artist.
        :param sources: The instances of the user's own files.
        """
        item = await self.mass.music.get_item_by_uri(uri)
        children: list[Any]
        if isinstance(item, Artist):
            children = await self.mass.music.artists.albums(
                item.item_id, item.provider, limit=MAX_CHILDREN
            )
        elif isinstance(item, Album | Playlist):
            children = await self.mass.player_queues.get_tracks_for_playback(item)
        else:
            children = []
        rows: list[dict[str, Any]] = []
        for index, child in enumerate(children):
            if index % PAGE_SIZE == 0:
                # a playlist can be long
                await asyncio.sleep(0)
            if len(rows) >= MAX_CHILDREN:
                break
            if _is_own(child, sources):
                rows.append(self._row(child))
        return {"name": item.name, "items": rows}

    def _row(self, item: MediaItemType) -> dict[str, Any]:
        """Return a media item as a row of the library panel."""
        sub = ""
        if isinstance(item, Track | Album):
            sub = item.artist_str
        if isinstance(item, Album) and item.year:
            sub = f"{sub} · {item.year}" if sub else str(item.year)
        if isinstance(item, Playlist) and item.owner:
            sub = item.owner
        return {
            "uri": item.uri,
            "kind": item.media_type.value,
            "name": item.name,
            "sub": sub,
            "seconds": (item.duration or 0) if isinstance(item, Track) else 0,
            "image": self.images.item_token(item),
        }


def _is_own(item: Any, sources: list[str]) -> bool:
    """Return whether one of the own sources has the item, so it can go on a tonie."""
    return any(
        mapping.available and mapping.provider_instance in sources
        for mapping in getattr(item, "provider_mappings", ())
    )
