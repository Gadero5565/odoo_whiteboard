import json

from odoo.fields import Command
from odoo.tests.common import TransactionCase


class ShareCase(TransactionCase):
    """Owner A, editor E and viewer V in company 1; non-member N in
    company 1; X only in company 2; P is a portal user."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_1 = cls.env.company
        cls.company_2 = cls.env["res.company"].create({"name": "Share Company 2"})
        group_user = cls.env.ref("base.group_user")
        group_portal = cls.env.ref("base.group_portal")
        Users = cls.env["res.users"].with_context(no_reset_password=True)

        def user(login, companies, group=group_user):
            return Users.create({
                "name": login.replace("_", " ").title(),
                "login": login,
                "email": f"{login}@example.invalid",
                "company_id": companies[0].id,
                "company_ids": [Command.set([c.id for c in companies])],
                "group_ids": [Command.set([group.id])],
            })

        cls.owner = user("share_owner", [cls.company_1])
        cls.editor = user("share_editor", [cls.company_1])
        cls.viewer = user("share_viewer", [cls.company_1])
        cls.stranger = user("share_stranger", [cls.company_1])
        cls.other_company_user = user("share_other_company", [cls.company_2])
        cls.portal_user = user("share_portal", [cls.company_1], group_portal)

        cls.payload = json.dumps({
            "version": "5.3.0",
            "objects": [{"type": "rect", "left": 1, "top": 1, "width": 5, "height": 5}],
        })
        Board = cls.env["whiteboard.board"].with_user(cls.owner)
        created = Board.create_board("Shared board")
        saved = Board.save_my_board(
            created["id"], cls.payload, None, "Shared board", created["revision"],
        )
        assert saved.get("ok"), saved
        cls.board = cls.env["whiteboard.board"].browse(created["id"])

    def add_member(self, user, role, as_user=None):
        Member = self.env["whiteboard.board.member"].with_user(as_user or self.owner)
        return Member.create({
            "board_id": self.board.id,
            "user_id": user.id,
            "role": role,
        })

    def Board(self, user):
        return self.env["whiteboard.board"].with_user(user)
