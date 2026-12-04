from odoo.tests.common import tagged
from odoo.tools.safe_eval import safe_eval

from .common import ShareCase

FORM_SPEC = {
    "name": {},
    "user_id": {"fields": {"display_name": {}}},
    "member_ids": {"fields": {"user_id": {"fields": {"display_name": {}}}, "role": {}}},
}


@tagged("post_install", "-at_install")
class TestShareUi(ShareCase):

    def setUp(self):
        super().setUp()
        self.add_member(self.editor, "editor")
        self.add_member(self.viewer, "viewer")

    def test_shared_with_me_action_domain(self):
        action = self.env.ref("odoo_whiteboard_share.action_whiteboard_shared_with_me")
        domain = safe_eval(action.domain, {"uid": self.editor.id})
        found = self.Board(self.editor).search(domain)
        self.assertEqual(found, self.board)
        self.assertFalse(self.Board(self.stranger).search(
            safe_eval(action.domain, {"uid": self.stranger.id})
        ))

    def test_current_shared_board_in_list(self):
        result = self.Board(self.editor).get_user_boards(0, 50, self.board.id)
        self.assertEqual(result["current_board"]["id"], self.board.id)
        self.assertNotIn(self.board.id, [b["id"] for b in result["boards"]])

    def test_current_board_of_stranger_not_listed(self):
        result = self.Board(self.stranger).get_user_boards(0, 50, self.board.id)
        self.assertFalse(result["current_board"])

    def test_form_view_loads_for_owner_and_member(self):
        for user in (self.owner, self.editor, self.viewer):
            with self.subTest(user=user.login):
                views = self.Board(user).get_views([(False, "form")])
                self.assertIn("form", views["views"])

    def test_member_can_open_form_record(self):
        for user in (self.editor, self.viewer):
            with self.subTest(user=user.login):
                data = self.board.with_user(user).web_read(FORM_SPEC)
                self.assertEqual(data[0]["name"], "Shared board")

    def test_owner_sees_all_members_in_form(self):
        data = self.board.with_user(self.owner).web_read(FORM_SPEC)
        self.assertEqual(len(data[0]["member_ids"]), 2)
