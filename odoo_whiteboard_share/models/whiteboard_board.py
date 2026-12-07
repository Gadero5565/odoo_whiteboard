from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.fields import Domain

# Fields a member with the editor role may change on a board it does not own.
EDITOR_WRITABLE_FIELDS = {"data_json", "thumbnail"}

# Saved content: the fields whose write bumps the board revision in the
# core module (its ``saved_content_fields``). On a shared board only the turn
# holder may change them, whatever the write path (editor save, ORM or RPC).
CONTENT_FIELDS = {"name", "data_json", "thumbnail"}

# Edit turn on shared boards.
LOCK_FIELDS = {"lock_user_id", "lock_expires_at"}
LOCK_TTL_SECONDS = 30       # an idle holder loses the turn after this
LOCK_GRACE_SECONDS = 2      # kept after a save, to continue or hand over


class WhiteboardBoard(models.Model):
    _inherit = "whiteboard.board"

    member_ids = fields.One2many(
        "whiteboard.board.member",
        "board_id",
        string="Members",
    )
    # Server-controlled: only changed through acquire_board_lock/save_my_board.
    lock_user_id = fields.Many2one(
        "res.users",
        string="Editing",
        ondelete="set null",
        copy=False,
        readonly=True,
    )
    lock_expires_at = fields.Datetime(copy=False, readonly=True)

    def _lock_write_allowed(self):
        """The turn is only set by this module's own sudo calls; a client
        cannot forge it by passing the internal context through RPC."""
        return self.env.su and self.env.context.get("whiteboard_lock_internal")

    @api.model_create_multi
    def create(self, vals_list):
        if not self._lock_write_allowed():
            vals_list = [
                {k: v for k, v in vals.items() if k not in LOCK_FIELDS}
                for vals in vals_list
            ]
        return super().create(vals_list)

    def write(self, vals):
        if not self._lock_write_allowed():
            vals = {k: v for k, v in vals.items() if k not in LOCK_FIELDS}
            if not vals:
                return True
        return super().write(vals)

    @api.model
    def _board_access_domain(self, access_mode="read"):
        own_domain = super()._board_access_domain(access_mode=access_mode)

        if access_mode == "read":
            member_leaf = ("member_ids.user_id", "=", self.env.uid)
        else:
            member_leaf = ("member_ids", "any", [
                ("user_id", "=", self.env.uid),
                ("role", "=", "editor"),
            ])

        return list(
            Domain(own_domain)
            | Domain([("active", "=", True), member_leaf])
        )

    @api.model
    def get_user_boards(self, offset=0, limit=None, current_board_id=None):
        result = super().get_user_boards(
            offset=offset,
            limit=limit,
            current_board_id=current_board_id,
        )

        if current_board_id and not result.get("current_board"):
            board = self._get_accessible_board(
                current_board_id,
                access_mode="read",
            )
            listed_ids = {item["id"] for item in result.get("boards", [])}

            if board and board.id not in listed_ids:
                result["current_board"] = self._board_list_item(board)

        return result

    def _current_member(self, board):
        return self.env["whiteboard.board.member"].sudo().search([
            ("board_id", "=", board.id),
            ("user_id", "=", self.env.uid),
        ], limit=1)

    def _board_permissions(self, board):
        permissions = super()._board_permissions(board)
        permissions["uses_lock"] = self._is_shared(board)

        if permissions["is_owner"]:
            return permissions

        member = self._current_member(board)
        permissions["can_write"] = member.role == "editor"
        return permissions

    # -- edit turn ---------------------------------------------------------

    def _is_shared(self, board):
        return bool(board.sudo().member_ids)

    def _lock_row(self, board):
        """Lock the board row and return (holder id, expires_at) as stored."""
        board.flush_recordset(["lock_user_id", "lock_expires_at"])
        self.env.cr.execute(
            "SELECT lock_user_id, lock_expires_at FROM whiteboard_board "
            "WHERE id = %s FOR UPDATE",
            [board.id],
        )
        return self.env.cr.fetchone() or (None, None)

    def _set_turn(self, board, user_id, seconds):
        board.sudo().with_context(whiteboard_lock_internal=True).write({
            "lock_user_id": user_id,
            "lock_expires_at": fields.Datetime.now() + timedelta(seconds=seconds),
        })

    def _board_lock_info(self, board):
        board = board.sudo()
        now = fields.Datetime.now()

        if not board.lock_user_id or not board.lock_expires_at or board.lock_expires_at <= now:
            return False

        return {
            "user_name": board.lock_user_id.name,
            "is_mine": board.lock_user_id.id == self.env.uid,
            "expires_in": (board.lock_expires_at - now).total_seconds(),
        }

    @api.model
    def acquire_board_lock(self, board_id):
        board = self._get_accessible_board(board_id, access_mode="write")

        if not board or not self._is_shared(board):
            return super().acquire_board_lock(board_id)

        holder_id, expires_at = self._lock_row(board)
        free = not holder_id or not expires_at or expires_at <= fields.Datetime.now()

        if free or holder_id == self.env.uid:
            self._set_turn(board, self.env.uid, LOCK_TTL_SECONDS)
            return {"ok": True, "lock": self._board_lock_info(board)}

        return {"ok": False, "lock": self._board_lock_info(board)}

    @api.model
    def save_my_board(self, board_id, data_json, thumbnail_data_url=None,
                      name=None, expected_revision=None):
        board = self._get_accessible_board(board_id, access_mode="write")

        if not board or not self._is_shared(board):
            return super().save_my_board(
                board_id, data_json, thumbnail_data_url, name, expected_revision,
            )

        holder_id, expires_at = self._lock_row(board)

        if (
            holder_id != self.env.uid
            or not expires_at
            or expires_at <= fields.Datetime.now()
        ):
            return {
                "error": _("Another user is editing this board."),
                "locked": True,
                "lock": self._board_lock_info(board),
            }

        result = super().save_my_board(
            board_id, data_json, thumbnail_data_url, name, expected_revision,
        )

        if result.get("ok"):
            # Keep the turn briefly so the same user can go on drawing.
            self._set_turn(board, self.env.uid, LOCK_GRACE_SECONDS)

        return result

    def _check_board_write_fields(self, vals):
        super()._check_board_write_fields(vals)

        if self.env.su:
            return

        if CONTENT_FIELDS.intersection(vals):
            self._check_content_turn()

        for board in self:
            if board.user_id.id == self.env.uid:
                continue

            forbidden = set(vals) - EDITOR_WRITABLE_FIELDS

            if "name" in forbidden and (
                " ".join(str(vals["name"] or "").split()) == board.name
            ):
                forbidden.discard("name")

            if forbidden:
                raise AccessError(_(
                    "Only the board owner can rename, archive, delete or "
                    "share this board."
                ))

    def _check_content_turn(self):
        """Require the current user's live edit turn to change the saved
        content (drawing or name) of a shared board. Personal boards have no
        turn."""
        # Access first, so a user without write access learns nothing about
        # the board's sharing or turn.
        self.check_access("write")
        for board in self:
            if not self._is_shared(board):
                continue
            holder_id, expires_at = self._lock_row(board)
            # Read the time after the row lock: the wait may outlast the turn.
            now = fields.Datetime.now()
            if holder_id != self.env.uid or not expires_at or expires_at <= now:
                raise AccessError(_(
                    "Take the edit turn before changing this shared board."
                ))
