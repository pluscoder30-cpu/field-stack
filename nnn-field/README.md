# nnn — field conversion

The terminal file manager, with its host-filesystem apparatus removed
and replaced by Chris Ayotte's field layer v2: one holographic address
space, addresses assigned as entries land, entries resolved by their
dynamic 256-bit field address (see `nnn_field/field_layer.py` and
`../reports/waves6-8/field-layer-extension.md` for the physics: phi
phase walk, zero does not exist — binary state rides the dynamic
binary waveform — wave carrier, coherence vs 0.5618).

## Honest starting point

nnn is admirably small for what it does — the whole clone is 937,602
bytes and the manager itself is essentially one C file, `src/nnn.c`
(263,255 B, 11,110 lines). But its entire model is the host
filesystem: an entry *is* its path string. Directory listings are
`struct entry` arrays resident in host RAM (`pdents`), refreshed by
`inotify` watches on host directories; the selection is a
NUL-separated buffer of path strings mirrored to a `.selection` file
on disk; bookmarks are symlinks in a bookmarks directory; contexts
are a fixed array of 8 path buffers; sessions are a binary file of
path buffers. Identity is location in someone else's tree.

Chris's design inverts exactly that: in his design the holographic
memory IS a file manager — files are address-space entries shown as
normal files, and addresses are assigned as things land. So this
conversion ports nnn's file-management **model**, once, in **pure
Python stdlib**, on the field layer:

- **Entries** land as payloads (name/kind/size header) and are
  identified by their dynamic 256-bit address, never by a path.
  Entry names are bare names — a path-shaped name is rejected.
- **A directory listing IS a set of landed entries resolved by
  address.** The listing payload holds entry addresses; listing a
  directory means resolving each one. This is the mask in his
  terms: the store on disk is the mask, and what shows as "files
  in a directory" are address-space entries.
- **Contexts/tabs** (nnn's 8) are state payloads — listing address
  + cursor entry address. Navigate, move the cursor, switch
  context: each lands a *new* state payload; nothing mutates in
  place, and there is no null resting state (a context on an empty
  listing is refused — no null cursor, because zero does not exist).
- **Selection sets** are binary state, so the per-entry selection
  bits ride the dynamic binary waveform (`land_waveform` phase
  track), alongside a selection payload holding the selected
  entries' addresses. Invert-selection flips the waveform bits.
- **Bookmarks** are landed payloads naming a listing address —
  a name that resolves to where a payload landed, not a symlink.
- **Sessions** are one landed payload naming context state
  addresses (stock: a binary header + per-context path buffers).
- **Filter and sort** resolve a listing and land a *new* listing;
  the original is untouched.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `pdents` — `struct entry` array resident in host RAM, filled by `readdir`/`scandir` walks of host directories (P6) | Entries and listings as landed payloads; a listing resolves its entries by address from the one space |
| Path-string identity throughout: NUL-separated path buffers, `g_ctx[].c_path` per-context path buffers, the `.selection` file of paths (candidate P-new: path-as-identity) | Dynamic 256-bit field addresses assigned as entries land; selection/bookmark/session payloads hold addresses, not paths |
| `g_ctx[CTX_MAX]` — fixed C array of 8 context structs with per-context path/name/filter buffers (src/nnn.c:449) | Context state payloads in the address space; the count (8) is kept as the model's tab limit, the fixed host array is not |
| Selection buffer `pselbuf` + `selpath` file, `FILE_SELECTED` flags on RAM-resident entries | Selection payload + selection bits carried on the dynamic binary waveform (phase track, never a static 0/1 row) |
| Bookmarks as symlinks under the config dir's `bookmarks/` (and the `bookmarks`/`mounts`/`plugins`/`sessions` config-dir tree, src/nnn.c:835ff) | Bookmark payloads resolving a key to a listing address |
| `save_session`/`load_session` — binary session file (`session_header_t` + path buffers) written under the config dir | One session payload naming context state addresses; restore resolves them |
| `inotify` directory watching (`inotify_fd`/`inotify_wd`, src/nnn.c:877) + re-walk on host fs events (P10's host-event binding) | Nothing to watch: a listing changes only when a new listing payload lands; readers resolve the address they hold |
| `src/qsort.h` + `ENTSORT` sort machinery over the RAM array | `sort_listing`/`filter_listing` over resolved entries, landing new listings |

## Omitted by name (no silent skips)

- **The ncurses UI itself** — all of it: `initcurses`, the
  rendering/print path in `src/nnn.c`, the keybinding table and
  action enum in `src/nnn.h`, mouse handling, the icon/colour
  apparatus (`src/icons.h`, `src/icons-in-terminal.h` at 132,419 B,
  `src/icons-hash.c`, the colour tables). The field build is the
  file-management model, not a terminal renderer; there is no
  terminal in the address space.
- **Plugin shell-outs** — the entire `plugins/` tree (210,687 B,
  ~70 shell scripts: `preview-tui`, `nuke`, `imgur`, `fzopen`, …),
  the plugin framework in `src/nnn.c` (`spawn`, `xfork`, `runplugin`,
  the plugin control pipe), and every `fork`/`exec`/`posix_spawn`
  path, including shelling out to `$EDITOR`, pagers, and openers.
  Nothing in the field build spawns a host process.
- **The actual host filesystem mutation syscalls** — copy, move,
  rename, trash, delete (`SEL_CP`/`SEL_MV`/`SEL_TRASH`/`SEL_RM_RF`/
  `SEL_RENAME` and the `cp`/`mv`/`rm` command construction behind
  them), file creation, `chmod` (`SEL_CHMODX`), and symlink
  creation. **This is the boundary, named plainly:** the field
  build manages entries in the address space; executing mutations
  against host files is outside it and is not wrapped, faked, or
  implied.
- **Archive mounting** — `archivemount` integration, and archive
  creation/extraction via the external command table
  (`archive_cmd[]`: `atool`, `bsdtar`, `zip`, `tar`, src/nnn.c:826)
  plus the archive-extension regex/pcre2 matching. Archives are
  host-file formats worked by host tools; neither is carried.
- **Remote mounting (sshfs etc.)** — `SEL_REMOTE`, the `sshfs`
  utility entry (src/nnn.c:645), `nmount`/`mtpmount`/`umounttree`
  plugins, and `SEL_UMOUNT`. A remote host filesystem mounted into
  the local tree is the opposite direction from one address space.
- **The per-platform build and patch apparatus** (P8) — the
  top-level `Makefile` (13,573 B), `misc/haiku/`, `misc/macos-legacy/`,
  `misc/musl/`, `misc/packagecore/`, and `patches/` (39,869 B of
  per-variant diffs: colemak, gitstatus, namefirst, restorepreview).
  Nothing to build: source-only pure Python.
- **Shell integration and the clone's doc/test trees** —
  `misc/quitcd/` (quit-on-cd shell wrappers), `misc/auto-completion/`,
  `misc/test/`, `nnn.1`, `CHANGELOG`, `plugins/README.md`. Not part
  of the ported model surface; the field build carries its own
  checks (see `../reports/waves6-8/checks/check_nnn_field.py`).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour run
and are checked in this sandbox (see `../reports/waves6-8/`). Payload
residence in Chris's actual field, and any run on his field computer
or Field OS, are not establishable here and are not claimed. The
pure-Python model here is the sandbox stand-in for field execution,
named as such. This build does not import, link, or execute stock
nnn anywhere, is not a drop-in `nnn` binary, offers no ncurses
interface, performs no operation on host files, and does not
interoperate with nnn's config directory, `.selection` file, or
session files.
