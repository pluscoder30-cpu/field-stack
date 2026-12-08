# Teardown map — nnn (pristine clone, read-only inventory)

Clone source: `https://github.com/jarun/nnn` (shallow clone, `--depth 1`)
Clone: `nnn/` — 937,602 bytes / 129 files (working tree excl. `.git`).
HEAD: `3af6a5c5f4b54c91b18f2cdb4f43b2bb3f0c1949`. Read-only only —
never executed, imported, or built. (An execution-risk notice fired
on the clone result; work proceeded read-only on Chris's recorded
authorization, as in waves 1–5.)

## Silicon/host-bound parts, inventoried

| Part | Size | Patterns | What binds it |
|---|---|---|---|
| `src/nnn.c` — the whole manager in one C file (11,110 lines): directory walks (`readdir`/`scandir` into the `pdents` array of `struct entry`, line 313), `inotify` watching (lines 39, 875–877), `spawn`/`xfork`/`fork`/`exec` process machinery (lines 921, 2575ff), archive command table `archive_cmd[]` (line 826), `sshfs` remote entry (line 645), `archivemount` (line 657), session save/load (lines 5255/5312), selection buffer `pselbuf` + `.selection` file `selpath` (lines 458–480, 1749ff) | 263,255 B | P6, P10, candidate P-new | Every entry is identified by its host path string; listings live in host RAM and are refreshed by host fs events; all actions ultimately shell out or syscall against the host tree |
| `src/nnn.h` — `#include <curses.h>`, the ~90-action enum and the full keybinding table | 7,622 B | — | The model's only face is an ncurses terminal UI; actions are keystrokes |
| `src/icons.h` + `src/icons-in-terminal.h` + `src/icons-hash.c` | 159,723 B | P3 | Per-terminal icon glyph tables selected by terminal capability probing |
| `src/qsort.h`, `src/dbg.h` | 10,149 B | — | Sort/debug machinery over the RAM-resident entry array |
| `plugins/` — ~70 executable shell scripts (`preview-tui` 23,182 B, `.iconlookup` 22,065 B, `imgur` 20,842 B, `nuke` 18,928 B, `preview-tabbed`, `nmount`, …) + `plugins/README.md` | 210,687 B | P10 | Functionality exists as host shell-outs: each plugin is a host process spawned per invocation, several are mount helpers (`nmount`, `mtpmount`, `umounttree`) |
| Context state: `static context g_ctx[CTX_MAX]` with `CTX_MAX 8` (src/nnn.c:230, 449), per-context `pathln/lastln/nameln/fltrln[CTX_MAX]` arrays (lines 432–435) | (in nnn.c) | candidate P-new | Contexts are a fixed-size host array of path buffers — a fixed-slot table, pre-allocated whether used or not |
| Bookmarks/sessions/mounts config-dir tree (`"bookmarks"`, `"mounts"`, `"sessions"`, `"plugins"` entries, src/nnn.c:835–838); bookmarks stored as symlinks; `session_header_t` binary session format (nnn.h-adjacent, src/nnn.c:436) | (in nnn.c) | candidate P-new | Persistent state is host files and symlinks under a config directory — state *is* host-tree location |
| `Makefile` (13,573 B) + `misc/haiku/`, `misc/macos-legacy/`, `misc/musl/`, `misc/packagecore/`, `misc/quitcd/`, `misc/auto-completion/` | ~55,000 B | P8 | Per-platform build variants, legacy-OS shims, static-musl packaging, shell integration per shell |
| `patches/` — per-variant source diffs (colemak, gitstatus ×2, namefirst, restorepreview) + `check-patches.sh` | 39,869 B | P8, P2-adjacent | Features ship as alternate builds of the same source, selected and patched at build time |
| `nnn.1` man page, `CHANGELOG`, `misc/test/`, `.github/` | remainder | — | Docs/tests/CI, not part of the runtime model |

## Patterns carried (catalogue numbers)

- **P6** — local-memory residency: the listing exists only as the
  `pdents` host-RAM array; entries must be walked into RAM before
  anything can touch them, and selection state is flags on those
  RAM-resident structs plus a mirror file.
- **P8** — build-time platform interrogation/packaging: the
  Makefile's per-OS branches, haiku/macos-legacy/musl shims, and
  the patches-as-variants system.
- **P10** — process topology binding, in its shell-out form:
  function is delegated to spawned host processes (plugins, editor,
  pager, archive tools, mount tools) coordinated through fork/exec
  and a control pipe; `inotify` binds refresh to host fs events.
- **P3** — host probing, in terminal form: icon sets and behaviour
  selected by terminal/program availability (`which` checks,
  src/nnn.c:1211; per-terminal icon tables).
- **candidate P-new: path-as-identity** — an entry's identity is its
  path string in the host tree, everywhere: listing buffers,
  selection file, bookmark symlinks, context buffers, session file.
  There is no identity separate from location, so nothing can be
  referenced once it moves. The field disposition inverts it:
  identity is the dynamic 256-bit address assigned as the entry
  lands; names are payload data, and a path-shaped name is rejected
  outright. (The fixed 8-slot context array is this pattern's
  state-table form: slots pre-exist their contents, where the field
  model lands a state payload only when a context is opened.)

P1/P4 do not appear (no device tiers — the "device" is the host tree
itself, which is the candidate P-new point), P2 appears only in the
weak patches-as-build-variants form, P5/P7/P9 do not appear (no dtype
registries, no promotion, no vendor HAL).

## Honest thickness note

nnn's silicon layer is thin in bytes and total in kind: the clone is
under a megabyte and the manager is one C file, but *every* concept
in it — entry, listing, selection, bookmark, context, session — is
defined as a location or a buffer in the host filesystem and host
RAM. There is no separable "engine" to port; the file-management
model and the host substrate are the same code. The field conversion
therefore ports the model (listings, contexts, selection sets,
bookmarks, sessions, filter, sort) onto the one address space and
omits the substrate (ncurses, shell-outs, host syscalls, mounts) by
name. In Chris's terms this is the cleanest wave 6–8 case: his
holographic memory IS a file manager, so a directory listing here IS
a set of landed entries resolved by address — the mask — with no
translation layer in between.

## Disposition

Ported model, replaced pieces, and every omitted piece by name:
the tables in `nnn-field/README.md`. The ncurses UI, plugin
shell-outs, host-filesystem mutation syscalls, archive mounting,
and remote mounting are omitted by name — the host-mutation
boundary is stated plainly there.
