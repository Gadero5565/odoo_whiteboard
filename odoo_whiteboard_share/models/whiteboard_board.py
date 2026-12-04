from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.fields import Domain

# Fields a member with the editor role may change on a board it does not own.
EDITOR_WRITABLE_FIELDS = {"data_json", "thumbnail"}


class WhiteboardBoard(models.Model):
    _inherit = "whiteboard.board"

    member_ids = fields.One2many(
        "whiteboard.board.member",
        "board_id",
        string="Members",
    )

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

        if permissions["is_owner"]:
            return permissions

        member = self._current_member(board)
        permissions["can_write"] = member.role == "editor"
        return permissions

    def _check_board_write_fields(self, vals):
        super()._check_board_write_fields(vals)

        if self.env.su:
            return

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
