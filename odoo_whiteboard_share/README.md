# Whiteboard Sharing (`odoo_whiteboard_share`)

Optional companion addon for [Whiteboard for Odoo](../README.md) on Odoo 20.
It lets the owner of a board share it with selected internal users. Boards stay
private until their owner shares them.

## Installation

1. Install `odoo_whiteboard` (20.0) first.
2. Copy `odoo_whiteboard_share` next to it in the addons path.
3. Update the apps list and install **Whiteboard Sharing**.

Uninstalling the addon removes the memberships; every board becomes personal
again and stays with its owner.

## Sharing a board

Open **Whiteboard → My Boards**, open a board and use the **Sharing** tab
(only its owner sees it). Add internal users with a role. Members find the
board under **Whiteboard → Shared with me**.

| | Owner | Editor | Viewer |
|---|:-:|:-:|:-:|
| Open and export PNG | ✓ | ✓ | ✓ |
| Duplicate as their own board | ✓ | ✓ | ✓ |
| Draw and save (with the edit turn) | ✓ | ✓ | — |
| Rename (with the edit turn) | ✓ | — | — |
| Archive, delete | ✓ | — | — |
| Add, change or remove members | ✓ | — | — |

- Only internal users can be members (no portal users, no public links).
- Members must belong to the board's company. Access also follows the user's
  active companies.
- The rules are enforced on the server, for the editor UI and for direct
  ORM/RPC calls.
- Removing a member blocks their next read and write, also from a tab that is
  already open. Their unsaved work stays on their screen, and they can save it
  as their own board or export it.
- Archiving a shared board hides it from its members.

## Taking turns

Only one person edits a shared board at a time:

- The first change takes the **edit turn**. That user sees a green border.
  Everyone else sees an amber border and "X is editing this board", and their
  tools are disabled.
- After each save the turn is kept for **2 seconds**, so the same person can go
  on drawing. Then it is free and the others load the latest version.
- A turn with no activity expires after **30 seconds**, for example when a
  browser tab is closed.
- Open shared boards check the turn every **3 seconds** while visible.
- If two people start at the same moment, the first one wins. The other
  person's change is undone and they get a warning.
- Personal (unshared) boards never use turns.

### Turn rule for every write path

On a shared board (a board with at least one member), the server checks the
turn for every write of **saved content**, the fields that bump the board
revision in the core module: `data_json`, `thumbnail` and `name`. The check
is the same for the editor save (`save_my_board`), an ORM `write()` and an
RPC `write` (JSON-RPC `call_kw`, XML-RPC `execute_kw`):

| Who writes saved content on a shared board | Result |
|---|---|
| Owner or editor holding a live turn, with the current revision | allowed |
| Owner or editor without a turn, with an expired turn, or while another user holds it | `AccessError` |
| Viewer or non-member | `AccessError` (the generic access error; it does not reveal the turn) |
| A `data_json` or `thumbnail` write with a missing or stale `whiteboard_expected_revision` | `ValidationError` from the core revision check, which still applies on top of the turn |
| Superuser / `sudo()` code | allowed, no turn needed (server-side code is trusted) |

- To write the drawing directly, call `acquire_board_lock(board_id)` first
  and pass `whiteboard_expected_revision` in the context, as the core module
  requires for any `data_json` or `thumbnail` write. A direct write does not
  shorten the turn to the 2-second grace; it simply expires.
- Renaming a shared board also needs the turn, because a rename bumps the
  revision. The editor takes the turn automatically; from the board form
  the owner gets the turn error unless they hold the turn, so a shared board
  is renamed from the editor.
- Archiving, deleting and managing members are owner-only and need no turn.
- The turn itself (`lock_user_id`, `lock_expires_at`) is only set by this
  module's own server code. Values sent by a client are ignored, also with
  the internal context key.
- Personal boards, and boards whose last member was removed, never use turns:
  the core behavior applies unchanged.

## Limits

- This is not real-time co-editing: others see the changes after each save,
  not stroke by stroke.
- Removing a member cannot erase what they already saw, exported or
  duplicated.
- The turn protects writes that go through the `whiteboard.board` model.
  Code running as superuser, and direct SQL, are not checked. Thumbnail
  attachments are guarded by the core module, not by the turn.
- No sharing with groups, departments or external users, and no admin
  override: only the owner manages access.

## Tests

```bash
./odoo-bin -d YOUR_TEST_DATABASE -i odoo_whiteboard,odoo_whiteboard_share \
  --test-tags=/odoo_whiteboard,/odoo_whiteboard_share \
  --stop-after-init --log-level=test
```

Verified on Odoo 20 on a fresh database: `0 failed, 0 error(s) of 173 tests`
(both modules). The client was browser-tested for viewer read-only (no save
request is sent), editor rename lock, duplicating, revocation with an open tab,
the green and amber turn borders, and two users starting at the same time.

## License and author

LGPL-3 (see `LICENSE`). Written by JP Rodríguez for Del Pacífico, on top of
Whiteboard for Odoo by Gadero5565 (also LGPL-3).
