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
| Draw and save | ✓ | ✓ | — |
| Rename, archive, delete | ✓ | — | — |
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
- The turn applies to every write path. Changing the drawing (`data_json` or
  `thumbnail`) of a shared board through the ORM or RPC also requires the
  caller to hold a live turn (`acquire_board_lock` first), and still requires
  the expected revision (`whiteboard_expected_revision` in the context), like
  any content write in the core module. Unlike an editor save, such a write
  does not shorten the turn to the 2-second grace. Renaming or archiving is
  not drawing content and needs no turn; only the owner can do it.

## Limits

- This is not real-time co-editing: others see the changes after each save,
  not stroke by stroke.
- Removing a member cannot erase what they already saw, exported or
  duplicated.
- No sharing with groups, departments or external users, and no admin
  override: only the owner manages access.

## Tests

```bash
./odoo-bin -d YOUR_TEST_DATABASE -i odoo_whiteboard,odoo_whiteboard_share \
  --test-tags=/odoo_whiteboard,/odoo_whiteboard_share \
  --stop-after-init --log-level=test
```

Verified on Odoo 20 on a fresh database: `0 failed, 0 error(s) of 148 tests`
(both modules). The client was browser-tested for viewer read-only (no save
request is sent), editor rename lock, duplicating, revocation with an open tab,
the green and amber turn borders, and two users starting at the same time.

## License and author

LGPL-3 (see `LICENSE`). Written by JP Rodríguez for Del Pacífico, on top of
Whiteboard for Odoo by Gadero5565 (also LGPL-3).
