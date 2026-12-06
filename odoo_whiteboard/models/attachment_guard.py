"""Private, transaction-scoped capability. No RPC context is trusted."""
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
import base64
import hashlib

from odoo.exceptions import AccessError

_PERMIT = ContextVar('whiteboard_thumbnail_permit', default=None)


def denied(env):
    raise AccessError(env._('Whiteboard thumbnails must be managed through the board.'))


def managed(values):
    return values.get('res_model') == 'whiteboard.board' and values.get('res_field') == 'thumbnail'


def digest_thumbnail(value):
    return hashlib.sha256(base64.b64decode(value, validate=True)).hexdigest() if value else None


def raw_digest(attachment, raw):
    value = attachment._fields['raw'].convert_to_cache(raw, attachment)
    return hashlib.sha256(value.content).hexdigest() if value else None


class Permit:
    def __init__(self, cr, mode, boards=(), expected=None, new=()):
        self.cr = cr
        self.mode = mode
        self.boards = frozenset(boards)
        self.expected = expected
        self.new = Counter(new)
        self.created = set()

    def allow_create(self, attachment, values):
        bid = values.get('res_id')
        if self.mode == 'write' and bid in self.boards and self.expected:
            if raw_digest(attachment, values.get('raw')) == self.expected:
                return
        if self.mode == 'create' and bid and bid not in self.created:
            self.cr.execute('SELECT user_id,company_id,name_key FROM whiteboard_board WHERE id=%s', [bid])
            row = self.cr.fetchone()
            if row:
                key = (*row, raw_digest(attachment, values.get('raw')))
                if self.new[key] > 0:
                    self.new[key] -= 1
                    self.created.add(bid)
                    return
        denied(attachment.env)

    def allow_write(self, attachment, ids, vals):
        if not (self.mode == 'write' and set(ids) <= self.boards
                and set(vals) == {'raw'} and self.expected
                and raw_digest(attachment, vals['raw']) == self.expected):
            denied(attachment.env)

    def allow_delete(self, attachment, ids):
        if not (set(ids) <= self.boards and
                (self.mode == 'unlink' or (self.mode == 'write' and not self.expected))):
            denied(attachment.env)


@contextmanager
def scope(cr, mode, boards=(), expected=None, new=()):
    permit = Permit(cr, mode, boards, expected, new)
    token = _PERMIT.set(permit)
    try:
        yield permit
    finally:
        _PERMIT.reset(token)


def get_permit(attachment):
    permit = _PERMIT.get()
    if permit is None or permit.cr is not attachment.env.cr or not attachment.env.su:
        denied(attachment.env)
    return permit
