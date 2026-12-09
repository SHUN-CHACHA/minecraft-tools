# -*- coding: utf-8 -*-
"""GUIアイコン編集で、体力・満腹度に加えて防具・酸素（v2.1.8〜）も扱えること。"""
import os
import shutil
import tempfile
import unittest

from PIL import Image
from PyQt6.QtCore import Qt

from helpers import make_window, silence_dialogs
import gui_icon_editor as G


def _red():
    return Image.new("RGBA", (9, 9), (255, 0, 0, 255))


class TestArmorAndAirVariants(unittest.TestCase):
    def setUp(self):
        silence_dialogs()
        self.window = make_window()
        self.gui = self.window.gui_icon_tab
        self.tmp = tempfile.mkdtemp(prefix="ore_hud_")

    def tearDown(self):
        self.window.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_groups_cover_all_and_have_unique_names(self):
        self.assertEqual(len(G.ALL_VARIANTS), len(set(G.ALL_VARIANTS)))
        for name in G.ARMOR_VARIANTS + G.AIR_VARIANTS:
            self.assertEqual(G.variant_subdir(name), "", "防具・酸素は hud 直下")
            self.assertIn(name, G.VARIANT_LABELS_JA)
        self.assertEqual(G.variant_subdir("full"), "heart")
        self.assertIsNone(G.variant_subdir("crosshair"))

    def test_list_shows_new_sections_and_count(self):
        texts = [self.gui.variant_list.item(i).text() for i in range(self.gui.variant_list.count())]
        self.assertIn("── 防具（armor） ──", texts)
        self.assertIn("── 酸素・水中の泡（air） ──", texts)
        self.assertIn(f"/{len(G.ALL_VARIANTS)}", self.gui.variant_progress_label.text())

    def test_export_writes_armor_and_air_to_hud_root(self):
        self.gui.icons["armor_full"] = _red()
        self.gui.icons["air"] = _red()
        self.gui.icons["full"] = _red()
        assets = os.path.join(self.tmp, "assets", "minecraft")
        self.assertEqual(self.gui.export_all(assets), 3)
        hud = os.path.join(assets, "textures", "gui", "sprites", "hud")
        self.assertTrue(os.path.isfile(os.path.join(hud, "armor_full.png")))
        self.assertTrue(os.path.isfile(os.path.join(hud, "air.png")))
        self.assertTrue(os.path.isfile(os.path.join(hud, "heart", "full.png")))

    def test_pack_with_only_armor_is_recognized_and_read(self):
        hud = os.path.join(self.tmp, "pack", "assets", "minecraft", "textures", "gui", "sprites", "hud")
        os.makedirs(hud)
        _red().save(os.path.join(hud, "armor_half.png"))
        _red().save(os.path.join(hud, "air_empty.png"))
        found_hud = self.gui._find_hud_dir(os.path.join(self.tmp, "pack"))
        self.assertEqual(os.path.normpath(found_hud), os.path.normpath(hud))
        found = self.gui._scan_pack_variant_images(hud)
        self.assertEqual(set(found), {"armor_half", "air_empty"})

    def test_original_reference_for_armor(self):
        hud = os.path.join(self.tmp, "ref")
        os.makedirs(hud)
        _red().save(os.path.join(hud, "armor_full.png"))
        self.gui.set_reference_dir(hud)
        self.assertIsNotNone(self.gui._get_original_reference_image("armor_full"))


if __name__ == "__main__":
    unittest.main()


class TestBulkPaste(unittest.TestCase):
    """複製元を、選んだ複数の状態にまとめて貼り付けて保存できる（v2.1.8〜）。"""

    def setUp(self):
        silence_dialogs()
        self.window = make_window()
        self.gui = self.window.gui_icon_tab
        self.gui._duplicate_source = _red()

    def tearDown(self):
        self.window.close()

    def test_paste_to_many_saves_all(self):
        blue = Image.new("RGBA", (9, 9), (0, 0, 255, 255))
        self.gui.icons["full_blinking"] = blue
        n = self.gui.paste_duplicate_to_many(["full", "full_blinking", "hardcore_full"])
        self.assertEqual(n, 3)
        for name in ("full", "full_blinking", "hardcore_full"):
            self.assertEqual(self.gui.icons[name].getpixel((0, 0)), (255, 0, 0, 255))
        self.assertIn("編集済み: 3/", self.gui.variant_progress_label.text())

    def test_undo_restores_previous_state(self):
        blue = Image.new("RGBA", (9, 9), (0, 0, 255, 255))
        self.gui.icons["full_blinking"] = blue
        self.gui.paste_duplicate_to_many(["full", "full_blinking"])
        self.gui.undo_bulk_paste()
        self.assertNotIn("full", self.gui.icons, "元々無かったものは消える")
        self.assertEqual(self.gui.icons["full_blinking"].getpixel((0, 0)), (0, 0, 255, 255))
        self.assertIsNone(self.gui._last_bulk_paste_snapshot)

    def test_selected_names_skip_section_headers(self):
        self.gui.variant_list.selectAll()
        names = self.gui._selected_variant_names()
        self.assertEqual(len(names), len(G.ALL_VARIANTS))

    def test_without_source_does_nothing(self):
        self.gui._duplicate_source = None
        self.assertEqual(self.gui.paste_duplicate_to_many(["full"]), 0)
        self.assertNotIn("full", self.gui.icons)
