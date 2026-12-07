import json
from unittest.mock import patch

from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command
from odoo.tests.common import TransactionCase, tagged

from ..models.models import MAX_BOARD_NAME_LENGTH


@tagged("post_install", "-at_install")
class TestWhiteboardHooks(TransactionCase):
    """Generic extension points used by companion addons."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        group_user = cls.env.ref("base.group_user")
        Users = cls.env["res.users"].with_context(no_reset_password=True)
        cls.user_a = Users.create({
            "name": "Hooks User A",
            "login": "whiteboard_hooks_a",
            "email": "hooks-a@example.invalid",
            "company_id": company.id,
            "company_ids": [Command.set([company.id])],
            "group_ids": [Command.set([group_user.id])],
        })
        cls.user_b = Users.create({
            "name": "Hooks User B",
            "login": "whiteboard_hooks_b",
            "email": "hooks-b@example.invalid",
            "company_id": company.id,
            "company_ids": [Command.set([company.id])],
            "group_ids": [Command.set([group_user.id])],
        })
        cls.payload = json.dumps({
            "version": "5.3.0",
            "objects": [{"type": "rect", "left": 1, "top": 1, "width": 5, "height": 5}],
        })

    def _board(self, user, name):
        Board = self.env["whiteboard.board"].with_user(user)
        created = Board.create_board(name)
        saved = Board.save_my_board(created["id"], self.payload, None, name, created["revision"])
        self.assertTrue(saved.get("ok"), saved)
        return Board.browse(created["id"])

    def test_payload_has_owner_permissions(self):
        board = self._board(self.user_a, "Permissions board")
        data = self.env["whiteboard.board"].with_user(self.user_a).get_board_data(board.id)
        self.assertEqual(data["permissions"], {
            "is_owner": True,
            "can_write": True,
            "can_rename": True,
            "can_manage": True,
            "uses_lock": False,
        })

    def test_write_calls_field_check(self):
        board = self._board(self.user_a, "Field check board")
        Board = type(self.env["whiteboard.board"])
        with patch.object(Board, "_check_board_write_fields", side_effect=AccessError("blocked")):
            with self.assertRaises(AccessError):
                board.with_context(
                    whiteboard_expected_revision=board.revision,
                ).write({"data_json": self.payload})

    def test_duplicate_own_board(self):
        board = self._board(self.user_a, "Original")
        Board = self.env["whiteboard.board"].with_user(self.user_a)
        result = Board.duplicate_board(board.id)
        self.assertNotIn("error", result)
        copy = Board.browse(result["id"])
        self.assertNotEqual(copy.id, board.id)
        self.assertEqual(copy.name, "Original (copy)")
        self.assertEqual(json.loads(copy.data_json), json.loads(board.data_json))
        self.assertEqual(copy.user_id, self.user_a)
        self.assertEqual(result["permissions"]["is_owner"], True)

    def test_duplicate_twice_gets_unique_name(self):
        board = self._board(self.user_a, "Twice")
        Board = self.env["whiteboard.board"].with_user(self.user_a)
        first = Board.duplicate_board(board.id)
        second = Board.duplicate_board(board.id)
        self.assertNotIn("error", second)
        self.assertNotEqual(first["name"], second["name"])
        self.assertTrue(second["name"].startswith("Twice (copy"))

    def test_duplicate_long_name_fits(self):
        long_name = "L" * (MAX_BOARD_NAME_LENGTH - 2)
        board = self._board(self.user_a, long_name)
        result = self.env["whiteboard.board"].with_user(self.user_a).duplicate_board(board.id)
        self.assertNotIn("error", result)
        self.assertLessEqual(len(result["name"]), MAX_BOARD_NAME_LENGTH)
        self.assertTrue(result["name"].endswith("(copy)"))

    def test_duplicate_other_users_board_denied(self):
        board = self._board(self.user_a, "Private")
        Board = self.env["whiteboard.board"].with_user(self.user_b)
        before = Board.search_count([("user_id", "=", self.user_b.id)])
        result = Board.duplicate_board(board.id)
        self.assertIn("error", result)
        self.assertEqual(Board.search_count([("user_id", "=", self.user_b.id)]), before)

    def test_board_status_for_owner(self):
        board = self._board(self.user_a, "Status board")
        status = self.env["whiteboard.board"].with_user(self.user_a).get_board_status(board.id)
        self.assertEqual(status["revision"], board.revision)
        self.assertEqual(status["permissions"]["can_write"], True)
        self.assertNotIn("error", status)

    def test_board_status_denied_is_flagged(self):
        board = self._board(self.user_a, "Hidden status board")
        Board = self.env["whiteboard.board"].with_user(self.user_b)
        status = Board.get_board_status(board.id)
        self.assertIn("error", status)
        self.assertIs(status.get("access_denied"), True)
        self.assertNotIn("revision", status)

    def test_denied_load_and_save_are_flagged(self):
        board = self._board(self.user_a, "Flagged board")
        Board = self.env["whiteboard.board"].with_user(self.user_b)
        self.assertIs(Board.get_board_data(board.id).get("access_denied"), True)
        saved = Board.save_my_board(board.id, self.payload, None, "Flagged board", board.revision)
        self.assertIs(saved.get("access_denied"), True)

    # -- without a companion addon, direct writes keep the core behavior -----

    def _rpc_write(self, user, board, vals, context):
        from odoo.service.model import call_kw
        return call_kw(
            self.env["whiteboard.board"].with_user(user),
            "write",
            [[board.id], vals],
            {"context": context},
        )

    def test_core_direct_write_needs_no_turn(self):
        board = self._board(self.user_a, "Core direct write")
        Board = self.env["whiteboard.board"].with_user(self.user_a)
        self.assertEqual(Board.acquire_board_lock(board.id), {"ok": True, "lock": False})
        self.assertIs(Board.get_board_status(board.id)["lock"], False)
        new_payload = json.dumps({
            "version": "5.3.0",
            "objects": [{"type": "circle", "left": 4, "top": 4, "radius": 2}],
        })
        before = board.revision
        self._rpc_write(
            self.user_a, board, {"data_json": new_payload},
            {"whiteboard_expected_revision": before},
        )
        self.assertEqual(board.revision, before + 1)
        self.assertEqual(json.loads(board.data_json), json.loads(new_payload))

    def test_core_direct_write_keeps_revision_check(self):
        board = self._board(self.user_a, "Core revision check")
        stale = board.revision - 1
        for context in ({}, {"whiteboard_expected_revision": stale}):
            with self.subTest(context=context), self.assertRaises(ValidationError):
                self._rpc_write(self.user_a, board, {"data_json": self.payload}, context)

    def test_core_direct_write_other_user_denied(self):
        board = self._board(self.user_a, "Core other user")
        with self.assertRaises(AccessError):
            self._rpc_write(
                self.user_b, board, {"data_json": self.payload},
                {"whiteboard_expected_revision": board.revision},
            )
