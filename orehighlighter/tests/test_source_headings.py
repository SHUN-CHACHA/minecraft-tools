# -*- coding: utf-8 -*-
"""読み込みタブの ①〜④ の見出しが大きな太字で、① がおすすめとして目立つこと。"""
import unittest

from PyQt6.QtWidgets import QGroupBox

from helpers import make_window, silence_dialogs


class TestSourceHeadings(unittest.TestCase):
    def setUp(self):
        silence_dialogs()
        self.window = make_window()
        self.groups = [g for g in self.window.source_tab.findChildren(QGroupBox) if g.property("heading")]

    def tearDown(self):
        self.window.close()

    def test_four_headings_in_order(self):
        heads = [g.property("heading")[0] for g in self.groups]
        self.assertEqual(heads, ["①", "②", "③", "④"])

    def test_headings_are_big_and_bold(self):
        for g in self.groups:
            css = g.heading_label.styleSheet()
            self.assertIn("font-weight: bold", css)
            self.assertRegex(css, r"font-size: 1[5-9]px")

    def test_only_first_group_is_highlighted(self):
        self.assertEqual(self.groups[0].objectName(), "recommendedGroup")
        self.assertIn("#fff1dc", self.groups[0].styleSheet())
        for g in self.groups[1:]:
            self.assertNotEqual(g.objectName(), "recommendedGroup")


if __name__ == "__main__":
    unittest.main()


class TestAllTabHeadings(unittest.TestCase):
    """すべてのタブの枠の見出しが、大きな太字のラベルになっていること（v2.1.10〜）。"""

    def test_every_group_in_every_tab_has_a_big_heading(self):
        from ui_utils import group_heading
        silence_dialogs()
        w = make_window()
        try:
            groups = w.tabs.findChildren(QGroupBox)
            self.assertGreaterEqual(len(groups), 10)
            for g in groups:
                self.assertEqual(g.title(), "", f"「{group_heading(g)}」の見出しが枠の線の上に残っている")
                self.assertTrue(group_heading(g), "見出しの無い枠がある")
                css = g.heading_label.styleSheet()
                self.assertIn("font-weight: bold", css)
                self.assertRegex(css, r"font-size: 1[5-9]px")
            names = {group_heading(g) for g in groups}
            for expected in ("プレビュー", "出力設定", "色", "1ドット移動", "アニメーションプレビュー"):
                self.assertIn(expected, names)
        finally:
            w.close()

    def test_grid_group_keeps_its_buttons_below_the_heading(self):
        silence_dialogs()
        w = make_window()
        try:
            g = w.gui_icon_tab
            dpad = g.move_up_btn.parentWidget()
            grid = dpad.layout()
            row_of = lambda wd: grid.getItemPosition(grid.indexOf(wd))[0]
            self.assertEqual(row_of(dpad.heading_label), 0)
            self.assertGreater(row_of(g.move_up_btn), 0)
            self.assertLess(row_of(g.move_up_btn), row_of(g.move_down_btn))
        finally:
            w.close()
