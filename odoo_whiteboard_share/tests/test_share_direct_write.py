import json
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.service.model import call_kw
from odoo.tests.common import tagged

from .common import ShareCase


@tagged("post_install", "-at_install")
class TestShareDirectWrite(ShareCase):
    """Content writes that bypass the editor (ORM ``write`` and the RPC
    dispatcher ``call_kw``) follow the same edit-turn rule as editor saves."""

    def setUp(self):
        super().setUp()
        self.add_member(self.editor, "editor")
        self.add_member(self.viewer, "viewer")
        self.new_payload = json.dumps({
            "version": "5.3.0",
            "objects": [{"type": "circle", "left": 4, "top": 4, "radius": 2}],
        })

    # -- helpers -------------------------------------------------------------

    def _acquire(self, user):
        return self.Board(user).acquire_board_lock(self.board.id)

    def _orm_write(self, user, vals, revision=None):
        if revision is None:
            revision = self.board.revision
        return self.board.with_user(user).with_context(
            whiteboard_expected_revision=revision,
        ).write(vals)

    def _rpc_write(self, user, vals, context=None):
        """Same entry point as /web/dataset/call_kw and XML-RPC execute_kw."""
        if context is None:
            context = {"whiteboard_expected_revision": self.board.revision}
        return call_kw(
            self.env["whiteboard.board"].with_user(user),
            "write",
            [[self.board.id], vals],
            {"context": context},
        )

    def _writers(self):
        return (("orm", self._orm_write), ("rpc", self._rpc_write))

    def _snapshot(self):
        self.board.invalidate_recordset()
        return (self.board.data_json, self.board.name, self.board.revision)

    # -- turn ------------------------------------------------------------------

    def test_editor_without_turn_rejected(self):
        before = self._snapshot()
        for path, write in self._writers():
            with self.subTest(path=path), self.assertRaises(AccessError):
                write(self.editor, {"data_json": self.new_payload})
        self.assertEqual(self._snapshot(), before)

    def test_editor_with_turn_allowed(self):
        for path, write in self._writers():
            with self.subTest(path=path):
                self._acquire(self.editor)
                before = self.board.revision
                write(self.editor, {"data_json": self.new_payload})
                self.board.invalidate_recordset()
                self.assertEqual(self.board.revision, before + 1)
                self.assertEqual(
                    json.loads(self.board.data_json), json.loads(self.new_payload),
                )

    def test_viewer_rejected_without_turn_message(self):
        before = self._snapshot()
        for path, write in self._writers():
            with self.subTest(path=path):
                with self.assertRaises(AccessError) as caught:
                    write(self.viewer, {"data_json": self.new_payload})
                self.assertNotIn("edit turn", str(caught.exception))
        self.assertFalse(self._acquire(self.viewer)["ok"])
        self.assertEqual(self._snapshot(), before)

    def test_other_users_turn_rejected(self):
        self._acquire(self.owner)
        before = self._snapshot()
        for path, write in self._writers():
            for vals in ({"data_json": self.new_payload}, {"thumbnail": False}):
                with self.subTest(path=path, fields=tuple(vals)):
                    with self.assertRaises(AccessError):
                        write(self.editor, vals)
        self.assertEqual(self._snapshot(), before)
        self.assertEqual(self.board.lock_user_id, self.owner)

    def test_expired_turn_rejected(self):
        self._acquire(self.editor)
        self.board.sudo().with_context(whiteboard_lock_internal=True).write({
            "lock_expires_at": fields.Datetime.now() - timedelta(seconds=1),
        })
        for path, write in self._writers():
            with self.subTest(path=path), self.assertRaises(AccessError):
                write(self.editor, {"data_json": self.new_payload})

    def test_owner_needs_turn_on_shared_board(self):
        for path, write in self._writers():
            with self.subTest(path=path), self.assertRaises(AccessError):
                write(self.owner, {"data_json": self.new_payload})

    # -- revision (core check, kept on top of the turn) -------------------------

    def test_stale_revision_rejected_with_turn(self):
        self._acquire(self.editor)
        stale = self.board.revision - 1
        before = self._snapshot()
        with self.assertRaises(ValidationError):
            self._orm_write(self.editor, {"data_json": self.new_payload}, revision=stale)
        with self.assertRaises(ValidationError):
            self._rpc_write(
                self.editor, {"data_json": self.new_payload},
                context={"whiteboard_expected_revision": stale},
            )
        self.assertEqual(self._snapshot(), before)

    def test_missing_revision_rejected_with_turn(self):
        self._acquire(self.editor)
        before = self._snapshot()
        with self.assertRaises(ValidationError):
            self.board.with_user(self.editor).write({"data_json": self.new_payload})
        with self.assertRaises(ValidationError):
            self._rpc_write(self.editor, {"data_json": self.new_payload}, context={})
        self.assertEqual(self._snapshot(), before)

    # -- name is saved content too (it bumps the revision) -------------------

    def test_owner_rename_of_shared_board_needs_turn(self):
        self._acquire(self.editor)
        before = self._snapshot()
        for path, write in self._writers():
            with self.subTest(path=path), self.assertRaises(AccessError):
                write(self.owner, {"name": "Renamed while editor draws"})
        self.assertEqual(self._snapshot(), before)

    def test_owner_rename_with_turn_allowed(self):
        self._acquire(self.owner)
        self._rpc_write(self.owner, {"name": "Renamed with turn"})
        self.assertEqual(self.board.name, "Renamed with turn")

    def test_owner_archive_needs_no_turn(self):
        self._acquire(self.editor)
        self._rpc_write(self.owner, {"active": False})
        self.assertFalse(self.board.active)

    # -- the turn cannot be forged -------------------------------------------

    def test_lock_fields_cannot_be_forged_with_internal_context(self):
        forged = {
            "lock_user_id": self.editor.id,
            "lock_expires_at": fields.Datetime.to_string(
                fields.Datetime.now() + timedelta(hours=1)
            ),
        }
        self._acquire(self.owner)
        self._rpc_write(
            self.editor, forged, context={"whiteboard_lock_internal": True},
        )
        self.board.with_user(self.editor).with_context(
            whiteboard_lock_internal=True,
        ).write(forged)
        self.assertEqual(self.board.lock_user_id, self.owner)
        with self.assertRaises(AccessError):
            self._rpc_write(self.editor, {"data_json": self.new_payload})

        # Nor can the owner keep the turn past its expiry, or steal it.
        self.board.sudo().with_context(whiteboard_lock_internal=True).write({
            "lock_user_id": self.editor.id,
        })
        self._rpc_write(
            self.owner, dict(forged, lock_user_id=self.owner.id),
            context={"whiteboard_lock_internal": True},
        )
        self.assertEqual(self.board.lock_user_id, self.editor)

    def test_lock_fields_cannot_be_set_on_create(self):
        created = call_kw(
            self.env["whiteboard.board"].with_user(self.editor),
            "create",
            [{
                "name": "Forged lock board",
                "lock_user_id": self.editor.id,
                "lock_expires_at": fields.Datetime.to_string(
                    fields.Datetime.now() + timedelta(hours=1)
                ),
            }],
            {"context": {"whiteboard_lock_internal": True}},
        )
        board = self.env["whiteboard.board"].browse(created)
        self.assertFalse(board.lock_user_id)
        self.assertFalse(board.lock_expires_at)

    # -- exemptions ---------------------------------------------------------

    def test_superuser_write_needs_no_turn(self):
        self._acquire(self.editor)
        self.board.sudo().with_context(
            whiteboard_expected_revision=self.board.revision,
        ).write({"data_json": self.new_payload})
        self.assertEqual(json.loads(self.board.data_json), json.loads(self.new_payload))

    def test_owner_of_board_without_members_unaffected(self):
        Board = self.Board(self.owner)
        created = Board.create_board("Owner personal board")
        board = Board.browse(created["id"])
        call_kw(
            self.env["whiteboard.board"].with_user(self.owner),
            "write",
            [[board.id], {"data_json": self.new_payload, "name": "Still personal"}],
            {"context": {"whiteboard_expected_revision": board.revision}},
        )
        self.assertEqual(board.name, "Still personal")
        self.assertEqual(json.loads(board.data_json), json.loads(self.new_payload))
        board.with_user(self.owner).write({"name": "Renamed without revision"})
        self.assertEqual(board.name, "Renamed without revision")

    def test_board_becomes_turn_free_when_last_member_leaves(self):
        self.board.sudo().member_ids.unlink()
        self._rpc_write(self.owner, {"data_json": self.new_payload})
        self.assertEqual(json.loads(self.board.data_json), json.loads(self.new_payload))
