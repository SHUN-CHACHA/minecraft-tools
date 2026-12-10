"""
画面を分かりやすく・単純にした変更（v2.1.6 予定）のテスト。

  - 「鉱石をまとめて追加」ボタン
  - テクスチャ一覧のダブルクリックで追加
  - テクスチャ一覧で、日本語名のある（鉱石・岩石系）ものを先に並べ、区切り行を入れる
  - 日本語名でも絞り込める
  - エフェクト設定は、選んだエフェクトで使う欄だけを表示する
  - 対象ブロックを選ぶ・設定を変えると、プレビューが自動で作られる
  - アイテムの注意書きは「アイテムテクスチャ編集」タブの間だけ表示する
  - 「リソースパックを生成」ボタンを目立たせる
"""

import os
import unittest

from helpers import (  # noqa: F401
    get_app, make_window, make_texture_folder, silence_dialogs,
)
from PyQt6.QtCore import Qt
import effect_catalog as EC
import texture_names
from texture_effects import create_placeholder_ore_texture


def _browse_filenames(bt):
    """テクスチャ一覧に並んでいるファイル名（区切り行は None）を上から順に返す。"""
    return [
        bt.browse_list.item(i).data(Qt.ItemDataRole.UserRole)
        for i in range(bt.browse_list.count())
    ]


class TestAddOres(unittest.TestCase):
    def setUp(self):
        silence_dialogs()
        self.window = make_window()
        self.bt = self.window.block_tab
        self.tmp, self.block_dir, _ = make_texture_folder(
            names=("acacia_log.png", "diamond_ore.png", "deepslate_diamond_ore.png",
                   "stone.png", "iron_ore.png", "dirt.png")
        )
        self.bt.load_textures_folder(self.block_dir)

    def tearDown(self):
        self.window.close()

    def test_add_all_ores_adds_only_ores_that_exist(self):
        self.bt.on_add_all_ores()
        added = {b["filename"] for b in self.bt.target_blocks}
        self.assertEqual(added, {"diamond_ore.png", "deepslate_diamond_ore.png", "iron_ore.png"})

    def test_add_all_ores_twice_does_not_duplicate(self):
        self.bt.on_add_all_ores()
        self.bt.on_add_all_ores()
        self.assertEqual(len(self.bt.target_blocks), 3)

    def test_add_all_ores_selects_the_first_added_block(self):
        self.bt.on_add_all_ores()
        self.assertEqual(self.bt._selected_target_indices(), [0])
        self.assertEqual(self.bt.target_blocks[0]["filename"], "diamond_ore.png")

    def test_add_all_ores_without_textures_does_not_raise(self):
        window = make_window()
        try:
            window.block_tab.on_add_all_ores()  # 例外が出なければOK
            self.assertEqual(window.block_tab.target_blocks, [])
        finally:
            window.close()

    def test_ore_preset_names_all_have_japanese_names(self):
        for name in texture_names.ORE_TEXTURES:
            self.assertIsNotNone(texture_names.block_jp_name(name), name)


class TestDoubleClickAdds(unittest.TestCase):
    def setUp(self):
        silence_dialogs()
        self.window = make_window()
        self.bt = self.window.block_tab
        self.tmp, self.block_dir, _ = make_texture_folder()
        self.bt.load_textures_folder(self.block_dir)

    def tearDown(self):
        self.window.close()

    def test_double_click_adds_one_block(self):
        item = self.bt.browse_list.item(0)
        self.bt.on_browse_item_double_clicked(item)
        self.assertEqual(len(self.bt.target_blocks), 1)
        self.assertEqual(self.bt.target_blocks[0]["filename"], item.data(Qt.ItemDataRole.UserRole))

    def test_double_click_twice_does_not_duplicate(self):
        item = self.bt.browse_list.item(0)
        self.bt.on_browse_item_double_clicked(item)
        self.bt.on_browse_item_double_clicked(self.bt.browse_list.item(0))
        self.assertEqual(len(self.bt.target_blocks), 1)

    def test_double_click_is_connected(self):
        """シグナルが実際につながっていること（ダブルクリックで追加される）。"""
        item = self.bt.browse_list.item(0)
        self.bt.browse_list.itemDoubleClicked.emit(item)
        self.assertEqual(len(self.bt.target_blocks), 1)


