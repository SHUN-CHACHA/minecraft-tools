# -*- coding: utf-8 -*-
"""文字の大きさ（標準・大きめ・特大）の切り替え（v2.1.15〜）。"""
import os
import unittest

from PyQt6.QtWidgets import QApplication, QLabel

from helpers import get_app, make_window, silence_dialogs
import main as M
import ui_scale


class TestFontScale(unittest.TestCase):
    def setUp(self):
        silence_dialogs()
        self.app = get_app()
        self._orig_font = self.app.font()
        self.w = make_window()

    def tearDown(self):
        # ほかのテストに影響しないよう、標準と元の文字に戻す
        self.w.set_font_choice("normal")
        self.app.setFont(self._orig_font)
        self.w.close()

    def _px(self, widget):
        import re
        m = re.search(r"font-size:\s*(\d+)px", widget.styleSheet())
        return int(m.group(1)) if m else None

    def test_buttons_switch_and_scale_stylesheets(self):
        label = self.w.mode_hint_label
        self.assertEqual(self._px(label), 13)
        self.w.font_buttons["xlarge"].click()
        self.assertTrue(self.w.font_buttons["xlarge"].isChecked())
        self.assertFalse(self.w.font_buttons["normal"].isChecked())
        self.assertEqual(self._px(label), round(13 * 1.3))
        self.assertAlmostEqual(self.app.font().pointSizeF(), ui_scale.BASE_POINT_SIZE * 1.3, places=1)
        self.w.set_font_choice("normal")
        self.assertEqual(self._px(label), 13, "いつも元の指定から計算する（大きくなり続けない）")

    def test_explicit_fonts_follow(self):
        cb = self.w.easy_page.ore_checks[0]
        self.assertEqual(cb.font().pixelSize(), 14)
        self.w.set_font_choice("large")
        self.assertEqual(cb.font().pixelSize(), round(14 * 1.15))
        self.w.set_font_choice("normal")
        self.assertEqual(cb.font().pixelSize(), 14)

    def test_stylesheets_set_later_are_scaled_too(self):
        """状態に応じて付け直す表示（くわしく設定の上の表示など）や、あとから作る部品にも効く。"""
        self.w.set_font_choice("xlarge")
        label = self.w.pack_state_label
        label.setStyleSheet("font-size: 13px; color: red;")
        self.assertEqual(self._px(label), round(13 * 1.3))
        new = QLabel("あとから作った")
        new.setStyleSheet("font-size: 10px;")
        new.ensurePolished()
        self.assertEqual(self._px(new), 13)

    def test_list_rows_fit_bigger_text(self):
        bt = self.w.block_tab
        from helpers import make_jar
        import tempfile
        tmp = tempfile.mkdtemp(prefix="ore_font_")
        jar = make_jar(tmp, block_names=("diamond_ore.png", "iron_ore.png", "stone.png"))
        bt.load_jar(jar)
        self.w.show()  # 見えている一覧で確かめる（実際の画面と同じ）
        QApplication.processEvents()
        if bt.browse_list.count() == 0:
            self.skipTest("一覧を作れなかった")
        row = next(i for i in range(bt.browse_list.count()) if bt.browse_list.itemWidget(bt.browse_list.item(i)))
        item = bt.browse_list.item(row)
        before = item.sizeHint().height()
        # 行の中の文字が大きくなったとき（画面のない試験環境では、一覧の中に文字の変更が届かないことが
        # あるので、ここでは一覧の文字を直接大きくする）、行の高さを付け直して下が欠けないようにする
        font = bt.browse_list.font()
        font.setPointSizeF(font.pointSizeF() * 2)
        bt.browse_list.setFont(font)
        ui_scale.refresh_list_rows(bt.browse_list)
        QApplication.processEvents()
        widget = bt.browse_list.itemWidget(item)
        self.assertGreater(item.sizeHint().height(), before, "文字を大きくしたら行も高くする（下が欠けないように）")
        self.assertGreaterEqual(item.sizeHint().height(), widget.sizeHint().height())

    def test_choice_is_remembered(self):
        self.w.set_font_choice("large")
        self.assertEqual(self.w._current_config()["font_scale"], "large")
        self.w._save_config_to_path(M.AUTO_CONFIG_PATH)
        w2 = M.OreHighlighterWindow()
        self.assertEqual(w2.font_choice, "large")
        self.assertTrue(w2.font_buttons["large"].isChecked())
        w2.close()


if __name__ == "__main__":
    unittest.main()
