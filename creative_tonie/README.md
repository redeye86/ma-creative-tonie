# Creative Tonie

Puts tracks of the user's own music files on the official Creative Tonies (Toniebox) of a
mytonies account, through the Tonie Cloud (not TeddyCloud). The plugin serves a page of its
own, "Creative Tonies" in the main menu of the app: the library on the left, the chapters of the
selected tonie on the right. The menu action "Add to Creative Tonie" of an album, artist,
playlist or track adds its tracks to the draft of the last used tonie, and the app then opens
the page at that tonie (`open_page`, servers from 2.12.0b3; older ones only show the message).

## Own files only

Only tracks with a mapping on `FILESYSTEM_PROVIDER_DOMAINS` are added and exported: the same
rule audio analysis follows. Audio of a streaming service is never written to disk or uploaded
(see the Usage Policy). `add_to_draft` leaves other tracks out and reports how many it skipped;
an item without any own-file track is refused with `no_own_files`. Of those, it only takes
mappings on the music sources the calling user may use (`playback_sources_for`), so nobody puts a
track of another user's private source on a tonie. The draft remembers who added each new track,
and the save exports it from that user's sources. `creative_tonie/tonies` also returns these
sources (`sources`), and the library the page lists (`library.py`) holds only their items, the
playlists made in Music Assistant, and inside an album, artist or playlist only what the own
files have.

## Drafts

Every tonie has a draft in memory: the chapters it should have. Adding, removing, renaming and
reordering only change the draft. An entry is either a chapter already on the tonie (`"c"` +
chapter id) or a track to upload (`"n"` + random hex, with its uri). A clean draft follows the
cloud; a changed (dirty) one keeps its order and only takes the duration and transcoding state
of its chapters, drops chapters deleted elsewhere and appends chapters added elsewhere (the
mytonies app). Every change of its entries (order, titles, chapters added or deleted) raises
its version; an update based on an older version is refused, so two open pages can not
overwrite each other. The duration and transcoding state of a chapter do not change the
version, so a chapter the cloud finishes converting refuses no edit.

Drafts are not stored: a restart discards unsaved changes.

## Saving

Saves run one at a time in a worker task:

1. export each new track as MP3 (192 kbit/s) through the stream pipeline and upload it to the
   Tonie Cloud; the tonie does not change yet
2. set the kept chapters (removals, titles, order), which frees the space
3. append the new chapters, one at a time, each followed by a reload that finds the chapter it
   became: the new chapter id with the uploaded file
4. put everything in the order of the draft

Setting the chapters replaces all of them. So the draft remembers the chapter ids of the cloud
it has seen, and a save stops (before the upload and again before step 2) when the tonie has a
chapter the draft has not seen or lost one it keeps. The draft stays as it is; the next reload
takes in the change and the user saves again.

A save works on a copy of the draft. While it is queued or running, the draft can not be
changed or discarded (`saving`); only tracks can be added, and they stay in the draft
afterwards. After a save the draft is rebuilt from the chapters as saved, so it holds no track
twice and keeps every chapter even when the reload of the tonies fails. When a save stops after
some tracks were appended, those tracks become chapters of the draft, so saving again does not
upload them twice; a track whose reload failed right after its append is found by its uploaded
file in the reload after the save. A chapter that turns up elsewhere while appending stops the
save as well. When the plugin unloads during a save, the save is cancelled and nothing runs
after it.

After a save the cloud converts the new chapters for a while and reports them, and the tonie,
as empty. Until it knows their length, the plugin counts them with the length they were
uploaded with, keeps the largest capacity it has seen, and reloads the tonies every 15 seconds
until nothing is converting any more. A reload that overlaps a change of a save is not taken
in, so it can not bring back the tonie as it was before.

## Tempo

A draft has a tempo (1.0 to `MAX_TEMPO`, 1.15): its new tracks are exported that much faster
with ffmpeg's `atempo` filter, which keeps the pitch, so a little more fits on a tonie. Chapters
already on the tonie keep their length; the cloud does not hand their audio back. The capacity
check counts the new tracks at the tempo of the draft.

## The page

The server serves the page sandboxed (an opaque origin) under a secret address it hands to the
user who opens it from the main menu, and runs every request of it as that user; opening it needs
`library.write`, as does the menu action. The app shows it in a frame that runs only inline
scripts and styles and relays every `fetch` of the page; older apps open the address in a tab.
So `page.py` serves `web/` as one document, with `style.css` and `app.js` put into
`index.html`; the page fetches its images and shows them as `blob:` addresses, sends the
language of the browser as `lang` (the app relays no headers of the browser), takes the colours
of the app from its `--ma-*` variables and, inside the app, names the selected tonie in the
app's header. `page.py` answers: the page, the images by token (`img/<token>`, so the page can not make the server read a path it likes), and a
small JSON API under `api/`. Reading: `tonies`, `draft`, `library`, `children`, `texts`, `wait`.
Changing, only by POST (the JSON as text/plain, so the sandboxed page needs no CORS preflight):
`draft/update`, `draft/add`, `draft/discard`, `save`. An error answers with its text in the
language of the page (`lang`, else `Accept-Language`); an edit of an outdated draft answers 409.

The page sends one change at a time and shows the draft the server answers with; while a change,
a save or a discard is on its way, it can not edit the draft or add to it. The server refuses an
edit of an outdated version, and the page then shows the current draft. Every change of a draft
or a save counts up a change number; the page waits for the next one with `wait` (answered after
25 seconds at the latest), which also brings in what the menu action added. Its texts come from
`page_texts` in `strings.json` and the translations, through the server's translations.

## Tonie Cloud

`tonie_cloud.py` is a small client for the unofficial interface the mytonies app uses
(`api.tonie.cloud/v2`, login at `login.tonies.com`). Every request goes through a throttler (4
per second); when the cloud answers 429 the client holds back the next requests for as long as
`Retry-After` asks (30 seconds without it). The page never makes the plugin ask the cloud: the
tonies are reloaded only when the page is opened, on the refresh button, around a save and while
the cloud converts new chapters.
