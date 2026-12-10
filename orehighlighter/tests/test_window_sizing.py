"""
ウィンドウ・各タブの最小サイズに関するテスト。

背景:
  ブロックエフェクトタブは3分割（テクスチャ一覧・対象ブロック・編集エリア）の
  スプリッタで、左右パネルの中身（ボタン・フォームラベル等）が要求する幅が
  大きく、手動でスプリッタを縮めてもそこで頭打ちになっていた。
  さらに、GUIアイコン編集タブ（QColorDialogを丸ごと埋め込んでいる）と
  アイテムテクスチャ編集タブは、それぞれの中身がQScrollAreaに収まっておらず、
  その大きな最小サイズが（QTabWidgetの仕様上）タブの切り替えに関わらず
  ウィンドウ全体の最小サイズに伝播してしまい、1920×1080の画面でも
  余裕なく表示される・それ以上縮められない、という問題があった。

  対策として、ブロックエフェクトタブの3パネルと、GUIアイコン編集・
  アイテムテクスチャ編集タブの中身をそれぞれQScrollAreaに収め、
  タブ自身の最小サイズをコンテンツの量から切り離した。
"""

import unittest

from helpers import make_window
from PyQt6.QtWidgets import QScrollArea


class TestWindowMinimumSize(unittest.TestCase):
    def setUp(self):
        self.window = make_window()
        self.window.show()

    def test_window_minimum_size_fits_comfortably_in_1920x1080(self):
        """
        1920×1080の画面でも周囲に余裕を持って表示できるよう、
        ウィンドウの最小サイズは十分小さいこと（タブ切り替えに関わらず）。
        """
        for i in range(self.window.tabs.count()):
            self.window.tabs.setCurrentIndex(i)
            size = self.window.minimumSizeHint()
            self.assertLess(
                size.width(), 1920 - 300,
                f"タブ{i}（{self.window.tabs.tabText(i)}）表示中、ウィンドウの最小幅が大きすぎる: {size}",
            )
            self.assertLess(
                size.height(), 1080 - 200,
                f"タブ{i}（{self.window.tabs.tabText(i)}）表示中、ウィンドウの最小高さが大きすぎる: {size}",
            )

    def test_default_window_size_is_smaller_than_1920x1080(self):
        """main.py起動直後の既定サイズ自体も、1920×1080に余裕を持って収まること。"""
        self.assertLess(self.window.width(), 1920 - 200)
        self.assertLess(self.window.height(), 1080 - 150)


class TestBlockTabPanelsCanShrink(unittest.TestCase):
    def setUp(self):
        self.window = make_window()

    def test_three_panels_are_wrapped_in_scroll_areas(self):
        scroll_areas = self.window.block_tab.findChildren(QScrollArea)
        self.assertEqual(len(scroll_areas), 3, "ブロックエフェクトタブの3パネルがQScrollAreaに収まっていない")

    def test_side_panels_minimum_width_is_small(self):
        scroll_areas = self.window.block_tab.findChildren(QScrollArea)
        widths = sorted(sa.minimumWidth() for sa in scroll_areas)
        # 以前は（内容量依存で）600px近くまで縮められなかった箇所がある想定。
        # 明示的に設定した180/160/220のいずれよりも小さいはずが無いが、大きすぎもしないこと。
        for w in widths:
            self.assertLessEqual(w, 250, f"パネルの最小幅がまだ大きい: {w}")


class TestGuiIconAndItemTabsWrappedInScrollArea(unittest.TestCase):
    def setUp(self):
        self.window = make_window()

    def test_gui_icon_tab_wrapped_in_scroll_area(self):
        scroll_areas = self.window.gui_icon_tab.findChildren(QScrollArea)
        self.assertGreaterEqual(len(scroll_areas), 1)

    def test_item_tab_wrapped_in_scroll_area(self):
        scroll_areas = self.window.item_tab.findChildren(QScrollArea)
        self.assertGreaterEqual(len(scroll_areas), 1)

    def test_gui_icon_tab_minimum_size_is_small(self):
        """QScrollAreaに収めたタブ自体の最小サイズは小さいこと。"""
        size = self.window.gui_icon_tab.minimumSizeHint()
        self.assertLess(size.width(), 300)
        self.assertLess(size.height(), 300)

    def test_gui_icon_tab_content_itself_is_compact(self):
        """
        QScrollAreaでウィンドウから切り離しただけでは、中身自体が大きいままだと
        実際にウィンドウを縮めたときに横スクロールが必要になってしまう。
        色パネルを軽量なCompactColorPickerに置き換えたことで、
        QScrollAreaの中身（content）自体の横幅も十分小さいこと。
        """
        scroll = self.window.gui_icon_tab.findChild(QScrollArea)
        content = scroll.widget()
        self.assertLess(
            content.sizeHint().width(), 1300,
            f"GUIアイコン編集タブの中身自体がまだ大きい: {content.sizeHint()}",
        )


if __name__ == "__main__":
    unittest.main()


class TestFitWindowToContents(unittest.TestCase):
    """起動直後に、どの画面もスクロールせずに見える大きさにすること（v2.1.10〜）。"""

    def setUp(self):
        import main as M
        self.M = M
        self.window = make_window()
        self.window.set_ui_mode(M.UI_MODE_EASY)
        self.window.resize(600, 400)
        self.window.show()

    def tearDown(self):
        # 表示したウィンドウを残すと、後のテストで Qt が落ちることがあるので必ず閉じて消す
        self.window.hide()
        self.window.deleteLater()
        from PyQt6.QtWidgets import QApplication
        QApplication.processEvents()

    def test_no_scrolling_on_any_page_after_fit(self):
        from PyQt6.QtWidgets import QApplication
        avail = self.window.screen().availableGeometry()
        self.window.fit_window_to_contents()
        self.assertGreater(self.window.height(), 400)
        self.assertLessEqual(self.window.frameGeometry().width(), avail.width())
        self.assertLessEqual(self.window.frameGeometry().height(), avail.height())
        if self.window.width() >= avail.width() - 40 or self.window.height() >= avail.height() - 60:
            self.skipTest("画面が小さく、上限で止まったので全部は収まらない")
        for page, tab_index, pack_mode in self.window._pages_to_fit():
            self.window.mode_stack.setCurrentWidget(page)
            if tab_index is not None:
                self.window.tabs.setCurrentIndex(tab_index)
            if pack_mode is not None:
                self.window.easy_page._show_pack_mode(pack_mode)
            QApplication.processEvents()
            self.assertEqual(self.window._scroll_shortfall(page), (0, 0), (tab_index, pack_mode))

    def test_restores_current_page(self):
        import easy_mode as E
        self.window.easy_page._show_pack_mode(E.PACK_EDIT)
        self.window.fit_window_to_contents()
        self.assertIs(self.window.mode_stack.currentWidget(), self.window.easy_page)
        self.assertEqual(self.window.easy_page.pack_mode, E.PACK_EDIT)

    def test_never_larger_than_screen(self):
        from PyQt6.QtCore import QRect
        self.window.fit_window_to_contents(available=QRect(0, 0, 900, 600))
        # ウィンドウの最小の大きさより小さい画面では、最小の大きさで止まる
        min_hint = self.window.minimumSizeHint()
        frame_w = self.window.frameGeometry().width() - self.window.width()
        frame_h = self.window.frameGeometry().height() - self.window.height()
        self.assertLessEqual(self.window.frameGeometry().width(), max(900, min_hint.width() + frame_w))
        self.assertLessEqual(self.window.frameGeometry().height(), max(600, min_hint.height() + frame_h))
