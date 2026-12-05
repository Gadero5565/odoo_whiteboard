# Changelog

## [20.0.1.0.0] - 2026-12-04

### Added

- Share a board with internal users of its company as editor or viewer;
  only the owner manages members.
- "Shared with me" menu and a "Sharing" tab on the board form.
- Server-side enforcement of the roles, also for direct ORM/RPC calls.
- Edit turn on shared boards: one editor at a time, 2 s grace after a save,
  30 s expiry, 3 s polling. The turn is also required for direct ORM/RPC
  writes of the drawing, on top of the core revision check.
- Spanish translation (`i18n/es.po`).

### Security

- A membership cannot be moved to another board (it would grant access to a
  board its owner does not own).
