import psycopg2

from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command
from odoo.tests.common import tagged
from odoo.tools import mute_logger

from .common import ShareCase


@tagged("post_install", "-at_install")
class TestShareMembers(ShareCase):

    def test_owner_adds_editor_and_viewer(self):
        self.add_member(self.editor, "editor")
        self.add_member(self.viewer, "viewer")
        roles = {m.user_id: m.role for m in self.board.member_ids}
        self.assertEqual(roles, {self.editor: "editor", self.viewer: "viewer"})

    def test_duplicate_member_rejected(self):
        self.add_member(self.editor, "editor")
        with mute_logger("odoo.sql_db"), self.assertRaises(
            (ValidationError, psycopg2.IntegrityError)
        ), self.env.cr.savepoint():
            self.add_member(self.editor, "viewer")
            self.env.flush_all()

    def test_owner_cannot_be_member(self):
        with self.assertRaises(ValidationError):
            self.add_member(self.owner, "editor")

    def test_portal_user_rejected(self):
        with self.assertRaises(ValidationError):
            self.add_member(self.portal_user, "viewer")

    def test_member_must_belong_to_board_company(self):
        with self.assertRaises(ValidationError):
            self.add_member(self.other_company_user, "viewer")

    def test_owner_unlink_cascades_members(self):
        member = self.add_member(self.editor, "editor")
        self.Board(self.owner).browse(self.board.id).unlink()
        self.assertFalse(member.exists())

    def test_non_owner_cannot_create_member(self):
        self.add_member(self.editor, "editor")
        with self.assertRaises(AccessError):
            self.add_member(self.viewer, "viewer", as_user=self.editor)

    def test_editor_cannot_change_roles(self):
        member = self.add_member(self.editor, "viewer")
        with self.assertRaises(AccessError):
            member.with_user(self.editor).write({"role": "editor"})

    def test_member_reads_own_membership(self):
        member = self.add_member(self.viewer, "viewer")
        self.assertEqual(member.with_user(self.viewer).read(["role"])[0]["role"], "viewer")

    def _victim_board(self):
        created = self.Board(self.stranger).create_board("Stranger private board")
        return self.env["whiteboard.board"].browse(created["id"])

    def test_owner_cannot_move_membership_to_another_board(self):
        victim = self._victim_board()
        member = self.add_member(self.viewer, "viewer")
        with self.assertRaises(AccessError):
            member.with_user(self.owner).write({
                "board_id": victim.id,
                "user_id": self.owner.id,
                "role": "editor",
            })
        self.assertFalse(victim.sudo().member_ids)
        self.assertIn("error", self.Board(self.owner).get_board_data(victim.id))

    def test_owner_cannot_move_membership_through_board_write(self):
        victim = self._victim_board()
        member = self.add_member(self.viewer, "viewer")
        with self.assertRaises(AccessError):
            self.board.with_user(self.owner).write({
                "member_ids": [Command.update(member.id, {
                    "board_id": victim.id,
                    "user_id": self.owner.id,
                })],
            })
        self.assertFalse(victim.sudo().member_ids)
