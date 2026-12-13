from odoo.tests.common import TransactionCase, tagged
from odoo.tools import file_open


@tagged("post_install", "-at_install")
class TestWhiteboardMenuIcon(TransactionCase):

    def test_root_menu_has_odoo20_icon(self):
        menu = self.env.ref("odoo_whiteboard.menu_whiteboard_root")
        self.assertEqual(menu.web_icon, "odoo_whiteboard,static/description/icon_odoo20.png")
        with file_open("odoo_whiteboard/static/description/icon_odoo20.png", "rb") as f:
            self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")
