# Raycast research for Teletraan, with a focus on search

Researched 2026-12-06 from https://manual.raycast.com/, the Raycast Store and https://developers.raycast.com/.
The Linux notes at the end are our own design thinking. They are not from Raycast.

## 1. Feature map (from the manual)

**Basics:** the search bar and Root Search, the Action Panel (⌘K), command aliases and hotkeys, keyboard shortcuts, settings, and import/export.
**Core features:** File Search, Applications, Quicklinks, Clipboard History, Snippets, Notes, Calendar, Calculator, Emoji & Symbols, Translate, Screenshots, Window Management, Navigation (search menu-bar items, switch windows), Focus, and Extensions (the Store).
**Power features:** Script Commands, Dynamic Placeholders, System Commands, Hyper Key, Cloud Sync, Browser Extension, Themes, Run, Auto Quit.
**AI:** Quick AI, AI Chat, AI Commands, AI Extensions (@-mentions such as `@file-search`, `@calendar` and `@clipboard`), MCP, Agents, and Local Models.

## 2. Root Search, the core interaction

- One input field. Root Search covers apps (including alternate names: "iCal" finds Calendar), built-in and extension commands, files and folders (from the File Search index), quicklinks, snippets, script commands, AI commands, settings panes, contacts, the calculator (math, units, currency), colors, and URLs (it detects a typed URL and fills in `https://`).
- When the field is empty it shows favorites, recently used files and today's calendar events.
- **Ranking**, highest first: exact alias match, alias prefix match, title fuzzy-match score, subtitle and keyword matches, then **frecency** (frequency and recency of picking that result *for that query*). The manual gives no more detail on ranking. A per-command "Reset Ranking" action clears that command's frecency.
- **Sensitivity:** High, Medium (default) or Low. Fuzzy matching handles queries like `msg` → Messages and `slk` → Slack.
- **Aliases** match by strict prefix and are lowercase `[a-z0-9 ]`. Typing an alias plus a space jumps to the command's first argument. A command takes at most 3 inline arguments, shown as fields in the search bar.
- **Fallback commands** appear at the bottom when nothing matches (for example "Search Google for …" or "Ask File Search"). The user chooses and orders them.
- **Navigation:** ↑/↓, ⌘↑/↓ to jump between sections, Emacs `^N/^P` and optional Vim keys. Esc goes back, or closes the window when the field is empty. Backspace on an empty field goes back. ↑ at the top of the list recalls earlier queries.
- **Action Panel (⌘K):** a fuzzy-searchable list of actions for the selected item. ↵ runs the primary action, ⌘↵ the secondary and ⌥↵ the tertiary. Common actions: favorite (⌘F), set alias or hotkey, copy deeplink, reset ranking, and disable.

## 3. Local file search

