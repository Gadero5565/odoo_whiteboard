import json

from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWhiteboardMultiCompany(TransactionCase):
    """Boards follow the standard Odoo multi-company rule.

    A board belongs to the company that was current when it was created and
    is only reachable while that company is among the user's active
    (``allowed_company_ids``) companies, through every ORM/RPC entry point.
    """

    def setUp(self):
        super().setUp()
        self.company_1 = self.env["res.company"].create({"name": "WB Company 1"})
        self.company_2 = self.env["res.company"].create({"name": "WB Company 2"})
        group_user = self.env.ref("base.group_user")

        def make_user(login, companies):
            return self.env["res.users"].with_context(
                no_reset_password=True,
            ).create({
                "name": login,
                "login": login,
                "company_id": companies[0].id,
                "company_ids": [Command.set(companies.ids)],
                "group_ids": [Command.set([group_user.id])],
            })

        both = self.company_1 | self.company_2
        self.user_multi = make_user("wb_mc_multi", both)
        self.user_other = make_user("wb_mc_other", both)

        self.board_c1 = self._board_env(self.user_multi, self.company_1).create(
            {"name": "Board in company 1"}
        )
        self.board_c2 = self._board_env(self.user_multi, self.company_2).create(
            {"name": "Board in company 2"}
        )

    def _board_env(self, user, *companies):
        return self.env["whiteboard.board"].with_user(user).with_context(
            allowed_company_ids=[company.id for company in companies],
        )

    def test_board_takes_the_current_company(self):
        self.assertEqual(self.board_c1.company_id, self.company_1)
        self.assertEqual(self.board_c2.company_id, self.company_2)

    def test_search_only_returns_boards_of_active_companies(self):
        only_c2 = self._board_env(self.user_multi, self.company_2)
        both = self._board_env(self.user_multi, self.company_1, self.company_2)

        self.assertEqual(only_c2.search([]), self.board_c2)
        self.assertEqual(both.search([]), self.board_c1 | self.board_c2)

    def test_inactive_company_board_cannot_be_read_or_written(self):
        only_c2 = self._board_env(self.user_multi, self.company_2)
        board = only_c2.browse(self.board_c1.id)

        with self.assertRaises(AccessError):
            board.read(["name"])
        with self.assertRaises(AccessError):
            board.write({"name": "Renamed across companies"})
        with self.assertRaises(AccessError):
            board.unlink()

    def test_rpc_methods_respect_active_companies(self):
        only_c2 = self._board_env(self.user_multi, self.company_2)

        self.assertIn("error", only_c2.get_board_data(self.board_c1.id))

        saved = only_c2.save_my_board(
            self.board_c1.id,
            json.dumps({"objects": []}),
            None,
            "Board in company 1",
            self.board_c1.revision,
        )
        self.assertIn("error", saved)
        self.assertFalse(saved.get("ok"))

        listed = only_c2.get_user_boards()
        listed_ids = {item["id"] for item in listed["boards"]}
        self.assertNotIn(self.board_c1.id, listed_ids)
        self.assertIn(self.board_c2.id, listed_ids)

        with self.assertRaises(AccessError):
            only_c2.browse(self.board_c1.id).action_open_whiteboard()

    def test_user_removed_from_company_loses_access_to_its_boards(self):
        self.user_multi.write({
            "company_id": self.company_2.id,
            "company_ids": [Command.set([self.company_2.id])],
        })

        boards = self.env["whiteboard.board"].with_user(self.user_multi)

        self.assertEqual(boards.search([]), self.board_c2)
        with self.assertRaises(AccessError):
            boards.browse(self.board_c1.id).read(["name"])

    def test_other_user_with_same_companies_sees_nothing(self):
        other = self._board_env(
            self.user_other, self.company_1, self.company_2,
        )

        self.assertFalse(other.search([]))
        with self.assertRaises(AccessError):
            other.browse(self.board_c1.id).read(["name"])

    def test_owner_keeps_access_to_board_without_company(self):
        """A board whose company was removed stays reachable by its owner only."""
        # write() never changes company_id; simulate a deleted company
        # (ondelete="set null") at the database level.
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE whiteboard_board SET company_id = NULL WHERE id = %s",
            [self.board_c1.id],
        )
        self.env.invalidate_all()
        only_c2 = self._board_env(self.user_multi, self.company_2)
        other = self._board_env(self.user_other, self.company_1, self.company_2)

        self.assertIn(self.board_c1, only_c2.search([]))
        self.assertEqual(only_c2.browse(self.board_c1.id).name, "Board in company 1")
        self.assertNotIn(self.board_c1, other.search([]))
