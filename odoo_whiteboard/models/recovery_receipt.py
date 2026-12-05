from odoo import fields, models
from .schema import verify_unique


class WhiteboardRecoveryReceipt(models.Model):
    _name = 'whiteboard.recovery.receipt'
    _description = 'Internal Whiteboard recovery receipt'

    user_id = fields.Many2one('res.users', required=True, ondelete='cascade')
    # Integer scope preserves the receipt if its company or source is deleted.
    company_ref = fields.Integer(required=True)
    operation_id = fields.Char(required=True, size=36)
    source_board_ref = fields.Integer(required=True)
    payload_digest = fields.Char(required=True, size=64)
    board_id = fields.Many2one('whiteboard.board', ondelete='set null')
    created_board_ref = fields.Integer(required=True)
    created_revision = fields.Integer(required=True)
    _operation_unique = models.Constraint('UNIQUE (user_id, operation_id)', 'Recovery operation already exists.')

    def init(self):
        super().init()
        verify_unique(self.env.cr, 'whiteboard_recovery_receipt', ('user_id', 'operation_id'))
