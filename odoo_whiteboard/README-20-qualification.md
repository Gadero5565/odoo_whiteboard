# Odoo 20 Whiteboard — qualification and deployment notes

## Accepted standalone Core baseline

Independent Master Quality accepted standalone Core engineering closure on December 7, 2026, within the demonstrated scope and with explicit deployment conditions. Version: `20.0.1.0.1`. Branch: `fix/20.0-core-qualification`.

- Functional commit: `3266c395918c9fb75bbc92e0f0211075401a45ed`.
- Functional tree: `0e56b8cbae6996fa854fc088a7783876b74aec42`.
- Contributor base: `d2993542f34dd2d525798966bfd47ff68ebc2d1e`.
- Pinned upstream Odoo: `5ba74248b5e7e83ab9eca1540bfe85349a164d42`.

The exact Git identity requirement is closed: independent reconstruction verified 136 objects, nine commits and trees, eight corrective parent relationships, strict Git integrity and the byte-identical corrective diff (SHA-256 `18a66ba28d003a9d82d50a97d42c3c7c10decda5043c75cb58cd5275627dfcf5`). Earlier contributor ancestry is outside the intentional shallow verification boundary. Preserve original authorship, history, LGPL and third-party notices. This editorial documentation update is not a functional corrective commit.

## Qualified contributor-testing configuration

| Component | Tested configuration |
|---|---|
| OS | Windows 11 |
| Python | 3.12.10 AMD64 |
| PostgreSQL | 16.11 |
| Pillow | 13.0.0 (isolated overlay) |
| Werkzeug | 3.1.9 (isolated overlay, targeted impact testing) |
| Fabric.js | 5.3.0 with local text-baseline compatibility correction |
| RTL tooling | rtlcss 4.4.0 |
| Browser | Microsoft Edge / Playwright; desktop and emulated viewport measurements |

Pillow 13.0.0 and Werkzeug 3.1.9 targeted HTTP compatibility are independently accepted. Full C05 ran under the earlier Werkzeug 3.0.1 configuration; W20-08 tested the impact of the new HTTP dependency, not a complete C05 rerun. The original Pillow 10.2.0 and Werkzeug 3.0.1 environment remains unchanged. These are contributor-testing configurations, not a claim of upstream endorsement or platform-wide production clearance. Do not silently change pinned upstream requirements or automatically install/upgrade shared dependencies during addon installation.

Odoo preinitializes a limited decoder set. Whiteboard explicitly registers PNG/JPEG/WEBP plugins, opens only the intersection of those formats and registered decoders, and never uses an unrestricted fallback. Registration is process-wide, not parser isolation. WEBP requires the corresponding native codec. Multi-frame input is rejected; byte and dimension bounds apply; thumbnails are normalized to JPEG. Format restrictions do not fix vulnerabilities within permitted formats.

For RTL deployments install `rtlcss` and make it available to the Odoo service account (`rtlcss.cmd` on Windows). Example: `npm install -g rtlcss`. Version 4.4.0 was tested, not mandated universally. Regenerate stale RTL assets after installation. Missing conversion is an environment issue, not a reason to force global direction in the addon.

## Dependency security and deployment conditions

Fabric.js 5.3.0 retention is independently accepted conditionally for the reviewed standalone Core scope. Preserve the single-literal text-baseline compatibility correction (`alphabetical` to `alphabetic`) and original attribution and license. This is not a security patch. Supported export remains raster PNG; thumbnails use JPEG. Do not introduce SVG import/export, arbitrary resource loading or server-side Fabric rendering. Three reviewed SVG advisory families have no established supported Core serialization path. The resource-loading concern is mitigated within reviewed paths by browser rendering and server-side payload/resource restrictions. Benign rejection tests do not establish exhaustive browser-network isolation or universal safety of historical/imported content. Reassess the four reviewed advisory families (CVE-2026-27013, CVE-2026-44311, CVE-2026-144577, CVE-2026-19504) for sharing, zoom/pan and future serialization features.

The December 7, 2026 captured OSV scan returned no matching advisories for Pillow 13.0.0, Werkzeug 3.1.9 or rtlcss 4.4.0. It is not universal security clearance; shared Python, PostgreSQL, native-library and other platform risks remain documented. The tested configuration is accepted for controlled contributor evaluation only. Unrestricted internet-facing production deployment is not approved.