class TestBrowseOrder(unittest.TestCase):
    def setUp(self):
        silence_dialogs()
        self.window = make_window()
        self.bt = self.window.block_tab
        self.tmp, self.block_dir, _ = make_texture_folder(
            names=("acacia_log.png", "zzz_unknown.png", "stone.png", "diamond_ore.png")
        )
        self.bt.load_textures_folder(self.block_dir)

    def tearDown(self):
        self.window.close()

    def test_named_blocks_come_first_in_name_table_order_then_divider(self):
        # 対応表では diamond_ore（鉱石）が stone（岩石）より前
        self.assertEqual(
            _browse_filenames(self.bt),
            ["diamond_ore.png", "stone.png", None, "acacia_log.png", "zzz_unknown.png"],
        )

    def test_divider_cannot_be_selected_or_added(self):
        divider = self.bt.browse_list.item(2)
        self.assertEqual(divider.flags(), Qt.ItemFlag.NoItemFlags)
        self.bt.on_browse_item_double_clicked(divider)  # 例外が出なければOK
        self.assertEqual(self.bt.target_blocks, [])

    def test_select_all_then_add_ignores_divider(self):
        self.bt.browse_list.selectAll()
        self.bt.on_add_to_targets()
        self.assertEqual(len(self.bt.target_blocks), 4)

    def test_no_divider_when_only_one_group_is_shown(self):
        self.bt.search_box.setText("acacia")
        self.assertEqual(_browse_filenames(self.bt), ["acacia_log.png"])

    def test_search_by_japanese_name(self):
        self.bt.search_box.setText("ダイヤ")
        self.assertEqual(_browse_filenames(self.bt), ["diamond_ore.png"])


class TestEffectFieldsVisibility(unittest.TestCase):
    def setUp(self):
        silence_dialogs()
        self.window = make_window()
        self.panel = self.window.block_tab.effect_panel

    def tearDown(self):
        self.window.close()

    def _visible(self, widget):
        return self.panel._form.isRowVisible(widget)

    def test_blink_shows_only_its_fields(self):
        self.panel.set_effect_key(EC.BLINK)
        self.panel.update_param_visibility()
        self.assertTrue(self._visible(self.panel.dark_factor_spin))
        self.assertTrue(self._visible(self.panel.frametime_spin))
        self.assertFalse(self._visible(self.panel.gradient_band_count_spin))
        self.assertFalse(self._visible(self.panel.border_color_btn))
        self.assertFalse(self._visible(self.panel.thickness_spin))

    def test_gradient_shows_gradient_fields(self):
        self.panel.set_effect_key(EC.RAINBOW_GRADIENT)
        self.panel.update_param_visibility()
        self.assertTrue(self._visible(self.panel.gradient_band_count_spin))
        self.assertTrue(self._visible(self.panel.gradient_transparency_spin))
        self.assertFalse(self._visible(self.panel.dark_factor_spin))

    def test_effect_combo_is_always_visible(self):
        for key in EC.BLOCK_EFFECT_KEYS:
            self.panel.set_effect_key(key)
            self.panel.update_param_visibility()
            self.assertTrue(self._visible(self.panel.body_combo))
            self.assertTrue(self._visible(self.panel.border_combo))

    def test_hidden_value_is_kept_when_switching_back(self):
        self.panel.set_editing_enabled(True)
        self.panel.set_effect_key(EC.BLINK)
        self.panel.dark_factor_spin.setValue(0.8)
        self.panel.set_effect_key(EC.RAINBOW)
        self.panel.set_effect_key(EC.BLINK)
        self.assertAlmostEqual(self.panel.dark_factor_spin.value(), 0.8)

    def test_item_tab_panel_hides_fields_for_none(self):
        panel = self.window.item_tab.effect_panel
        panel.set_effect_key(EC.NONE)
        panel.update_param_visibility()
        self.assertFalse(panel._form.isRowVisible(panel.frametime_spin))
        self.assertFalse(panel._form.isRowVisible(panel.frame_count_spin))


