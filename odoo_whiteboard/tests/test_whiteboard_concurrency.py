import psycopg2

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase
from odoo.tools import mute_logger


class TestWhiteboardOptimisticConcurrency(
        TransactionCase,
):

    def setUp(self):
        super().setUp()

        self.Board = self.env["whiteboard.board"]

    def test_create_ignores_client_revision(self):
        board = self.Board.create({
            "name": "Revision test",
            "revision": 999,
        })

        self.assertEqual(
            board.revision,
            0,
        )

        payload = self.Board.get_board_data(
            board.id
        )

        self.assertEqual(
            payload["revision"],
            0,
        )

    def test_successful_save_increments_revision(self):
        board = self.Board.create({
            "name": "Revision save",
        })

        result = self.Board.save_my_board(
            board.id,
            '{"objects":[]}',
            None,
            "Revision save updated",
            0,
        )

        self.assertTrue(result["ok"])
        self.assertEqual(
            result["board"]["revision"],
            1,
        )

        board.invalidate_recordset([
            "revision",
            "name",
            "data_json",
        ])

        self.assertEqual(
            board.revision,
            1,
        )
        self.assertEqual(
            board.name,
            "Revision save updated",
        )

    def test_stale_save_is_rejected_without_overwrite(
            self,
    ):
        board = self.Board.create({
            "name": "Original board",
            "data_json": '{"objects":[]}',
        })

        first_payload = (
            '{"objects":['
            '{"type":"rect","fill":"white"}'
            ']}'
        )

        first_save = self.Board.save_my_board(
            board.id,
            first_payload,
            None,
            "First tab",
            0,
        )

        self.assertTrue(first_save["ok"])
        self.assertEqual(
            first_save["board"]["revision"],
            1,
        )

        stale_payload = (
            '{"objects":['
            '{"type":"circle","fill":"white"}'
            ']}'
        )

        stale_save = self.Board.save_my_board(
            board.id,
            stale_payload,
            None,
            "Stale second tab",
            0,
        )

        self.assertIn("error", stale_save)
        self.assertTrue(
            stale_save["conflict"]
        )
        self.assertEqual(
            stale_save["current_revision"],
            1,
        )

        board.invalidate_recordset([
            "revision",
            "name",
            "data_json",
        ])

        self.assertEqual(
            board.revision,
            1,
        )
        self.assertEqual(
            board.name,
            "First tab",
        )
        self.assertEqual(
            board.data_json,
            first_payload,
        )

    def test_invalid_expected_revision_is_rejected(
            self,
    ):
        board = self.Board.create({
            "name": "Invalid revision",
        })

        invalid_revisions = (
            None,
            False,
            -1,
            "0",
            0.0,
        )

        for invalid_revision in invalid_revisions:
            with self.subTest(
                    revision=invalid_revision,
            ):
                result = self.Board.save_my_board(
                    board.id,
                    '{"objects":[]}',
                    None,
                    None,
                    invalid_revision,
                )

                self.assertIn(
                    "error",
                    result,
                )
                self.assertNotIn(
                    "ok",
                    result,
                )

        board.invalidate_recordset([
            "revision",
            "name",
            "data_json",
        ])

        self.assertEqual(
            board.revision,
            0,
        )

    def test_direct_content_write_increments_revision(
            self,
    ):
        board = self.Board.create({
            "name": "Direct write",
        })

        self.assertEqual(
            board.revision,
            0,
        )

        board.write({
            "name": "Direct write updated",
        })

        self.assertEqual(
            board.revision,
            1,
        )

        board.with_context(
            whiteboard_expected_revision=1,
        ).write({
            "data_json": '{"objects":[]}',
        })

        self.assertEqual(
            board.revision,
            2,
        )

    def test_direct_write_cannot_force_revision(
            self,
    ):
        board = self.Board.create({
            "name": "Protected revision",
        })

        board.write({
            "name": "Protected revision updated",
            "revision": 999,
        })

        self.assertEqual(
            board.revision,
            1,
        )
    def test_direct_content_write_requires_expected_revision(
            self,
    ):
        board = self.Board.create({
            "name": "Revision required",
        })

        with self.assertRaises(ValidationError):
            board.write({
                "data_json": '{"objects":[]}',
            })

        with self.assertRaises(ValidationError):
            board.write({
                "thumbnail": False,
            })

        board.invalidate_recordset(["revision", "data_json"])
        self.assertEqual(board.revision, 0)
        self.assertFalse(board.data_json)

    def test_direct_content_write_with_stale_revision_is_rejected(
            self,
    ):
        board = self.Board.create({
            "name": "Stale direct write",
        })
        board.with_context(
            whiteboard_expected_revision=0,
        ).write({
            "data_json": '{"objects":[{"type":"rect","fill":"red"}]}',
        })

        with self.assertRaises(ValidationError):
            board.with_context(
                whiteboard_expected_revision=0,
            ).write({
                "data_json": '{"objects":[]}',
            })

        board.invalidate_recordset(["revision", "data_json"])
        self.assertEqual(board.revision, 1)
        self.assertIn("red", board.data_json)

    def test_direct_content_write_with_current_revision_succeeds(
            self,
    ):
        board = self.Board.create({
            "name": "Current direct write",
        })

        board.with_context(
            whiteboard_expected_revision=0,
        ).write({
            "data_json": '{"objects":[]}',
        })

        self.assertEqual(board.revision, 1)

    def test_direct_content_write_on_several_boards_is_rejected(
            self,
    ):
        boards = self.Board.create([
            {"name": "Multi write A"},
            {"name": "Multi write B"},
        ])

        with self.assertRaises(ValidationError):
            boards.with_context(
                whiteboard_expected_revision=0,
            ).write({
                "data_json": '{"objects":[]}',
            })

    def test_database_rejects_duplicate_active_names(self):
        """The name check also holds for concurrent transactions.

        The Python constraint only sees each transaction's snapshot, so the
        database must enforce uniqueness. Bypass the ORM to prove it does.
        """
        board_a = self.Board.create({"name": "Unique in database"})
        board_b = self.Board.create({"name": "Another name"})
        self.env.flush_all()

        with self.assertRaises(psycopg2.IntegrityError):
            with self.env.cr.savepoint(), mute_logger("odoo.sql_db"):
                self.env.cr.execute(
                    "UPDATE whiteboard_board SET name = %s, name_key = %s WHERE id = %s",
                    [" UNIQUE in database ", "unique in database", board_b.id],
                )

        board_a.active = False
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE whiteboard_board SET name = %s, name_key = %s WHERE id = %s",
            ["Unique in database", "unique in database", board_b.id],
        )

    def test_content_write_on_empty_recordset_is_a_noop(self):
        self.assertTrue(
            self.Board.browse().write({"data_json": '{"objects":[]}'})
        )