Before such deployment, the deployment owner must establish supported security-patched Python and PostgreSQL versions or verified equivalent backports, maintained compatible shared dependencies, applicable native-library and OS updates, deployment-specific advisory and external-input-path review, TLS and authentication, least-privilege DB configuration, appropriate request/upload limits, disabled unnecessary development/debug functionality, restricted unnecessary services, trusted database and filestore backups and explicit acceptance of residual deployment risks. Python 3.12.16 and PostgreSQL 16.16 are potential patch candidates, not qualified replacements here. Use focused impact tests for future deployment changes; do not infer compatibility or reopen broad Core testing without evidence.

## Database and addon update

The addon requires PostgreSQL 15+ for `NULLS NOT DISTINCT`; pinned Odoo may require a stricter minimum (PostgreSQL 16.11 tested). Back up database and filestore, stop concurrent writes and explicitly resolve any reported conflicting active canonical names before update. Server-derived canonical keys enforce active-name uniqueness per owner/company including NULL company, with C collation. The migration rejects conflicts transactionally without automatic renaming or deletion and verifies the actual index. The tested clean update preserved board data and thumbnail bytes, and revoked public/token exposure on unambiguous managed thumbnails. Ambiguous associations require explicit remediation; prior external downloads cannot be undone. Managed attachments can be mutated through the trusted board lifecycle only; binary authorization precedes token elevation. Unrelated attachments retain their normal Odoo behavior.

## Persistence and recovery

Revision checks prevent stale overwrite. Recovery atomically creates a populated board and private immutable receipt. Preserve original UUID and frozen request for uncertain outcomes; reconcile the original operation rather than starting another on an ambiguous response. Explicit abandonment is for confirmed terminal/rolled-back operations and does not erase server receipts, committed copies or tombstones. Newer server state and later local edits are preserved within the qualified behavior. The remaining private receipt authorization requirements are independently closed, including direct access denial, foreign replay, changed/removed company authorization and completed-operation replay at quota. Archived boards count toward the personal quota; the per-owner guard synchronizes transactions rather than maintaining a separate board counter. Forced reload or browser termination may lose local unsaved canvas/request state; cross-reload durable client recovery is not supported. PNG export may preserve a visible unsaved drawing before leaving an unresolved session.

## Accepted qualification evidence

| C05 scope | Accepted result |
|---|---|
| Native regression | 91/91 |
| ORM security and validation | 136/136 after fresh-cursor clarification |
| Genuine database concurrency | 39 satisfied; eight comparative observations |
| Representative HTTP authorization | 19/19 |
| Scoped-token authorization and actual HTTP retry | 16/16 |
| Atomic browser recovery | 6/6 |
| Frontend regression | Eight groups satisfied after clarification |
| Responsive geometry | Four viewport sizes satisfied |
| Generic extension contracts | 6/6 |
| Conflicting and clean addon updates, data preservation, exposure remediation | Satisfied |

W20-08: 21/21 targeted HTTP compatibility cases, 16/16 private receipt authorization cases and 8/8 benign resource/dimension validation cases satisfied. Actual overlapping HTTP retry, multipart upload, thumbnail persistence and listener shutdown were confirmed. Original evidence and stopped executions are preserved. Counts overlap and are not a combined test total. No ninth functional correction, node-editing rewrite or responsive SCSS change is required.

## Limits and separate scope

The Windows filestore garbage-collection observation (nine caught permission exceptions involving `.__gc` files in native execution) remains documented. The demonstrated persistence and fingerprint checks are not a comprehensive historical filestore audit. Migration evidence concerns addon updates within Odoo 20, not complete Odoo 19-to-20 platform database migration. Full shared-platform security certification, forced-browser-termination durability, comprehensive physical-device/browser-engine/OS coverage and the actual optional sharing addon and zoom/pan contributions are outside the accepted scope. The generic inheritance fixture is not qualification of sharing. The abandoned Project–Whiteboard integration is excluded. No remote push, public review, merge or release publication is authorized by this qualification.
