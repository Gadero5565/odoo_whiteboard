from odoo import models


class IrBinary(models.AbstractModel):
    _inherit = 'ir.binary'

    def _find_record(self, xmlid=None, res_model='ir.attachment', res_id=None,
                     access_token=None, field=None):
        # Pre-resolve as the original caller, before either token shortcut.
        record = (self.env.ref(xmlid, False) if xmlid else
                  self.env[res_model].browse(res_id).exists()
                  if res_id is not None and res_model in self.env else None)
        if record:
            if record._name == 'whiteboard.board':
                record.check_access('read')
                access_token = None
            elif record._name == 'ir.attachment' and record._whiteboard_managed():
                record._whiteboard_check_read()
                access_token = None
        return super()._find_record(xmlid=xmlid, res_model=res_model, res_id=res_id,
                                    access_token=access_token, field=field)