class TestAutoPreview(unittest.TestCase):
    def setUp(self):
        silence_dialogs()
        self.window = make_window()
        self.bt = self.window.block_tab
        self.tmp, self.block_dir, _ = make_texture_folder()
        self.bt.load_textures_folder(self.block_dir)
        self.bt.browse_list.selectAll()
        self.bt.on_add_to_targets()

    def tearDown(self):
        self.window.close()

    def test_selecting_a_block_schedules_preview(self):
        self.bt.target_list.clearSelection()
        self.bt.target_list.setCurrentRow(0)
        self.assertTrue(self.bt._auto_preview_timer.isActive())

    def test_auto_preview_creates_a_movie(self):
        self.bt.target_list.setCurrentRow(0)
        self.bt._auto_preview()
        self.assertIsNotNone(self.bt.preview_label.movie())

    def test_changing_a_setting_schedules_preview(self):
        self.bt.target_list.setCurrentRow(0)
        self.bt._auto_preview_timer.stop()
        self.bt.effect_panel.set_effect_key(EC.BLINK)
        self.assertTrue(self.bt._auto_preview_timer.isActive())

    def test_clearing_selection_clears_preview(self):
        self.bt.target_list.setCurrentRow(0)
        self.bt._auto_preview()
        self.bt.target_list.clearSelection()
        self.assertIsNone(self.bt.preview_label.movie())
        self.assertFalse(self.bt._auto_preview_timer.isActive())

    def test_auto_preview_with_missing_file_does_not_raise(self):
        self.bt.target_blocks[0]["path"] = self.bt.target_blocks[0]["path"] + ".missing"
        self.bt.target_list.setCurrentRow(0)
        self.bt._auto_preview()  # ダイアログを出さず、例外も出なければOK
        self.assertIn("読み込めません", self.bt.preview_label.text())


class TestItemAutoPreview(unittest.TestCase):
    """アイテムテクスチャ編集タブも、ブロックと同じく自動でプレビューする。"""

    def setUp(self):
        silence_dialogs()
        self.window = make_window()
        self.it = self.window.item_tab
        self.tmp, self.block_dir, self.item_dir = make_texture_folder()
        create_placeholder_ore_texture().save(os.path.join(self.item_dir, "golden_apple.png"))
        self.window.block_tab.load_textures_folder(self.block_dir)
        self.it.browse_list.selectAll()
        self.it._on_add_targets()
        self.assertEqual(len(self.it.target_items), 2)

    def tearDown(self):
        self.window.close()

    def _select_row(self, row):
        self.it.target_list.clearSelection()
        self.it.target_list.setCurrentRow(row)

    def test_selecting_an_item_schedules_preview(self):
        self._select_row(0)
        self.assertTrue(self.it._auto_preview_timer.isActive())

    def test_auto_preview_creates_a_movie(self):
        self._select_row(0)
        self.it._auto_preview()
        self.assertIsNotNone(self.it.effect_preview_label.movie())

    def test_changing_effect_schedules_preview(self):
        self._select_row(0)
        self.it._auto_preview_timer.stop()
        self.it.effect_panel.set_effect_key(EC.BLINK)
        self.assertTrue(self.it._auto_preview_timer.isActive())

    def test_effect_none_still_shows_the_picture(self):
        """エフェクト「なし」でも、元の絵がそのままプレビューに出る。"""
        self._select_row(0)
        self.it.effect_panel.set_effect_key(EC.NONE)
        self.it._auto_preview()
        self.assertIsNotNone(self.it.effect_preview_label.movie())

    def test_multi_selection_previews_the_first_item(self):
        self.it.target_list.selectAll()
        self.assertIsNone(self.it._current_filename)
        self.assertEqual(self.it._preview_filename(), self.it._effect_target_filenames[0])
        self.it._auto_preview()
        self.assertIsNotNone(self.it.effect_preview_label.movie())

    def test_importing_an_image_schedules_preview(self):
        self._select_row(0)
        self.it._auto_preview_timer.stop()
        png = os.path.join(self.tmp, "custom.png")
        create_placeholder_ore_texture().save(png)
        self.assertTrue(self.it.import_image_path(png))
        self.assertTrue(self.it._auto_preview_timer.isActive())

    def test_clearing_image_schedules_preview(self):
        self._select_row(0)
        self.it._auto_preview_timer.stop()
        self.it._on_clear_image()
        self.assertTrue(self.it._auto_preview_timer.isActive())

    def test_clearing_selection_clears_preview(self):
        self._select_row(0)
        self.it._auto_preview()
        self.it.target_list.clearSelection()
        self.assertIsNone(self.it.effect_preview_label.movie())
        self.assertFalse(self.it._auto_preview_timer.isActive())
        self.assertEqual(self.it.effect_preview_label.text(), self.it.PREVIEW_PLACEHOLDER)

    def test_auto_preview_with_missing_file_does_not_raise(self):
        self.it.target_items[0]["path"] += ".missing"
        self._select_row(0)
        self.it._auto_preview()  # ダイアログを出さず、例外も出なければOK
        self.assertIn("読み込めません", self.it.effect_preview_label.text())


