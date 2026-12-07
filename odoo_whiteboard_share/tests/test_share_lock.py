import json
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import tagged

from .common import ShareCase


@tagged("post_install", "-at_install")
class TestShareLock(ShareCase):
    """Edit turn on shared boards: one editor at a time."""

    def setUp(self):
        super().setUp()
        self.add_member(self.editor, "editor")
        self.add_member(self.viewer, "viewer")

    def _acquire(self, user):
        return self.Board(user).acquire_board_lock(self.board.id)

    def _save(self, user, revision=None):
        if revision is None:
            revision = self.board.revision
        return self.Board(user).save_my_board(
            self.board.id, self.payload, None, "Shared board", revision,
        )

    def _expire_turn(self):
        self.board.sudo().with_context(whiteboard_lock_internal=True).write({
            "lock_expires_at": fields.Datetime.now() - timedelta(seconds=1),
        })

    def test_acquire_free_turn(self):
        result = self._acquire(self.editor)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["lock"]["is_mine"], True)
        self.assertEqual(result["lock"]["user_name"], self.editor.name)
        self.assertGreater(result["lock"]["expires_in"], 25)
        self.assertLessEqual(result["lock"]["expires_in"], 30)
        self.assertEqual(self.board.lock_user_id, self.editor)

    def test_second_acquire_denied(self):
        self._acquire(self.editor)
        result = self._acquire(self.owner)
        self.assertFalse(result["ok"])
        self.assertEqual(result["lock"]["user_name"], self.editor.name)
        self.assertEqual(result["lock"]["is_mine"], False)
        self.assertNotIn("user_id", result["lock"])
        self.assertEqual(self.board.lock_user_id, self.editor)

    def test_holder_renews(self):
        self._acquire(self.editor)
        self.board.sudo().with_context(whiteboard_lock_internal=True).write({
            "lock_expires_at": fields.Datetime.now() + timedelta(seconds=5),
        })
        result = self._acquire(self.editor)
        self.assertTrue(result["ok"])
        self.assertGreater(result["lock"]["expires_in"], 25)

    def test_viewer_cannot_acquire(self):
        result = self._acquire(self.viewer)
        self.assertFalse(result["ok"])
        self.assertIs(result.get("access_denied"), True)
        self.assertFalse(self.board.lock_user_id)

    def test_status_shows_lock_to_members_only(self):
        self._acquire(self.editor)
        status = self.Board(self.viewer).get_board_status(self.board.id)
        self.assertEqual(status["lock"]["user_name"], self.editor.name)
        self.assertEqual(status["lock"]["is_mine"], False)
        self.assertEqual(status["revision"], self.board.revision)
        denied = self.Board(self.stranger).get_board_status(self.board.id)
        self.assertIs(denied.get("access_denied"), True)
        self.assertNotIn("lock", denied)

    def test_save_without_turn_denied(self):
        before = self.board.revision
        result = self._save(self.editor)
        self.assertIs(result.get("locked"), True, result)
        self.assertIn("error", result)
        self._acquire(self.owner)
        self.assertIs(self._save(self.editor).get("locked"), True)
        self.assertEqual(self.board.revision, before)

    def test_save_releases_after_grace(self):
        self._acquire(self.editor)
        result = self._save(self.editor)
        self.assertTrue(result.get("ok"), result)
        remaining = (self.board.lock_expires_at - fields.Datetime.now()).total_seconds()
        self.assertGreater(remaining, 0)
        self.assertLessEqual(remaining, 2)
        self.assertEqual(self.board.lock_user_id, self.editor)

    def test_expired_turn_can_be_taken(self):
        self._acquire(self.editor)
        self._expire_turn()
        result = self._acquire(self.owner)
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.board.lock_user_id, self.owner)
        status = self.Board(self.viewer).get_board_status(self.board.id)
        self.assertEqual(status["lock"]["user_name"], self.owner.name)

    def test_status_without_holder(self):
        status = self.Board(self.editor).get_board_status(self.board.id)
        self.assertIs(status["lock"], False)
        self._acquire(self.editor)
        self._expire_turn()
        self.assertIs(self.Board(self.editor).get_board_status(self.board.id)["lock"], False)

    def test_lock_fields_not_writable_directly(self):
        self.board.with_user(self.owner).write({
            "lock_user_id": self.owner.id,
            "lock_expires_at": fields.Datetime.now() + timedelta(hours=1),
        })
        self.assertFalse(self.board.lock_user_id)
        self.assertFalse(self.board.lock_expires_at)

    def test_shared_permissions_use_lock(self):
        for user in (self.owner, self.editor, self.viewer):
            with self.subTest(user=user.login):
                data = self.Board(user).get_board_data(self.board.id)
                self.assertIs(data["permissions"]["uses_lock"], True)

    def test_personal_board_has_no_turn(self):
        Board = self.Board(self.stranger)
        created = Board.create_board("Personal board")
        data = Board.get_board_data(created["id"])
        self.assertIs(data["permissions"]["uses_lock"], False)
        saved = Board.save_my_board(
            created["id"], self.payload, None, "Personal board", created["revision"],
        )
        self.assertTrue(saved.get("ok"), saved)
        self.assertIs(Board.get_board_status(created["id"])["lock"], False)

    # -- direct ORM/RPC writes follow the same turn rule as saves ----------

    def _other_payload(self):
        return json.dumps({
            "version": "5.3.0",
            "objects": [{"type": "circle", "left": 2, "top": 2, "radius": 3}],
        })

    def _direct_write(self, user, revision=None):
        if revision is None:
            revision = self.board.revision
        return self.board.with_user(user).with_context(
            whiteboard_expected_revision=revision,
        ).write({"data_json": self._other_payload()})

    def test_direct_write_without_turn_denied(self):
        before = (self.board.data_json, self.board.revision)
        for user in (self.editor, self.owner):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self._direct_write(user)
        self.assertEqual((self.board.data_json, self.board.revision), before)

    def test_direct_write_while_other_holds_turn_denied(self):
        self._acquire(self.owner)
        with self.assertRaises(AccessError):
            self._direct_write(self.editor)
        with self.assertRaises(AccessError):
            self.board.with_user(self.editor).with_context(
                whiteboard_expected_revision=self.board.revision,
            ).write({"thumbnail": False})

    def test_direct_write_with_expired_turn_denied(self):
        self._acquire(self.editor)
        self._expire_turn()
        with self.assertRaises(AccessError):
            self._direct_write(self.editor)

    def test_direct_write_with_turn_allowed(self):
        self._acquire(self.editor)
        before = self.board.revision
        self._direct_write(self.editor)
        self.assertEqual(self.board.revision, before + 1)
        self.assertEqual(json.loads(self.board.data_json), json.loads(self._other_payload()))

    def test_direct_write_with_turn_keeps_revision_check(self):
        self._acquire(self.editor)
        with self.assertRaises(ValidationError):
            self._direct_write(self.editor, revision=self.board.revision - 1)

    def test_owner_metadata_write_needs_no_turn(self):
        # Archiving is metadata. Renaming bumps the revision like a drawing
        # change, so it needs the turn (see test_share_direct_write).
        self._acquire(self.editor)
        self.board.with_user(self.owner).write({"active": False})
        self.assertFalse(self.board.active)

    def test_personal_board_direct_write_needs_no_turn(self):
        Board = self.Board(self.stranger)
        created = Board.create_board("Personal board")
        board = Board.browse(created["id"])
        board.with_context(
            whiteboard_expected_revision=board.revision,
        ).write({"data_json": self._other_payload()})
        self.assertEqual(json.loads(board.data_json), json.loads(self._other_payload()))

    def test_direct_write_without_access_hides_sharing(self):
        turn_message = "Take the edit turn"
        for user in (self.viewer, self.stranger):
            with self.subTest(user=user.login):
                with self.assertRaises(AccessError) as caught:
                    self._direct_write(user)
                self.assertNotIn(turn_message, str(caught.exception))

    def test_direct_write_with_turn_needs_revision(self):
        self._acquire(self.editor)
        with self.assertRaises(ValidationError):
            self.board.with_user(self.editor).write({"data_json": self._other_payload()})

    def test_sudo_write_needs_no_turn(self):
        self._acquire(self.editor)
        self.board.sudo().with_context(
            whiteboard_expected_revision=self.board.revision,
        ).write({"data_json": self._other_payload()})
        self.assertEqual(json.loads(self.board.data_json), json.loads(self._other_payload()))
