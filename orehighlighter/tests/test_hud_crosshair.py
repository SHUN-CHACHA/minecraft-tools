# -*- coding: utf-8 -*-
"""GUIアイコン編集で照準（crosshair, 15×15）を扱えること（v2.1.9〜）。
9×9 の体力などと同じキャンバスで、状態を選ぶと大きさが切り替わる。"""
import os
import shutil
import tempfile
import unittest

from PIL import Image
from PyQt6.QtCore import Qt

from helpers import make_window, silence_dialogs
import gui_icon_editor as G


def _select(gui, name):
    for i in range(gui.variant_list.count()):
        if gui.variant_list.item(i).data(Qt.ItemDataRole.UserRole) == name:
            gui.variant_list.setCurrentRow(i)
            return
    raise AssertionError(name)


class TestCrosshair(unittest.TestCase):
    def setUp(self):
        silence_dialogs()
        self.window = make_window()
        self.gui = self.window.gui_icon_tab
        self.tmp = tempfile.mkdtemp(prefix="ore_cross_")

    def tearDown(self):
        self.window.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_definition(self):
        self.assertIn("crosshair", G.ALL_VARIANTS)
        self.assertEqual(G.variant_size("crosshair"), 15)
        self.assertEqual(G.variant_size("full"), 9)
        self.assertEqual(G.variant_subdir("crosshair"), "")

    def test_canvas_size_follows_selected_variant(self):
        _select(self.gui, "crosshair")
        self.assertEqual(self.gui.canvas.size_px, 15)
        self.assertEqual(self.gui.canvas.to_image().size, (15, 15))
        self.assertFalse(self.gui.crosshair_note.isHidden())
        _select(self.gui, "full")
        self.assertEqual(self.gui.canvas.size_px, 9)
        self.assertTrue(self.gui.crosshair_note.isHidden())

    def test_canvas_keeps_about_the_same_screen_size(self):
        _select(self.gui, "full")
        w9 = self.gui.canvas.width()
        _select(self.gui, "crosshair")
        w15 = self.gui.canvas.width()
        self.assertLessEqual(abs(w15 - w9), 15)

    def test_draw_save_and_export(self):
        _select(self.gui, "crosshair")
        img = Image.new("RGBA", (15, 15), (0, 0, 0, 0))
        img.putpixel((7, 7), (255, 255, 255, 255))
        self.gui.canvas.load_image(img)
        self.gui._on_save_variant()
        self.assertEqual(self.gui.icons["crosshair"].size, (15, 15))
        assets = os.path.join(self.tmp, "assets", "minecraft")
        self.gui.export_all(assets)
        out = Image.open(os.path.join(assets, "textures", "gui", "sprites", "hud", "crosshair.png"))
        self.assertEqual(out.size, (15, 15))
        self.assertEqual(out.convert("RGBA").getpixel((7, 7)), (255, 255, 255, 255))

    def test_saved_crosshair_reopens_at_15(self):
        self.gui.icons["crosshair"] = Image.new("RGBA", (15, 15), (255, 255, 255, 255))
        _select(self.gui, "full")
        _select(self.gui, "crosshair")
        self.assertEqual(self.gui.canvas.to_image().getpixel((14, 14)), (255, 255, 255, 255))

    def test_9x9_source_is_not_pasted_into_crosshair(self):
        self.gui._duplicate_source = Image.new("RGBA", (9, 9), (255, 0, 0, 255))
        n = self.gui.paste_duplicate_to_many(["full", "crosshair"])
        self.assertEqual(n, 1)
        self.assertIn("full", self.gui.icons)
        self.assertNotIn("crosshair", self.gui.icons)
        self.assertIn("大きさが違う1件", self.gui.import_status_label.text())

    def test_single_paste_with_wrong_size_is_refused(self):
        self.gui._duplicate_source = Image.new("RGBA", (9, 9), (255, 0, 0, 255))
        _select(self.gui, "crosshair")
        self.gui._on_paste_current()
        self.assertTrue(self.gui.canvas.is_empty())

    def test_pack_with_crosshair_is_read(self):
        hud = os.path.join(self.tmp, "pack", "assets", "minecraft", "textures", "gui", "sprites", "hud")
        os.makedirs(hud)
        Image.new("RGBA", (15, 15), (255, 255, 255, 255)).save(os.path.join(hud, "crosshair.png"))
        self.assertEqual(os.path.normpath(self.gui._find_hud_dir(os.path.join(self.tmp, "pack"))), os.path.normpath(hud))
        self.assertIn("crosshair", self.gui._scan_pack_variant_images(hud))


if __name__ == "__main__":
    unittest.main()
