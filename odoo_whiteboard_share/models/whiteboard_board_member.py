from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class WhiteboardBoardMember(models.Model):
    _name = "whiteboard.board.member"
    _description = "Whiteboard Board Member"
    _order = "id"

    board_id = fields.Many2one(
        "whiteboard.board",
        required=True,
        ondelete="cascade",
        index=True,
    )
    user_id = fields.Many2one(
        "res.users",
        required=True,
        ondelete="cascade",
        index=True,
        domain="[('share', '=', False)]",
    )
    role = fields.Selection(
        [("editor", "Editor"), ("viewer", "Viewer")],
        required=True,
        default="viewer",
    )
    company_id = fields.Many2one(
        related="board_id.company_id",
        store=True,
        index=True,
    )

    _unique_board_user = models.UniqueIndex(
        "(board_id, user_id)",
        "This user already has access to the board.",
    )

    def write(self, vals):
        # ir.access is checked before the write only: moving a row of one's
        # own board to another board would grant access to that board.
        if (
            "board_id" in vals
            and not self.env.su
            and any(member.board_id.id != vals["board_id"] for member in self)
        ):
            raise AccessError(_("A membership cannot be moved to another board."))

        result = super().write(vals)
        # Re-check access on the rows as they are now.
        self.check_access("write")
        return result

    @api.constrains("board_id", "user_id")
    def _check_member_user(self):
        for member in self.sudo():
            user = member.user_id
            board = member.board_id

            if user.share:
                raise ValidationError(
                    _("Boards can only be shared with internal users.")
                )

            if user == board.user_id:
                raise ValidationError(
                    _("The board owner cannot be added as a member.")
                )

            if board.company_id and board.company_id not in user.company_ids:
                raise ValidationError(
                    _("Members must belong to the board's company.")
                )