- **Raycast keeps its own name index.** It is stored locally and never uploaded. Default scope: `$HOME`, plus `/Applications` on macOS. Matching is on the **file name** only by default.
- **Content Search** is opt-in. It uses the **OS index** (Spotlight or Windows Search), and the toggle stays greyed out if the OS index does not cover the scopes.
- **Exclusions:** hidden files are excluded by default. It obeys `.gitignore`, `.ignore` and its own **`.rayignore`** (gitignore syntax, applied per folder). It applies global ignore globs (e.g. `*.log, build/**`) and skips known noise automatically: `node_modules`, `*.tmp`, caches, `.npm`, `.cargo/registry`, and dev-tool session and cache folders. It **auto-excludes folders that keep getting rewritten** and shows how many reindexes each exclusion saved.
- **Settings:** extra scopes (external drives, project folders), an option to index network and removable drives, an option to keep results for unmounted volumes, an include-hidden toggle, a low-disk-space guard, and Reset to Defaults.
- **Surfaces:** results appear inline in Root Search (behind a setting), or in a dedicated *Search Files* command that has a wider list, a metadata detail panel, and Recently Used files when the query is empty. Typing a path offers "Open in file manager". Inside a folder path, ⇧Tab goes to the parent folder and ⇧⌘P sorts by date modified, date created or name.
- **Actions:** Open, Open With (⌥⌘O), Reveal (⇧⌘O), Copy Path, Quick Look (⌘Y), Move to Trash, Open in Terminal (folders), Save as Quicklink, Duplicate, Share, Send to AI, Exclude from Index (writes a `.rayignore` rule), Index Files (force a rescan) and Toggle Hidden.
- The manual documents no query syntax: no `kind:`, no `ext:` and no date filters.
- **AI:** `@file-search` (asks over Raycast's own index) and `@finder` are available as fallback commands.

## 4. Third-party sources (Gmail, Obsidian, Notion; Drive, Tasks and Calendar not found)

**Key architectural fact:** in Raycast, cloud sources are **extensions that run as separate commands**. Root Search finds the *command* ("Search Notion") but **not individual items** such as an email or a Drive file. The only cross-source search is through AI @-mentions. Teletraan's goal, one query over files, Drive, Gmail, Tasks and Obsidian, therefore **goes beyond what Raycast does**. That is a deliberate design choice for us to make (see §6).

| Source | Raycast extension | What it searches | Data path | Auth |
|---|---|---|---|---|
| Gmail | `tonka3000/gmail` (about 44k installs) | Lists: inbox, unread, drafts, trash, archive, spam. Query passed to Gmail search; queries can be saved as quicklinks | Live API, no local index | Google OAuth. **The user must create their own OAuth client** (iOS type) |
| Obsidian | `marcjulian/obsidian` (about 192k installs) | Note titles by default. Optional **full-content** search, `tag:` syntax, optional fuzzy mode, media search (images, audio, video, PDF), exact match with line and column via the Obsidian CLI | Reads the vault from disk. Vaults found through `obsidian.json`. Cached. Searches metadata first, then content. Skips notes over 1 MiB | None (files on disk). Some actions need the Advanced URI plugin |
| Notion | `notion/notion` (about 307k installs) | **Page and database titles only** (Notion API limit; the index lags behind edits) | Live Search API. Recent pages cached locally | OAuth or an internal integration token |
| Google Drive, Tasks, Calendar | No Store listing found. Built-in `@calendar` and `@reminders` use the system or Apple calendar and reminders | – | – | – |

Obsidian result actions worth copying: Quick Look in the launcher (↵), open in the app (⌘↵), reveal, append text, append selected text, copy content, title, Markdown link, wikilink or URI, bookmark, and paste into the previous app.

## 5. Extension architecture (developers.raycast.com)

- Extensions are TypeScript, React and Node. A `package.json` manifest declares the **commands**. UI components: **List** (the main one), Grid, Detail, Form, ActionPanel and MenuBar. Commands can have arguments, background refresh and deeplinks.
- **Storage:** a `Cache` (on-disk LRU, 10 MB by default, values are strings) and LocalStorage. Hooks: `useCachedPromise`, `useFetch` and `withCache`.
- **OAuth:** `OAuth.PKCEClient` + `OAuthService` + `withAccessToken`. Google requires a self-created client ID.
- **AI tools:** a default-exported function with a typed input and JSDoc descriptions, an optional confirmation step, and instructions and evals stored in the manifest.

## 6. What this means for Teletraan (proposal)

1. **Federated Root Search as a first-class feature.** Every source is a *provider* that returns ranked items, not only commands. Results are grouped by source, are streamed (local results first, remote results as they arrive) and are cancelled when the user types again.
2. **Local files: our own name index.** Initial crawl, then `inotify` (or `fanotify` where permitted) for updates. Fast fuzzy matching by name and path, like fzf or nucleo. Copy Raycast's ignore model: `.gitignore`, `.ignore`, our own `.teletraanignore`, global globs, built-in noise lists, and auto-exclusion of folders that churn. For **content search**, either use the desktop indexer (GNOME LocalSearch/Tracker, KDE Baloo) or run our own full-text index (e.g. tantivy) over text, Markdown, PDF and office files.
3. **Obsidian:** a local provider. Find vaults through `~/.config/obsidian/obsidian.json` (plus the Flatpak path) and index titles, frontmatter, tags and content in the same full-text index. This is where we can do much better than Raycast's search-on-demand.
4. **Google (Drive, Gmail, Tasks, Calendar):** one Google OAuth (PKCE, loopback redirect) for all four.
   - Drive: `files.list` with `q=name contains … or fullText contains …` (live), plus an optional local metadata cache.
   - Gmail: `users.messages.list?q=` (Gmail query syntax, live).
   - **Tasks has no search endpoint.** Sync the task lists to a local cache and filter there.
   - Calendar: `events.list?q=` across a time window.
   - Decide whether to ship our own OAuth client ID (needs Google verification for restricted scopes like Gmail) or to have users bring their own, as Raycast's Gmail extension does.
5. **Ranking:** a fuzzy score, then alias and exact-match boosts, then per-query frecency (Raycast's model), with per-source weights so that remote results do not swamp local ones.
6. **UX to copy wholesale:** the ⌘K action panel with primary, secondary and tertiary actions, aliases, hotkeys, fallback commands, a detail and preview pane, query history on ↑, and browsing into folders with ⇧Tab to go up.

### Open questions
- Should cloud items show in Root Search inline, behind a prefix (`g:`, `d:`, `o:`), or both?
- Should Drive and Gmail be cached locally for offline and instant search, or queried live only? This trades privacy and disk use against speed.
- Toolkit and stack: GTK4 or libadwaita, Qt, Tauri, or a layer-shell overlay? It must work on Wayland (global hotkeys through the GlobalShortcuts portal).
- Extension model: our own, a Raycast-API-compatible one, or both?
