from odoo import fields, models
from .schema import verify_unique


class WhiteboardQuotaGuard(models.Model):
    _name = 'whiteboard.quota.guard'
    _description = 'Internal Whiteboard transaction guard'
    _log_access = False

    user_id = fields.Many2one('res.users', required=True, ondelete='cascade')
    generation = fields.Boolean(required=True, default=False)
    _owner_unique = models.Constraint('UNIQUE (user_id)', 'One guard per owner.')

    def init(self):
        super().init()
        verify_unique(self.env.cr, 'whiteboard_quota_guard', ('user_id',))
