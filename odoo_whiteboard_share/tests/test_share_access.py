import json
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tests.common import tagged

from .common import ShareCase

# On a shared board every role takes turns (uses_lock); a personal board does not.
OWNER = {"is_owner": True, "can_write": True, "can_rename": True,
         "can_manage": True, "uses_lock": True}
EDITOR = {"is_owner": False, "can_write": True, "can_rename": False,
          "can_manage": False, "uses_lock": True}
VIEWER = {"is_owner": False, "can_write": False, "can_rename": False,
          "can_manage": False, "uses_lock": True}
OWNER_PERSONAL = dict(OWNER, uses_lock=False)


@tagged("post_install", "-at_install")
class TestShareAccess(ShareCase):

    def setUp(self):
        super().setUp()
        self.editor_member = self.add_member(self.editor, "editor")
        self.viewer_member = self.add_member(self.viewer, "viewer")

    def _save(self, user, name="Shared board", revision=None, payload=None):
        """Save as ``user`` after taking the edit turn (released first)."""
        Board = self.Board(user)
        self.board.sudo().with_context(whiteboard_lock_internal=True).write({
            "lock_expires_at": fields.Datetime.now() - timedelta(seconds=1),
        })
        Board.acquire_board_lock(self.board.id)
        if revision is None:
            revision = self.board.revision
        return Board.save_my_board(
            self.board.id, payload or self.payload, None, name, revision,
        )

    def _other_payload(self):
        return json.dumps({
            "version": "5.3.0",
            "objects": [{"type": "circle", "left": 2, "top": 2, "radius": 4}],
        })

    # -- reading ----------------------------------------------------------

    def test_viewer_reads_board(self):
        data = self.Board(self.viewer).get_board_data(self.board.id)
        self.assertNotIn("error", data)
        self.assertEqual(data["id"], self.board.id)
        self.assertEqual(
            self.board.with_user(self.viewer).read(["name"])[0]["name"],
            "Shared board",
        )

    def test_permissions_payload_per_role(self):
        for user, expected in ((self.owner, OWNER), (self.editor, EDITOR),
                               (self.viewer, VIEWER)):
            with self.subTest(user=user.login):
                data = self.Board(user).get_board_data(self.board.id)
                self.assertEqual(data["permissions"], expected)

    def test_non_member_denied(self):
        Board = self.Board(self.stranger)
        self.assertIn("error", Board.get_board_data(self.board.id))
        with self.assertRaises(AccessError):
            self.board.with_user(self.stranger).read(["name"])
        self.assertNotIn(
            self.board.id,
            [r["id"] for r in Board.search_read([], ["id"])],
        )
        self.assertIn("error", self._save(self.stranger))
        self.assertIn("error", Board.duplicate_board(self.board.id))

    def test_member_without_company_access_denied(self):
        self.editor.write({
            "company_ids": [Command.set([self.company_1.id, self.company_2.id])],
        })
        self.editor.write({
            "company_id": self.company_2.id,
            "company_ids": [Command.set([self.company_2.id])],
        })
        Board = self.env["whiteboard.board"].with_user(self.editor).with_company(
            self.company_2,
        )
        self.assertIn("error", Board.get_board_data(self.board.id))

    def test_personal_list_unchanged(self):
        own = self.Board(self.editor).create_board("Editor own board")
        listed = self.Board(self.editor).get_user_boards(0, 50, None)
        self.assertEqual([b["id"] for b in listed["boards"]], [own["id"]])

    # -- writing ----------------------------------------------------------

    def test_viewer_cannot_save(self):
        self.assertIn("error", self._save(self.viewer))
        with self.assertRaises(AccessError):
            self.board.with_user(self.viewer).with_context(
                whiteboard_expected_revision=self.board.revision,
            ).write({"data_json": self._other_payload()})

    def test_editor_saves_content(self):
        before = self.board.revision
        result = self._save(self.editor, payload=self._other_payload())
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(self.board.revision, before + 1)

    def test_editor_save_with_same_name_succeeds(self):
        result = self._save(self.editor, name="Shared board")
        self.assertTrue(result.get("ok"), result)

    def test_editor_cannot_rename(self):
        result = self._save(self.editor, name="Renamed by editor")
        self.assertIn("error", result)
        self.assertEqual(self.board.name, "Shared board")
        with self.assertRaises(AccessError):
            self.board.with_user(self.editor).write({"name": "Renamed directly"})

    def test_editor_cannot_archive_or_unlink(self):
        with self.assertRaises(AccessError):
            self.board.with_user(self.editor).write({"active": False})
        with self.assertRaises(AccessError):
            self.board.with_user(self.editor).unlink()
        self.assertTrue(self.board.active)

    def test_editor_cannot_change_members_via_board_write(self):
        with self.assertRaises(AccessError):
            self.board.with_user(self.editor).write({
                "member_ids": [Command.create({
                    "user_id": self.stranger.id,
                    "role": "editor",
                })],
            })

    def test_revoked_editor_save_denied(self):
        self.editor_member.with_user(self.owner).unlink()
        self.assertIn("error", self._save(self.editor))
        self.assertIn("error", self.Board(self.editor).get_board_data(self.board.id))

    def test_conflict_between_editors(self):
        stale_revision = self.board.revision
        first = self._save(self.owner, payload=self._other_payload(),
                           revision=stale_revision)
        self.assertTrue(first.get("ok"), first)
        second = self._save(self.editor, revision=stale_revision)
        self.assertTrue(second.get("conflict"), second)

    # -- duplicating ------------------------------------------------------

    def test_viewer_and_editor_can_duplicate(self):
        for user in (self.viewer, self.editor):
            with self.subTest(user=user.login):
                result = self.Board(user).duplicate_board(self.board.id)
                self.assertNotIn("error", result)
                copy = self.env["whiteboard.board"].browse(result["id"])
                self.assertEqual(copy.user_id, user)
                self.assertFalse(copy.member_ids)
                self.assertEqual(result["permissions"], OWNER_PERSONAL)

    # -- archiving --------------------------------------------------------

    def test_archived_shared_board_hidden_from_members(self):
        self.board.with_user(self.owner).write({"active": False})
        for user in (self.editor, self.viewer):
            with self.subTest(user=user.login):
                Board = self.Board(user)
                self.assertIs(Board.get_board_data(self.board.id).get("access_denied"), True)
                self.assertIs(Board.get_board_status(self.board.id).get("access_denied"), True)
                self.assertNotIn(
                    self.board.id,
                    [r["id"] for r in Board.with_context(active_test=False).search_read([], ["id"])],
                )
        saved = self.Board(self.editor).save_my_board(
            self.board.id, self.payload, None, "Shared board", self.board.revision,
        )
        self.assertIs(saved.get("access_denied"), True)
