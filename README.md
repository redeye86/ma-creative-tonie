# Creative Tonie for Music Assistant

A community provider for [Music Assistant](https://music-assistant.io) that puts tracks of your
own music files on official Creative Tonies (Toniebox), through your mytonies account and the
Tonie Cloud. It is not meant for TeddyCloud.

Its page, "Creative Tonies" in the main menu, works like the mytonies app: your library on the
left, the chapters of a tonie on the right. Add albums, playlists or tracks, rename, remove and
reorder chapters; everything stays in a draft until you save. Each tonie shows how full it is,
and new tracks can play up to 15 % faster without changing the pitch, so a little more fits. In
the menu of an album, artist, playlist or track, "Add to Creative Tonie" adds its tracks to the
draft of the tonie you used last and opens the page at that tonie.

From Music Assistant 2.12 on, the page opens inside the app. Older versions open it in a tab of
its own and, after "Add to Creative Tonie", only say what was added: everything else works the
same.

## Only your own music files

Only tracks of your own music files (local folders and network shares) can be put on a tonie.
Audio of a streaming service is never written to disk or uploaded: the usage policies of the
streaming services forbid that, and Music Assistant does not allow it either. Tracks of a
playlist or album that only come from a streaming service are left out.

## Install

1. In Music Assistant, open the Marketplace in the settings, switch on the community catalog
   and install **Creative Tonie**.
2. Add it under Settings > Plugins and log in with your mytonies account.
3. Open **Creative Tonies** in the main menu.

The plugin uses the unofficial interface of the Tonie Cloud that the mytonies app uses. It can
stop working when Tonies changes that interface, and using it may be against the terms of the
Tonie Cloud: you use it at your own risk.

## How it works

[`creative_tonie/README.md`](creative_tonie/README.md) explains the design: the drafts, how a
save uploads and sets the chapters, the page and its API, and the client of the Tonie Cloud.

## Development

You need [uv](https://docs.astral.sh/uv/) and ffmpeg 8 or newer, or the development container
(VS Code: **Reopen in Container**).

```sh
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run codespell
scripts/run.sh        # a server on http://localhost:8095 that loads the provider
```

The server version the provider is developed against is the `music-assistant` line in
`pyproject.toml`; `uv run python scripts/server_pin.py <version>` and `uv lock` move it.

A release is a GitHub release whose tag is the version, such as `v0.1.0`. The text of the
release is what the Marketplace shows as "What's new".

## Credits

The Tonie Cloud endpoints follow [tonie-api](https://github.com/Wilhelmsson177/tonie-api).

## Licence

Apache-2.0.
