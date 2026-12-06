"""Focused regression additions. Concurrency and HTTP tests also require C05."""
import base64
import json
import uuid
import psycopg2
from io import BytesIO

from PIL import Image
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestWhiteboardCorrective(TransactionCase):
    def setUp(self):
        super().setUp()
        self.owner = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'W20 corrective owner', 'login': 'w20_corrective_owner',
            'company_id': self.env.company.id, 'company_ids': [Command.set([self.env.company.id])],
            'group_ids': [Command.set([self.env.ref('base.group_user').id])],
        })
        self.Board = self.env['whiteboard.board'].with_user(self.owner)

    def image(self):
        b = BytesIO()
        Image.new('RGB', (40, 30), 'red').save(b, format='PNG')
        return base64.b64encode(b.getvalue()).decode('ascii')

    def test_canonical_key_server_controlled(self):
        board = self.Board.with_context(default_name_key='fake').create({'name': '  A  Name ', 'name_key': 'fake'})
        self.assertEqual(board.name_key, 'a name')
        board.write({'name_key': 'fake'})
        self.assertEqual(board.name_key, 'a name')
        board.write({'name': 'Another  Name', 'name_key': 'fake'})
        self.assertEqual(board.name_key, 'another name')
        with self.assertRaises((ValidationError, psycopg2.errors.UniqueViolation)), self.env.cr.savepoint():
            self.Board.create({'name': ' ANOTHER NAME '})

    def test_managed_attachment_and_legitimate_lifecycle(self):
        board = self.Board.create({'name': 'Private', 'thumbnail': self.image()})
        Attachment = self.env['ir.attachment'].with_user(self.owner)
        att = Attachment.sudo().search([('res_model','=','whiteboard.board'),('res_field','=','thumbnail'),('res_id','=',board.id)]).with_user(self.owner)
        self.assertEqual(len(att), 1)
        for vals in ({'public': True}, {'access_token': 'bad'}, {'raw': b'bad'}, {'res_field': False}, {'res_id': 0}):
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                att.with_context(whiteboard_internal=True).write(vals)
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            att.generate_access_token()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            att.unlink()
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            Attachment.with_context(default_res_model='whiteboard.board', default_res_field='thumbnail', default_res_id=board.id).create({'name':'Injected','raw': b'bad'})
        # The ordinary validated board path must still work.
        board.with_context(whiteboard_expected_revision=board.revision).write({'thumbnail': self.image()})
        board.with_context(whiteboard_expected_revision=board.revision).write({'thumbnail': False})
        self.assertFalse(att.exists())
        board.with_context(whiteboard_expected_revision=board.revision).write({'thumbnail': self.image()})
        board.unlink()
        self.assertFalse(board.exists())
        ordinary = Attachment.create({'name': 'Ordinary attachment', 'raw': b'ordinary'})
        ordinary.write({'name': 'Ordinary renamed'})
        self.assertEqual(ordinary.name, 'Ordinary renamed')
        ordinary.unlink()

    def test_payload_errors_are_controlled(self):
        board = self.Board.create({'name': 'Invalid probes'})
        for obj in ({'type': []}, {'type': {}}, {'type': 'rect', 'wbType': []},
                    {'type': 'rect', 'left': 10**400}, {'type': 'path', 'path': [[[]]]},
                    {'type': 'path', 'path': [['M', 1]]}, {'type': 'i-text', 'text': '\ud800'}):
            with self.assertRaises(ValidationError), self.env.cr.savepoint():
                board.with_context(whiteboard_expected_revision=0).write({'data_json': json.dumps({'objects':[obj]})})
            self.assertEqual(board.revision, 0)
        valid = json.dumps({'objects':[{'type':'path','path':[['M',1,2],['C',1,2,3,4,5,6],['Z']]}]})
        board.with_context(whiteboard_expected_revision=0).write({'data_json': valid})
        self.assertEqual(board.revision, 1)

    def test_recovery_replay_and_deleted_tombstone(self):
        source = self.Board.create({'name':'Winning board'})
        op = str(uuid.uuid4())
        data = json.dumps({'objects':[{'type':'rect','left':1}]})
        args = [source.id, op, source.name, data, self.image()]
        one = self.Board.recover_conflict_copy(*args)
        self.assertTrue(one.get('ok'), one)
        two = self.Board.recover_conflict_copy(*args)
        self.assertTrue(two.get('replayed'), two)
        self.assertEqual(one['board']['id'], two['board']['id'])
        copy = self.Board.browse(one['board']['id'])
        self.assertEqual(json.loads(copy.data_json), json.loads(data))
        self.assertEqual(source.revision, 0)
        mismatch = self.Board.recover_conflict_copy(source.id, op, source.name, '{}', args[-1])
        self.assertIn('error', mismatch)
        copy.write({'name':'Updated recovered board'})
        self.assertTrue(self.Board.recover_conflict_copy(*args)['changed'])
        copy.unlink()
        self.assertTrue(self.Board.recover_conflict_copy(*args)['terminal'])
        self.assertEqual(self.Board.search_count([]), 1)

    def test_early_supported_image_formats(self):
        # Do not call Image.init() or import plugins in this test: the addon
        # must register its supported decoders in the normal Odoo runtime.
        self.assertTrue(all(fmt in Image.OPEN for fmt in ('PNG', 'JPEG', 'WEBP')))
        invalid = base64.b64encode(b'not an image').decode('ascii')
        self.assertFalse(self.Board._extract_thumbnail_base64(invalid)[0])
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.Board.create({'name': 'Malformed thumbnail', 'thumbnail': invalid})
        fixtures = {'PNG': 'iVBORw0KGgoAAAANSUhEUgAAAGAAAABACAIAAABqVuVZAAAAnElEQVR4nO3QQRHAIADAMMDLjGEOm1Ow65M9EgW9zmefwbd1O+DvDAoGBYOCQcGgYFAwKBgUDAoGBYOCQcGgYFAwKBgUDAoGBYOCQcGgYFAwKBgUDAoGBYOCQcGgYFAwKBgUDAoGBYOCQcGgYFAwKBgUDAoGBYOCQcGgYFAwKBgUDAoGBYOCQcGgYFAwKBgUDAoGBYOCQcGgYFB4AZbrAa7/vKXTAAAAAElFTkSuQmCC', 'JPEG': '/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCABAAGADASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDl6KKK+oPnwooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKAP/9k=', 'WEBP': 'UklGRlIAAABXRUJQVlA4IEYAAABwBACdASpgAEAAPm02mUmkIyKhIWgAgA2JaQB2APwAABZkSJEiRIkSJEiPoAD+7ylH//yU1/jblq//+FW4Yhk6AAAAAAAA', 'GIF': 'R0lGODdhYABAAIEAACVipwAAAAAAAAAAACwAAAAAYABAAEAIgAABCBxIsKDBgwgTKlzIsKHDhxAjSpxIsaLFixgzatzIsaPHjyBDihxJsqTJkyhTqlzJsqXLlzBjypxJs6bNmzhz6tzJs6fPn0CDCh1KtKjRo0iTKl3KtKnTp1CjSp1KtarVq1izat3KtavXr2DDih1LtqzZs2jTql3Ltq3bkwEBADs='}
        for fmt, data in fixtures.items():
            ok, result = self.Board._extract_thumbnail_base64(data)
            if fmt == 'GIF':
                self.assertFalse(ok)
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    self.Board.create({'name': 'Unsupported GIF', 'thumbnail': data})
            else:
                self.assertTrue(ok, result)
                with Image.open(BytesIO(base64.b64decode(result)), formats=['JPEG']) as im:
                    self.assertEqual(im.size, (96, 64))
                    self.assertEqual(im.format, 'JPEG')
                wrong = 'jpeg' if fmt == 'PNG' else 'png'
                with self.assertRaises(ValidationError), self.env.cr.savepoint():
                    self.Board.create({'name': 'Mismatch '+fmt, 'thumbnail': 'data:image/'+wrong+';base64,'+data})

    def test_recovery_rollback_retry_and_tombstone_new_operation(self):
        source = self.Board.create({'name': 'Original recovery source'})
        operation = str(uuid.uuid4())
        data = json.dumps({'objects': [{'type': 'rect', 'left': 7}]})
        args = [source.id, operation, source.name, data, self.image()]
        class Rollback(Exception):
            pass
        with self.assertRaises(Rollback), self.env.cr.savepoint():
            self.assertTrue(self.Board.recover_conflict_copy(*args)['ok'])
            raise Rollback()
        self.assertEqual(self.Board.search_count([]), 1)
        self.assertFalse(self.env['whiteboard.recovery.receipt'].sudo().search_count([('user_id', '=', self.owner.id)]))
        result = self.Board.recover_conflict_copy(*args)
        self.assertTrue(result['ok'])
        self.Board.browse(result['board']['id']).unlink()
        self.assertTrue(self.Board.recover_conflict_copy(*args)['terminal'])
        new_op = str(uuid.uuid4())
        second = self.Board.recover_conflict_copy(source.id, new_op, source.name, data, args[-1])
        self.assertTrue(second['ok'])
        self.assertNotEqual(result['board']['id'], second['board']['id'])
        self.assertTrue(self.Board.recover_conflict_copy(*args)['terminal'])
        self.assertEqual(source.revision, 0)
        self.assertEqual(self.Board.search_count([]), 2)
