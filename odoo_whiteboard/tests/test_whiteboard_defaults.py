import base64
import json

from odoo.exceptions import ValidationError
from odoo.fields import Command
from odoo.tests.common import TransactionCase, tagged

from ..models.models import MAX_BOARD_NAME_LENGTH


@tagged("post_install", "-at_install")
class TestWhiteboardCreateDefaults(TransactionCase):
    """Values that reach create() through defaults must be validated too.

    Odoo fills missing fields from ``default_<field>`` context keys and from
    ``ir.default`` before storing the record, so validating only explicit
    ``vals`` would let an RPC caller bypass payload, thumbnail and name checks.
    """

    def setUp(self):
        super().setUp()
        company = self.env.company
        self.user = self.env["res.users"].with_context(
            no_reset_password=True,
        ).create({
            "name": "Whiteboard Defaults User",
            "login": "whiteboard_defaults_user",
            "email": "whiteboard-defaults@example.invalid",
            "company_id": company.id,
            "company_ids": [Command.set([company.id])],
            "group_ids": [Command.set([self.env.ref("base.group_user").id])],
        })
        self.Board = self.env["whiteboard.board"].with_user(self.user)

    def _unsafe_payload(self):
        return json.dumps({
            "objects": [{
                "type": "rect",
                "sourcePath": "https://example.com/path.json",
            }],
        })

    def _fake_image(self):
        return base64.b64encode(b"not an image").decode("ascii")

    def test_context_default_data_json_is_validated(self):
        with self.assertRaises(ValidationError):
            self.Board.with_context(
                default_data_json=self._unsafe_payload(),
            ).create({"name": "Context payload"})

    def test_context_default_thumbnail_is_validated(self):
        with self.assertRaises(ValidationError):
            self.Board.with_context(
                default_thumbnail=self._fake_image(),
            ).create({"name": "Context thumbnail"})

    def test_context_default_name_is_validated(self):
        with self.assertRaises(ValidationError):
            self.Board.with_context(
                default_name="x" * (MAX_BOARD_NAME_LENGTH + 1),
            ).create({})

    def test_context_default_name_is_normalized(self):
        board = self.Board.with_context(
            default_name="   Spaced   name   ",
        ).create({})

        self.assertEqual(
            board.name,
            self.Board._validated_board_name("   Spaced   name   "),
        )

    def test_user_default_data_json_is_validated(self):
        self.env["ir.default"].set(
            "whiteboard.board",
            "data_json",
            self._unsafe_payload(),
            user_id=self.user.id,
        )

        with self.assertRaises(ValidationError):
            self.Board.create({"name": "User default payload"})

    def test_valid_context_default_data_json_is_accepted(self):
        payload = json.dumps({"objects": []})

        board = self.Board.with_context(
            default_data_json=payload,
        ).create({"name": "Valid context payload"})

        self.assertEqual(
            json.loads(board.data_json),
            json.loads(self.Board._validated_data_json(payload)),
        )