class TestGenerateSummaryUpdatesImmediately(unittest.TestCase):
    """画面上部の「生成予定」は、タブを切り替えなくても、内容を変えたらすぐ数え直す。
    （以前はアイテム・GUIアイコンの変更が、タブを切り替えるまで反映されなかった）"""

    def setUp(self):
        silence_dialogs()
        self.window = make_window()
        self.tmp, self.block_dir, self.item_dir = make_texture_folder()
        self.window.block_tab.load_textures_folder(self.block_dir)
        self.label = self.window.generate_summary_label

    def tearDown(self):
        self.window.close()

    def _add_first_item(self):
        it = self.window.item_tab
        it.browse_list.selectAll()
        it._on_add_targets()
        it.target_list.setCurrentRow(0)
        return it

    def test_item_effect_change_updates_summary_without_switching_tabs(self):
        it = self._add_first_item()
        self.assertIn("まだ何も対象がありません", self.label.text())
        it.effect_panel.set_effect_key(EC.RAINBOW)
        self.assertIn("アイテムテクスチャ1件", self.label.text())

    def test_item_effect_back_to_none_updates_summary(self):
        it = self._add_first_item()
        it.effect_panel.set_effect_key(EC.RAINBOW)
        it.effect_panel.set_effect_key(EC.NONE)
        self.assertIn("まだ何も対象がありません", self.label.text())

    def test_item_image_import_updates_summary(self):
        it = self._add_first_item()
        png = os.path.join(self.tmp, "custom.png")
        create_placeholder_ore_texture().save(png)
        self.assertTrue(it.import_image_path(png))
        self.assertIn("アイテムテクスチャ1件", self.label.text())

    def test_gui_icon_save_updates_summary(self):
        gui = self.window.gui_icon_tab
        for i in range(gui.variant_list.count()):
            item = gui.variant_list.item(i)
            if item.data(Qt.ItemDataRole.UserRole) == "full":
                gui.variant_list.setCurrentItem(item)
                break
        from PIL import Image
        gui.canvas.load_image(Image.new("RGBA", (9, 9), (255, 0, 0, 255)))
        gui._on_save_variant()
        self.assertIn("GUIアイコン1件", self.label.text())

    def test_adding_blocks_still_updates_summary(self):
        bt = self.window.block_tab
        bt.browse_list.selectAll()
        bt.on_add_to_targets()
        self.assertIn("ブロック3件", self.label.text())


class TestHeaderAndWarnings(unittest.TestCase):
    def setUp(self):
        silence_dialogs()
        self.window = make_window()

    def tearDown(self):
        self.window.close()

    def test_item_warning_only_on_item_tab(self):
        w = self.window
        w.show()
        get_app().processEvents()
        w.tabs.setCurrentWidget(w.block_tab)
        self.assertFalse(w.item_warning_banner.isVisible())
        w.tabs.setCurrentWidget(w.item_tab)
        self.assertTrue(w.item_warning_banner.isVisible())
        w.tabs.setCurrentWidget(w.source_tab)
        self.assertFalse(w.item_warning_banner.isVisible())

    def test_generate_button_is_highlighted(self):
        btn = self.window.generate_btn
        self.assertIn("リソースパックを生成", btn.text())
        self.assertIn("background", btn.styleSheet())


if __name__ == "__main__":
    unittest.main()
