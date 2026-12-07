# Teletraan

A Raycast-style launcher for Linux (GNOME on Wayland). Press a hotkey and type
to find apps and files; cloud sources (Drive, Gmail, Tasks, Calendar) come next.

## Run it

```sh
python3 -m venv --system-site-packages .venv   # system site-packages for PyGObject
.venv/bin/pip install -e '.[dev]'
.venv/bin/teletraan            # starts the daemon and shows the window
```

Bind `/path/to/.venv/bin/teletraan` to a GNOME custom shortcut (Settings →
Keyboard → Custom Shortcuts). The first press starts the background daemon;
later presses show or hide the window in about 15 ms.

Other commands: `teletraan quit`, `teletraan reindex`, `teletraan daemon`.

| Key | Does |
|---|---|
| ↑ ↓ / Ctrl+N Ctrl+P | move the selection (down past the list goes into the cloud grid) |
| ← → | move within the cloud grid |
| Enter | primary action (open / launch) |
| Ctrl+Enter | secondary action (show in Files) |
| Ctrl+Shift+C | copy path / app ID |
| Esc | clear the query, then hide |

## Config

`~/.config/teletraan/config.toml`:

```toml
[files]
roots = ["~", "/run/media/me/Data"]
exclude = ["/SteamLibrary/"]   # gitignore syntax; leading "/" = top of a root
include_hidden = false
use_ignore_files = true        # .gitignore / .ignore / .teletraanignore
```

Logs: `~/.local/state/teletraan/teletraan.log`. File index snapshot:
`~/.cache/teletraan/files.db`. Pick history (frecency): `~/.local/share/teletraan/teletraan.db`.

## Layout

```
src/teletraan/
  cli.py, ipc.py      hotkey entry point (no Qt import) + socket messages
  daemon.py           resident process: window, providers, socket
  config.py           settings + XDG paths
  search/             Provider interface, engine (threads, cancellation), matching, frecency
  providers/          apps (GIO), files (own index)
  index/              file-name index: crawl, ignore rules, inotify, SQLite snapshot
  ui/                 Python <-> QML bridge, result model, icons
  ui/qml/             the window; Theme.qml holds all styling
spike/                the Qt focus experiment that chose this stack
```

## Providers

A provider is one class in `providers/`, registered in `daemon.py`. It can:

* **search** — return `Result`s for a query (files, notes, emails). Use
  `matching.RECOGNIZED` as the score when the query itself is something it
  handles (pasted JSON, a calculation), so it ranks first.
* **offer commands** — return `Command`s from `commands()` ("Format JSON in
  Clipboard"). The engine matches them by title, keywords and
  "<provider title> <command title>"; Enter runs them. A provider can be
  commands-only.
* **act** — `actions()` lists what you can do with a result (first = Enter,
  second = Ctrl+Enter, first `copy*` = Ctrl+Shift+C) and `run()` does it.

`run()` and `Command.run` may return a `Feedback("message", error=False)`:
it's shown as a toast; success hides the window after a moment, errors stay.

Set `section = Section.CLOUD` for cloud sources: their results go in the grid
and each provider's answer arrives independently.

Built in: `apps`, `files`, `json` (paste JSON to format / minify / sort / see
errors, or run "format json", "minify json", "validate json" on the clipboard).

## Tests

```sh
.venv/bin/python -m pytest
```
