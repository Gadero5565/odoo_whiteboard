# Odoo 20 Whiteboard — qualification and deployment notes

Standalone Core, version 20.0.1.0.1. The contributor's migration is the basis of this implementation; sharing and zoom/pan are separate contributions.

## Database and upgrade

PostgreSQL 15 or later is required by the addon for `NULLS NOT DISTINCT`; the pinned Odoo platform may impose a stricter minimum (the tested development server is PostgreSQL 16.11). Use a supported Odoo/PostgreSQL combination. Before updating the addon, take a database and filestore backup, stop concurrent application writes and resolve any reported conflicting active canonical names explicitly. The versioned migration derives canonical keys without renaming boards, refuses ambiguous duplicates and verifies the actual database index. It revokes public/token exposure for unambiguous managed thumbnails; it does not retrieve copies previously downloaded by someone else. Ambiguous associations require explicit remediation. No claim is made for a complete Odoo 19-to-20 platform database migration.

## Dependencies

Pinned upstream Odoo: `5ba74248b5e7e83ab9eca1540bfe85349a164d42`. Python 3.12 baseline selects Pillow 10.2.0; the preferred isolated qualification candidate is Pillow 13.0.0, not an upstream-endorsed replacement. Adoption requires successful C05 and independent security/compatibility acceptance. Do not change upstream requirements or upgrade the shared Python environment from addon installation. Restrict thumbnail parsers to PNG/JPEG/WEBP; this restriction is not a fix for vulnerabilities in permitted formats. Fabric.js remains 5.3.0 with a local single-literal text-baseline compatibility patch (`alphabetical` to `alphabetic`); retain its original license and attribution. Security applicability of other Fabric features is assessed separately.

For RTL deployments install `rtlcss` and make its executable available to the Odoo service account (on Windows, `rtlcss.cmd` on PATH). Example: `npm install -g rtlcss`. Version 4.4.0 was tested. Regenerate stale RTL CSS assets after installing the tool. Odoo can return unconverted CSS when rtlcss is missing; this is not a reason to force global direction in the addon.

## Persistence and recovery

Managed thumbnails are stored through the validated board lifecycle; external mutation, token minting and unauthorized binary retrieval are denied. Ordinary unrelated Odoo attachments retain their own behavior. Supported board operations continue to enforce revision checks. Recovery creates a populated board and idempotency receipt atomically. Retry uncertain responses with the original UUID and frozen request; do not create another UUID on an ambiguous response. Explicitly abandon only a confirmed terminal or rolled-back operation; local abandonment does not erase server receipts, committed copies or tombstones. Unsaved drawings remain in the editor, and a fresh operation is deliberate. Forced reload/browser termination can lose the in-memory request and unsaved drawing; durable cross-reload client recovery is not supported. Export PNG before leaving an unresolved session if necessary.

The quota guard changes transactional synchronization state; it does not maintain a separate board counter. Archived boards count toward the personal quota. Inheritance hooks remain subject to behavioral regression qualification.

## Windows observation and scope

Native development on Windows 11, Python 3.12.10 and PostgreSQL 16.11 passed the initial 89 named tests. Upstream filestore GC reported caught permission errors for `.__gc` files (nine in that development run); final qualification monitors retention and persistence. Do not delete historical evidence or modify upstream Odoo to suppress this observation. The final candidate, dependency adoption and release remain subject to consolidated C05 and Independent Quality acceptance. Do not infer platform-wide compatibility from this development configuration.

## Pillow decoder registration under Odoo

Odoo preinitializes a limited decoder set. Whiteboard explicitly imports its supported PNG, JPEG and WEBP plugins; this registers them in Pillow’s process-wide registry (including WEBP). Whiteboard opens images only with the intersection of these three formats and registered decoders, never an unrestricted fallback. No global initialization flag is changed and no full plugin initialization is forced. Deployments qualifying WEBP must have the corresponding native codec available. The wider impact on other Pillow consumers remains part of dependency/security review.
