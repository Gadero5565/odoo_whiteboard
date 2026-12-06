from odoo import api, models
from .attachment_guard import denied, managed, get_permit

_ASSOC = ('res_model', 'res_id', 'res_field')


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    def _whiteboard_managed(self):
        self.ensure_one()
        rec = self.sudo()
        return rec.res_model == 'whiteboard.board' and rec.res_field == 'thumbnail'

    def _whiteboard_check_read(self):
        self.ensure_one()
        target = self.env['whiteboard.board'].browse(self.sudo().res_id)
        if not target.exists():
            denied(self.env)
        target.check_access('read')
        self.check_access('read')

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for vals in vals_list:
            effective = dict(vals)
            missing = [key for key in _ASSOC if key not in effective]
            effective = {**self.default_get(missing), **effective} if missing else effective
            if managed(effective):
                get_permit(self).allow_create(self, effective)
                effective.update(public=False, access_token=False, type='binary', url=False,
                                 mimetype='image/jpeg')
                prepared.append(effective)
            else:
                # Resolve the association once so the base create cannot introduce
                # a managed destination through a second implicit default lookup.
                effective.setdefault('res_model', False)
                effective.setdefault('res_field', False)
                prepared.append(effective)
        if not any(managed(vals) for vals in prepared):
            return super().create(prepared)
        with self.env.cr.savepoint():
            result = super().create(prepared)
            for vals, rec in zip(prepared, result):
                if rec._whiteboard_managed():
                    if (not managed(vals) or any(rec.sudo()[key] != vals.get(key) for key in _ASSOC)
                            or rec.sudo().public or rec.sudo().access_token or rec.sudo().url
                            or rec.sudo().type != 'binary'):
                        denied(self.env)
            return result

    def write(self, vals):
        protected = []
        for rec in self.sudo():
            old = {key: rec[key] for key in _ASSOC}
            new = {**old, **{k: vals[k] for k in _ASSOC if k in vals}}
            if managed(old) or managed(new):
                if not managed(old) or old != new:
                    denied(self.env)
                protected.append(rec.res_id)
        if protected:
            get_permit(self).allow_write(self, protected, vals)
        return super().write(vals)

    def unlink(self):
        ids = [rec.res_id for rec in self.sudo() if rec._whiteboard_managed()]
        if ids:
            get_permit(self).allow_delete(self, ids)
        return super().unlink()

    def generate_access_token(self):
        if any(rec._whiteboard_managed() for rec in self):
            denied(self.env)
        return super().generate_access_token()

    def _get_raw_access_token(self):
        if self._whiteboard_managed():
            denied(self.env)
        return super()._get_raw_access_token()

    def _can_return_content(self, field_name=None, access_token=None):
        if self._whiteboard_managed():
            self._whiteboard_check_read()
            return False
        return super()._can_return_content(field_name, access_token)

    def _to_http_stream(self):
        stream = super()._to_http_stream()
        if self._whiteboard_managed():
            stream.public = False
        return stream
