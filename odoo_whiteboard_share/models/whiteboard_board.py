from odoo import fields, models


class WhiteboardBoard(models.Model):
    _inherit = "whiteboard.board"

    member_ids = fields.One2many(
        "whiteboard.board.member",
        "board_id",
        string="Members",
    )
