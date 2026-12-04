{
    "name": "Whiteboard Sharing",
    "summary": "Share private whiteboards with internal users as editors or viewers",
    # Plain text on purpose: without it Odoo renders README.md as reStructuredText.
    "description": (
        "Share a whiteboard with internal users of its company as editor or "
        "viewer. Only the owner manages access, and one person edits a shared "
        "board at a time. See README.md for details."
    ),
    "version": "20.0.1.0.0",
    "category": "Productivity",
    "author": "JP Rodríguez",
    "license": "LGPL-3",
    "depends": ["odoo_whiteboard"],
    "data": [
        "security/ir.access.csv",
        "views/whiteboard_board_views.xml",
    ],
    "installable": True,
    "application": False,
}
