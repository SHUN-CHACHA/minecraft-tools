# -*- coding: utf-8 -*-
"""かんたんモード（v2.1.10〜）。
1画面で「使うマイクラ → 鉱石 → 光り方 → 作る」ができ、データは「くわしく設定」と共通であること。"""
import json
import os
import tempfile
import unittest
import zipfile

from helpers import get_app, make_window, make_jar, silence_dialogs
import main as M
import effect_catalog as EC
import easy_mode as E
from minecraft_targets import MinecraftTarget


def _fake_target(tmp, version="26.4"):
    game_dir = os.path.join(tmp, "inst", "minecraft")
    os.makedirs(os.path.join(game_dir, "resourcepacks"))
    jar = make_jar(tmp, block_names=(
        "diamond_ore.png", "deepslate_diamond_ore.png", "iron_ore.png",
        "coal_ore.png", "stone.png"))
    return MinecraftTarget(kind="prism", name="テスト", version=version,
                           game_dir=game_dir, jar_path=jar)


class TestEasyMode(unittest.TestCase):
    def setUp(self):
        silence_dialogs()
        self.tmp = tempfile.mkdtemp(prefix="ore_easy_")
        self.target = _fake_target(self.tmp)
        self.w = make_window()
        self.bt = self.w.block_tab
        self.bt.find_minecraft_targets = lambda: [self.target]
        self.w._find_minecraft_on_startup()
        self.easy = self.w.easy_page

    def _choose_minecraft(self):
        self.w.set_ui_mode(M.UI_MODE_EASY)
        self.easy.on_mc_chosen(0)

    def test_switching_modes(self):
        self.w.set_ui_mode(M.UI_MODE_EASY)
        self.assertIs(self.w.mode_stack.currentWidget(), self.easy)
        self.assertTrue(self.w.easy_mode_btn.isChecked())
        self.w.set_ui_mode(M.UI_MODE_DETAIL)
        self.assertIs(self.w.mode_stack.currentWidget(), self.w.detail_page)
        self.assertTrue(self.w.detail_mode_btn.isChecked())
        self.assertFalse(self.w.easy_mode_btn.isChecked())

    def test_new_window_starts_easy(self):
        # make_window はくわしく設定に切り替えて返すので、素の起動を確かめる
        w = M.OreHighlighterWindow()
        self.assertEqual(w.ui_mode, M.UI_MODE_EASY)

    def test_mode_is_remembered(self):
        self.w.set_ui_mode(M.UI_MODE_DETAIL)
        self.assertEqual(self.w._current_config()["ui_mode"], M.UI_MODE_DETAIL)
        self.w._save_config_to_path(M.AUTO_CONFIG_PATH)
        w2 = M.OreHighlighterWindow()
        self.assertEqual(w2.ui_mode, M.UI_MODE_DETAIL)

    def test_minecraft_list_is_shared(self):
        self.w.set_ui_mode(M.UI_MODE_EASY)
        self.assertEqual(self.easy.mc_combo.count(), 1)
        self.easy.on_mc_chosen(0)
        self.assertTrue(self.bt.textures_dir)
        self.assertEqual(self.bt.mc_target_combo.currentIndex(), 0)
        self.assertIn("テスト", self.easy.mc_info_label.text())
        self.assertEqual(os.path.normcase(self.bt.output_dir),
                         os.path.normcase(self.target.resourcepacks_dir))

    def test_defaults(self):
        self.assertEqual(self.easy.chosen_effect(), EC.RAINBOW_OUTLINE)
        self.assertIn("diamond_ore", self.easy.chosen_ore_names())
        self.assertNotIn("coal_ore", self.easy.chosen_ore_names())

    def test_defaults_are_all_unchecked(self):
        """アプリでは、最初は鉱石に1つもチェックが入らない（v2.5.2〜。以前はダイヤ・古代の残骸・
        エメラルド・金・鉄に入っていた）。光り方は「虹色＋枠線」のまま。何も選ばずに作ろうとすると、選ぶように案内する。"""
        import easy_mode
        from helpers import SHIPPED_DEFAULT_CHECKED
        self.assertEqual(SHIPPED_DEFAULT_CHECKED, set())
        saved = easy_mode.DEFAULT_CHECKED
        easy_mode.DEFAULT_CHECKED = SHIPPED_DEFAULT_CHECKED
        try:
            self._choose_minecraft()
            self.easy.start_new_pack(ask=False)
            self.assertEqual(self.easy.chosen_ore_names(), [])
            self.assertFalse(any(cb.isChecked() for cb in self.easy.ore_checks))
            self.assertEqual(self.easy.chosen_effect(), EC.RAINBOW_OUTLINE)
            self.assertEqual(self.bt.target_blocks, [], "選んでいない鉱石は、くわしく設定にも入らない")
            infos = []
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.information = staticmethod(lambda _p, _t, text, *a, **k: infos.append(text))
            before = set(os.listdir(self.target.resourcepacks_dir))
            self.easy.on_generate_clicked()
            self.assertTrue(any("1つ以上チェック" in t for t in infos), infos)
            self.assertEqual(set(os.listdir(self.target.resourcepacks_dir)), before, "何も選ばずにパックを作っている")
        finally:
            easy_mode.DEFAULT_CHECKED = saved

    def test_generate_writes_ores_with_chosen_effect(self):
        self._choose_minecraft()
        self.easy.effect_buttons[EC.BLINK].setChecked(True)
        self.easy.on_generate_clicked()
        names = {b["filename"]: b["effect"] for b in self.bt.target_blocks}
        # 選んだ鉱石のうち、このバージョンにある絵だけ（深層岩版もいっしょ）
        self.assertEqual(set(names), {"diamond_ore.png", "deepslate_diamond_ore.png", "iron_ore.png"})
        self.assertTrue(all(e == EC.BLINK for e in names.values()))
        zip_path = os.path.join(self.target.resourcepacks_dir, self.bt.get_pack_name() + ".zip")
        self.assertTrue(os.path.isfile(zip_path))
        with zipfile.ZipFile(zip_path) as z:
            self.assertIn("assets/minecraft/textures/block/diamond_ore.png", z.namelist())
            json.loads(z.read("pack.mcmeta"))

    def test_keeps_non_ore_blocks_and_detail_settings(self):
        self._choose_minecraft()
        self.bt._add_targets(["stone.png", "diamond_ore.png"])
        for b in self.bt.target_blocks:
            if b["filename"] == "diamond_ore.png":
                b["thickness"] = 3
        self.easy.sync_choices()
        self.assertTrue(self.easy.ore_checks[0].isChecked())   # ダイヤ
        self.assertFalse(self.easy.ore_checks[4].isChecked())  # 鉄（入っていない）
        self.assertTrue(self.easy.apply_to_block_tab())
        by_name = {b["filename"]: b for b in self.bt.target_blocks}
        self.assertIn("stone.png", by_name)                    # 鉱石以外は残る
        self.assertEqual(by_name["diamond_ore.png"]["thickness"], 3)  # くわしく設定の調整も残る
        self.assertNotIn("iron_ore.png", by_name)

    def test_unchecked_ore_is_removed(self):
        self._choose_minecraft()
        self.assertTrue(self.easy.apply_to_block_tab())
        self.assertIn("iron_ore.png", {b["filename"] for b in self.bt.target_blocks})
        self.easy.ore_checks[4].setChecked(False)  # 鉄
        self.assertTrue(self.easy.apply_to_block_tab())
        self.assertNotIn("iron_ore.png", {b["filename"] for b in self.bt.target_blocks})

    def test_needs_minecraft_and_ores(self):
        self.w.set_ui_mode(M.UI_MODE_EASY)
        self.assertFalse(self.easy.apply_to_block_tab())  # マイクラ未選択
        self.easy.on_mc_chosen(0)
        self.easy._set_all_ores(False)
        self.assertFalse(self.easy.apply_to_block_tab())  # 鉱石なし
        self.assertEqual(self.bt.target_blocks, [])

    def test_previews_animate(self):
        self._choose_minecraft()
        for key, _n, _d in E.EFFECT_CHOICES:
            self.assertGreater(len(self.easy._frames[key]), 1, key)
        self.assertFalse(self.easy.effect_buttons[EC.RAINBOW_OUTLINE].icon().isNull())
        self.assertFalse(self.easy.ore_checks[0].icon().isNull())

    def test_pack_name_is_shared(self):
        self._choose_minecraft()
        self.easy.pack_name_edit.setText("")
        self.easy.pack_name_edit.insert("鉱石だけ")  # 手で打ったのと同じ（textEdited が出る）
        self.assertEqual(self.bt.pack_name_edit.text(), "鉱石だけ")
        self.bt.pack_name_edit.setText("くわしく側")
        self.assertEqual(self.easy.pack_name_edit.text(), "くわしく側")

    def _zip_of(self, name):
        return os.path.join(self.target.resourcepacks_dir, name + ".zip")

    def test_new_pack_then_edit(self):
        self._choose_minecraft()
        self.assertEqual(self.easy.pack_mode, E.PACK_NEW)
        self.bt.pack_name_edit.setText("一つ目")
        self.assertIn("新しいパック", self.easy.name_state_label.text())
        self.easy.on_generate_clicked()
        self.assertTrue(os.path.isfile(self._zip_of("一つ目")))
        # できたパックは、次からは「直す」対象
        self.assertEqual(self.easy.pack_mode, E.PACK_EDIT)
        self.assertEqual(self.easy.pack_combo.currentText(), "一つ目")
        self.assertTrue(self.easy._editing_in_place())

    def test_start_new_pack_clears_and_makes_unique_name(self):
        self._choose_minecraft()
        self.bt.pack_name_edit.setText("PrismOre")
        self.easy.on_generate_clicked()
        self.bt._add_targets(["stone.png"])
        self.easy.ore_checks[0].setChecked(False)
        self.easy.new_radio.click()  # 確認は silence_dialogs で「はい」
        self.assertEqual(self.easy.pack_mode, E.PACK_NEW)
        self.assertEqual(self.bt.target_blocks, [])
        self.assertTrue(self.easy.ore_checks[0].isChecked())  # おすすめに戻る
        self.assertEqual(self.bt.get_pack_name(), "PrismOre2")
        self.easy.on_generate_clicked()
        self.assertTrue(os.path.isfile(self._zip_of("PrismOre")))
        self.assertTrue(os.path.isfile(self._zip_of("PrismOre2")))

    def test_start_new_pack_without_changes_does_not_ask(self):
        """作ったばかりで手を加えていなければ、聞かずに新しいパックにする（消えて困るものが無い）。"""
        from PyQt6.QtWidgets import QMessageBox
        self._choose_minecraft()
        self.easy.on_generate_clicked()
        asked = []
        QMessageBox.question = staticmethod(lambda *a, **k: asked.append(a[1]) or QMessageBox.StandardButton.No)
        self.easy.new_radio.click()
        self.assertEqual(asked, [])
        self.assertEqual(self.easy.pack_mode, E.PACK_NEW)
        self.assertEqual(self.bt.target_blocks, [])

    def test_start_new_pack_can_be_cancelled(self):
        from PyQt6.QtWidgets import QMessageBox
        self._choose_minecraft()
        self.bt.pack_name_edit.setText("残す")
        self.easy.on_generate_clicked()
        self.easy.effect_buttons[EC.BLINK].click()  # 作ったあとに手を加えた（まだパックにしていない）
        silence_dialogs(answer=QMessageBox.StandardButton.No)
        self.easy.new_radio.click()
        self.assertEqual(self.easy.pack_mode, E.PACK_EDIT)
        self.assertTrue(self.easy.edit_radio.isChecked())
        self.assertTrue(self.bt.target_blocks)
        self.assertEqual(self.bt.get_pack_name(), "残す")

    def test_edit_existing_pack_restores_its_settings(self):
        self._choose_minecraft()
        self.bt.pack_name_edit.setText("石炭パック")
        self.easy._set_all_ores(False)
        self.easy.ore_checks[8].setChecked(True)  # 石炭
        self.easy.effect_buttons[EC.BLINK].setChecked(True)
        self.easy.on_generate_clicked()
        self.easy.start_new_pack(ask=False)
        self.assertNotIn("coal_ore", self.easy.chosen_ore_names())
        # 一覧から選んで直す
        self.easy.edit_radio.click()
        idx = self.easy.pack_combo.findText("石炭パック")
        self.assertGreaterEqual(idx, 0)
        self.easy.on_pack_chosen(idx)
        self.assertEqual(self.bt.get_pack_name(), "石炭パック")
        self.assertTrue(self.easy.ore_checks[8].isChecked())
        self.assertFalse(self.easy.ore_checks[0].isChecked())
        self.assertEqual(self.easy.chosen_effect(), EC.BLINK)
        # 鉄を足して作り直す（上書き確認は出さない）
        self.assertEqual(self.easy.generation_target()[0], "self")
        asked = []
        orig = self.bt._confirm_overwrite_if_needed
        self.bt._confirm_overwrite_if_needed = lambda *a: asked.append(a) or True
        try:
            self.easy.ore_checks[4].setChecked(True)
            self.easy.on_generate_clicked()
        finally:
            self.bt._confirm_overwrite_if_needed = orig
        self.assertEqual(asked, [])
        with zipfile.ZipFile(self._zip_of("石炭パック")) as z:
            self.assertIn("assets/minecraft/textures/block/iron_ore.png", z.namelist())

    def test_pack_from_elsewhere_goes_to_chosen_minecraft(self):
        self._choose_minecraft()
        other = os.path.join(self.tmp, "elsewhere")
        os.makedirs(other)
        self.bt.pack_name_edit.setText("もらったパック")
        self.easy.on_generate_clicked()
        os.replace(self._zip_of("もらったパック"), os.path.join(other, "もらったパック.zip"))
        self.easy.start_new_pack(ask=False)
        self.assertTrue(self.easy.open_pack_path(os.path.join(other, "もらったパック.zip")))
        self.assertEqual(self.easy.pack_mode, E.PACK_EDIT)
        self.assertFalse(self.easy._editing_in_place())
        self.assertEqual(os.path.normcase(self.bt.output_dir),
                         os.path.normcase(self.target.resourcepacks_dir))
        self.easy.on_generate_clicked()
        self.assertTrue(os.path.isfile(self._zip_of("もらったパック")))
        self.assertTrue(os.path.isfile(os.path.join(other, "もらったパック.zip")))  # 元はそのまま

    def test_list_only_this_tools_packs(self):
        self._choose_minecraft()
        rp = self.target.resourcepacks_dir
        with zipfile.ZipFile(os.path.join(rp, "よそのパック.zip"), "w") as z:
            z.writestr("pack.mcmeta", "{}")
        self.bt.pack_name_edit.setText("うちのパック")
        self.easy.on_generate_clicked()
        names = [n for n, _p in self.easy.list_packs()]
        self.assertEqual(names, ["うちのパック"])

    def _drop_event(self, path):
        from PyQt6.QtCore import QUrl
        accepted = []

        class _Mime:
            def hasUrls(self):
                return True

            def urls(self):
                return [QUrl.fromLocalFile(path)]

        class _Ev:
            def mimeData(self):
                return _Mime()

            def acceptProposedAction(self):
                accepted.append(True)

            def ignore(self):
                accepted.append(False)

        return _Ev(), accepted

    def test_drop_zone_opens_pack(self):
        self._choose_minecraft()
        self.bt.pack_name_edit.setText("落とすパック")
        self.easy.on_generate_clicked()
        self.easy.start_new_pack(ask=False)
        path = self._zip_of("落とすパック")
        ev, accepted = self._drop_event(path)
        self.easy.drop_zone.dragEnterEvent(ev)
        self.assertEqual(accepted, [True])
        self.easy.drop_zone.dropEvent(ev)
        self.assertEqual(self.easy.pack_mode, E.PACK_EDIT)
        self.assertEqual(self.bt.get_pack_name(), "落とすパック")

    def test_window_ignores_drop_outside_zone_in_easy_mode(self):
        self._choose_minecraft()
        self.bt.pack_name_edit.setText("枠の外")
        self.easy.on_generate_clicked()
        self.easy.start_new_pack(ask=False)
        ev, accepted = self._drop_event(self._zip_of("枠の外"))
        self.w.dragEnterEvent(ev)
        self.assertEqual(accepted, [False])
        self.w.dropEvent(ev)
        self.assertEqual(self.easy.pack_mode, E.PACK_NEW)
        self.assertNotEqual(self.bt.get_pack_name(), "枠の外")


class TestNewOrEditPack(unittest.TestCase):
    """「新しいパックを作る／今あるパックを直す」（v2.1.15〜）。
    - 起動したときは、いつも空の新しいパック（前回のパックがマイクラにあっても）
    - 前のパックは「今あるパックを直す」で選んで開く
    - かんたん・くわしく設定で同じ状態・同じ動き"""

    def setUp(self):
        silence_dialogs()
        self.tmp = tempfile.mkdtemp(prefix="ore_easy_newedit_")
        self.target = _fake_target(self.tmp)
        self.w = make_window()
        self.w.block_tab.find_minecraft_targets = lambda: [self.target]
        self.w._find_minecraft_on_startup()

    def _item_settings(self, w):
        fn = "diamond_pickaxe.png"
        return {"target_items": [{"filename": fn, "path": os.path.join(w.item_tab.items_dir, fn)}],
                "item_configs": {fn: dict(EC.DEFAULT_ITEM_SETTINGS, effect=EC.RAINBOW)}}

    def _save_previous_session(self, generate):
        """前回の作業: 「前回のパック」に鉱石とアイテムの光り方を入れて終了した状態を作る。"""
        w = self.w
        w.set_ui_mode(M.UI_MODE_EASY)
        w.easy_page.on_mc_chosen(0)
        w.block_tab.pack_name_edit.setText("前回のパック")
        w.easy_page.apply_to_block_tab(quiet=True)
        w.item_tab.deserialize(self._item_settings(w))
        self.assertEqual(w.item_tab.get_filled_count(), 1)
        if generate:
            w.easy_page.on_generate_clicked()
            self.assertTrue(os.path.isfile(self._zip("前回のパック")))
        w._save_config_to_path(M.AUTO_CONFIG_PATH)

    def _zip(self, name):
        return os.path.join(self.target.resourcepacks_dir, name + ".zip")

    def _restart(self, targets=None):
        w2 = M.OreHighlighterWindow()
        w2.block_tab.find_minecraft_targets = lambda: targets or [self.target]
        w2._find_minecraft_on_startup()
        return w2

    def _assert_empty_new(self, w):
        self.assertEqual(w.easy_page.pack_mode, E.PACK_NEW)
        self.assertEqual(w.item_tab.get_filled_count(), 0)
        self.assertEqual(w.block_tab.target_blocks, [])
        self.assertEqual(w.gui_icon_tab.get_filled_count(), 0)

    def test_startup_is_new_and_empty_even_if_previous_pack_exists(self):
        self._save_previous_session(generate=True)
        w2 = self._restart()
        self._assert_empty_new(w2)
        self.assertNotEqual(w2.block_tab.get_pack_name(), "前回のパック", "前のパックを上書きしない名前")
        self.assertIn("新しいパック", w2.pack_state_label.text())
        # 前回のマイクラは覚えている
        self.assertEqual(w2.block_tab.mc_target_combo.currentIndex(), 0)
        # 前のパックは「今あるパックを直す」で選んで開ける
        w2.set_ui_mode(M.UI_MODE_EASY)
        w2.easy_page.choose_pack_mode(E.PACK_EDIT)
        self.assertEqual(w2.easy_page.pack_mode, E.PACK_NEW, "選ぶまでは新しいパックのまま")
        w2.easy_page.on_pack_chosen(w2.easy_page.pack_combo.findText("前回のパック"))
        self.assertEqual(w2.easy_page.pack_mode, E.PACK_EDIT)
        self.assertEqual(w2.block_tab.get_pack_name(), "前回のパック")
        self.assertEqual(w2.item_tab.get_filled_count(), 1)
        self.assertIn("直しています", w2.pack_state_label.text())

    def test_previous_unsaved_items_are_not_carried(self):
        self._save_previous_session(generate=False)
        w2 = self._restart()
        self._assert_empty_new(w2)
        w2.set_ui_mode(M.UI_MODE_EASY)
        w2.easy_page.on_mc_chosen(0)
        self._assert_empty_new(w2)
        w2.easy_page.on_generate_clicked()
        with zipfile.ZipFile(self._zip(w2.block_tab.get_pack_name())) as z:
            names = z.namelist()
        self.assertFalse([n for n in names if "/textures/item/" in n], names)

    def test_detail_new_pack_button_clears(self):
        w = self.w
        w.block_tab.on_mc_target_chosen(0)
        w.item_tab.deserialize(self._item_settings(w))
        w.on_new_pack_clicked()  # 確認は silence_dialogs で「はい」
        self._assert_empty_new(w)

    def test_detail_edit_menu_lists_packs_and_opens(self):
        self._save_previous_session(generate=True)
        w2 = self._restart()  # くわしく設定で起動（前回の表示モード）でも同じ
        w2.set_ui_mode(M.UI_MODE_DETAIL)
        menu = w2.build_edit_pack_menu()
        texts = [a.text() for a in menu.actions()]
        self.assertIn("　前回のパック", texts)
        self.assertTrue(any("zip" in t for t in texts))
        w2._open_pack_for_edit(self._zip("前回のパック"))
        self.assertEqual(w2.easy_page.pack_mode, E.PACK_EDIT)
        self.assertEqual(w2.item_tab.get_filled_count(), 1)
        self.assertIn("「前回のパック」を直しています", w2.pack_state_label.text())

    def test_detail_import_project_also_means_edit(self):
        """読み込みタブの「既存のPrism Oreプロジェクトを開く」で開いても「直す」になる。"""
        self._save_previous_session(generate=True)
        w2 = self._restart()
        w2.block_tab.on_mc_target_chosen(0)
        w2.block_tab.open_pack(self._zip("前回のパック"))
        self.assertEqual(w2.easy_page.pack_mode, E.PACK_EDIT)

    def test_switching_minecraft_while_editing_starts_new(self):
        other = _fake_target(tempfile.mkdtemp(prefix="ore_easy_other_"))
        self._save_previous_session(generate=True)
        w2 = self._restart(targets=[self.target, other])
        w2.block_tab.on_mc_target_chosen(0)
        w2._open_pack_for_edit(self._zip("前回のパック"))
        self.assertEqual(w2.item_tab.get_filled_count(), 1)
        w2.block_tab.on_mc_target_chosen(1)  # くわしく設定の「読み込み」タブで替えた
        self._assert_empty_new(w2)

    def test_switching_minecraft_with_unsaved_work_asks(self):
        w = self.w
        w.block_tab.on_mc_target_chosen(0)
        w.item_tab.deserialize(self._item_settings(w))
        other = _fake_target(tempfile.mkdtemp(prefix="ore_easy_other2_"))
        w.block_tab.find_minecraft_targets = lambda: [self.target, other]
        w.block_tab.refresh_minecraft_targets()
        asked = []
        from PyQt6.QtWidgets import QMessageBox
        QMessageBox.question = staticmethod(lambda *a, **k: (asked.append(a[1]), QMessageBox.StandardButton.No)[1])
        w.block_tab.on_mc_target_chosen(1)
        self.assertTrue(asked, "パックにしていない内容があるときは聞く")
        self.assertEqual(w.item_tab.get_filled_count(), 1, "「いいえ」なら消さない")
        self.assertEqual(w.easy_page.pack_mode, E.PACK_NEW)

    def test_easy_and_detail_show_the_same_state(self):
        w = self.w
        w.set_ui_mode(M.UI_MODE_EASY)
        w.easy_page.on_mc_chosen(0)
        w.easy_page.on_generate_clicked()
        self.assertEqual(w.easy_page.pack_mode, E.PACK_EDIT)
        self.assertIn("直しています", w.pack_state_label.text())
        w.set_ui_mode(M.UI_MODE_DETAIL)
        w.on_new_pack_clicked()
        w.set_ui_mode(M.UI_MODE_EASY)
        self.assertEqual(w.easy_page.pack_mode, E.PACK_NEW)
        self.assertTrue(w.easy_page.new_radio.isChecked())

    def test_close_warns_about_unsaved_work(self):
        w = self.w
        w.block_tab.on_mc_target_chosen(0)
        w.item_tab.deserialize(self._item_settings(w))
        asked = []
        from PyQt6.QtWidgets import QMessageBox
        QMessageBox.question = staticmethod(lambda *a, **k: (asked.append(a[1]), QMessageBox.StandardButton.No)[1])
        self.assertFalse(w.close(), "「いいえ」なら終了しない")
        self.assertIn("終了", asked)
        silence_dialogs()
        w.easy_page.note_pack_generated()  # パックにした内容なら聞かない
        asked.clear()
        self.assertTrue(w.close())

    # ---- 「かんたん」「くわしく」で起こりうる問題への対策（v2.1.15） ----
    def _ready_easy(self):
        self.w.set_ui_mode(M.UI_MODE_EASY)
        self.w.easy_page.on_mc_chosen(0)
        return self.w.easy_page

    def _make_pack(self, name, effect=EC.BLINK):
        easy = self._ready_easy()
        easy.start_new_pack(ask=False)
        self.w.block_tab.pack_name_edit.setText(name)
        easy.effect_buttons[effect].click()
        easy.on_generate_clicked()
        self.assertTrue(os.path.isfile(self._zip(name)))
        return easy

    def _count_questions(self, answer):
        from PyQt6.QtWidgets import QMessageBox
        asked = []
        QMessageBox.question = staticmethod(lambda *a, **k: (asked.append(a[1]), answer)[1])
        return asked

    def test_1_other_place_pack_asks_before_overwriting_same_name_in_minecraft(self):
        """ほかの場所のパックを開いても、マイクラの中の同じ名前の別パックは、聞かずに上書きしない。
        「やめる」ならそのまま。名前を変えれば聞かずに作れる（v2.4.1〜 聞いてから上書きできる）。"""
        from PyQt6.QtWidgets import QMessageBox
        easy = self._make_pack("同じ名前")
        elsewhere = tempfile.mkdtemp(prefix="ore_elsewhere_")
        other_zip = os.path.join(elsewhere, "同じ名前.zip")
        import shutil
        shutil.copyfile(self._zip("同じ名前"), other_zip)
        mtime = os.path.getmtime(self._zip("同じ名前"))
        easy.start_new_pack(ask=False)
        self.assertTrue(easy.open_pack_path(other_zip))
        self.assertEqual(easy.generation_target()[0], "taken")
        self.assertTrue(easy.new_panel.isVisibleTo(easy), "名前を変えられるように、名前の欄を出す")
        self.assertTrue(easy.generate_btn.isEnabled(), "押せる（押したときに確認を出す）")
        self.assertIn("上書きするか別の名前で保存するか聞きます", self.w.pack_state_label.text())
        from helpers import answer_overwrite
        asked = answer_overwrite("やめる")
        easy.on_generate_clicked()
        self.assertEqual(len(asked), 1)
        self.assertEqual(os.path.getmtime(self._zip("同じ名前")), mtime)
        self.w.block_tab.pack_name_edit.setText("同じ名前2")
        self.assertTrue(easy.generate_btn.isEnabled())

    def test_2_missing_blocks_are_warned_when_opening(self):
        easy = self._ready_easy()
        pack = os.path.join(tempfile.mkdtemp(prefix="ore_missing_"), "古いパック.zip")
        with zipfile.ZipFile(pack, "w") as z:
            z.writestr("oreHighlighterProject.json", json.dumps({
                "target_blocks": [dict(EC.DEFAULT_BLOCK_SETTINGS if hasattr(EC, "DEFAULT_BLOCK_SETTINGS") else {},
                                       filename="diamond_ore.png", effect=EC.BLINK),
                                  {"filename": "このバージョンに無い鉱石.png", "effect": EC.BLINK}],
            }))
        from PyQt6.QtWidgets import QMessageBox
        warned = []
        QMessageBox.warning = staticmethod(lambda _p, title, text, *a, **k: warned.append(text))
        self.assertTrue(easy.open_pack_path(pack))
        self.assertTrue(any("パックから消えます" in t for t in warned), warned)

    def test_3_backups_are_kept_per_pack_location(self):
        import pack_history
        easy = self._make_pack("バックアップ")
        for eff in (EC.OUTLINE_RAINBOW, EC.BLINK, EC.OUTLINE_RAINBOW, EC.BLINK, EC.OUTLINE_RAINBOW, EC.BLINK, EC.OUTLINE_RAINBOW):
            easy.effect_buttons[eff].click()
            self.assertEqual(easy.generation_target()[0], "self")
            self.assertTrue(easy.apply_to_block_tab())
            self.assertTrue(easy.run_generate())
        backups = [b for b in pack_history.list_backups() if b[0] == "バックアップ"]
        self.assertEqual(len(backups), pack_history.KEEP_PER_PACK, "直近5個だけ残す")
        self.assertNotIn(os.path.normcase(self.target.resourcepacks_dir),
                         os.path.normcase(os.path.dirname(backups[0][3])), "マイクラの中には置かない")
        # 同じ名前でも、別のマイクラのパックのバックアップとは混ざらない
        other = os.path.join(tempfile.mkdtemp(prefix="ore_other_rp_"), "バックアップ.zip")
        import shutil
        shutil.copyfile(self._zip("バックアップ"), other)
        b = pack_history.make_backup(other)
        pack_history.commit_backup(b)
        self.assertNotEqual(os.path.dirname(b), os.path.dirname(backups[0][3]))

    def test_restore_from_backup(self):
        import pack_history
        easy = self._make_pack("戻すパック", effect=EC.BLINK)
        easy.effect_buttons[EC.OUTLINE_RAINBOW].click()
        easy.on_generate_clicked()  # 点滅 → レインボーに直した（点滅の版がバックアップに残る）
        backups = [b for b in pack_history.list_backups() if b[0] == "戻すパック"]
        self.assertEqual(len(backups), 1)
        easy.start_new_pack(ask=False)
        self.assertTrue(easy.restore_backup(backups[0][3], backups[0][1]))
        self.assertEqual(self.w.block_tab.get_pack_name(), "戻すパック")
        self.assertEqual(easy.chosen_effect(), EC.BLINK)
        self.assertEqual(easy.generation_target()[0], "self", "作ると元のパックがこの内容に戻る")
        self.assertTrue(easy.has_unsaved_content(), "マイクラの中のパックとは、まだ違う内容")
        easy.on_generate_clicked()
        with zipfile.ZipFile(self._zip("戻すパック")) as z:
            project = json.loads(z.read("oreHighlighterProject.json").decode("utf-8"))
        self.assertTrue(all(b["effect"] == EC.BLINK for b in project["target_blocks"]))
        # くわしく設定の「今あるパックを直す」メニューにも「バックアップから戻す」がある
        menu = self.w.build_edit_pack_menu()
        sub = [a.menu() for a in menu.actions() if a.menu() is not None]
        self.assertTrue(sub and any("戻すパック" in a.text() for a in sub[0].actions()))

    def test_4_failed_generation_does_not_count_a_backup(self):
        import pack_history
        easy = self._make_pack("失敗するパック")
        easy.effect_buttons[EC.OUTLINE_RAINBOW].click()
        bt = self.w.block_tab
        orig = bt._write_pack
        bt._write_pack = lambda *a, **k: (_ for _ in ()).throw(PermissionError("マイクラが使用中"))
        try:
            easy.on_generate_clicked()
        finally:
            bt._write_pack = orig
        self.assertEqual([b for b in pack_history.list_backups() if b[0] == "失敗するパック"], [])
        self.assertTrue(os.path.isfile(self._zip("失敗するパック")), "元のパックは残る")

    def test_5_deleted_pack_is_made_as_new(self):
        easy = self._make_pack("消すパック")
        os.remove(self._zip("消すパック"))
        self.assertEqual(easy.generation_target()[0], "new")
        easy.update_name_state()  # 画面を開き直したとき（sync_all）と同じ
        self.assertIn("見つかりません", easy.edit_state_label.text())
        easy.on_generate_clicked()
        self.assertTrue(os.path.isfile(self._zip("消すパック")))

    def test_6_and_15_easy_open_asks_when_unsaved(self):
        from PyQt6.QtWidgets import QMessageBox
        easy = self._make_pack("開くパック")
        easy.start_new_pack(ask=False)
        easy.effect_buttons[EC.OUTLINE_RAINBOW].click()  # 新しいパックで作業中
        asked = self._count_questions(QMessageBox.StandardButton.No)
        easy.edit_radio.click()
        easy.on_pack_chosen(easy.pack_combo.findText("開くパック"))
        self.assertEqual(asked, ["今の内容が消えます"])
        self.assertEqual(easy.pack_mode, E.PACK_NEW, "「いいえ」なら開かない")
        # 描きかけのアイコンがあるときも、かんたんモードの入口で確かめる
        silence_dialogs()
        self.w.gui_icon_tab.confirm_discard_if_dirty = lambda parent=None: False
        self.assertFalse(easy.open_pack_path(self._zip("開くパック")))
        self.assertEqual(easy.pack_mode, E.PACK_NEW)

    def test_7_edit_without_packs_stays_new(self):
        easy = self._ready_easy()
        easy.edit_radio.click()
        self.assertTrue(easy.edit_radio.isChecked())
        self.assertEqual(easy.pack_mode, E.PACK_NEW)
        self.assertIn("まだこのツールで作ったパックがありません", easy.edit_state_label.text())
        self.assertIn("新しいパック", self.w.pack_state_label.text())
        self.assertFalse(easy.generate_btn.isEnabled())
        easy.new_radio.click()
        self.assertTrue(easy.generate_btn.isEnabled())

    def test_8_choices_reach_detail_before_generating(self):
        easy = self._ready_easy()
        easy.effect_buttons[EC.BLINK].click()
        self.assertEqual(self.w.block_tab.target_blocks, [])
        self.w.set_ui_mode(M.UI_MODE_DETAIL)
        self.assertTrue(self.w.block_tab.target_blocks)
        self.assertTrue(all(b["effect"] == EC.BLINK for b in self.w.block_tab.target_blocks))
        # 何も選び直していなければ、切り替えても中身は増やさない
        self.w.set_ui_mode(M.UI_MODE_EASY)
        easy.start_new_pack(ask=False)
        self.w.set_ui_mode(M.UI_MODE_DETAIL)
        self.assertEqual(self.w.block_tab.target_blocks, [])

    def test_9_easy_tells_about_items_and_icons(self):
        self._save_previous_session(generate=True)
        easy = self.w.easy_page
        easy.start_new_pack(ask=False)
        easy.open_pack_path(self._zip("前回のパック"))
        self.assertIn("アイテムの絵1件", easy.edit_state_label.text())

    def test_10_and_11_name_rules(self):
        easy = self._make_pack("名前のパック")
        easy.start_new_pack(ask=False)
        self.w.block_tab.pack_name_edit.setText("名前のパック")
        self.assertTrue(easy.generate_btn.isEnabled())
        self.assertIn("上書きするか別の名前で保存するか聞きます", easy.name_state_label.text())
        # 直しているパックの名前を（くわしく設定の「出力設定」タブで）変えると、新しいパックとして作る
        easy.open_pack_path(self._zip("名前のパック"))
        self.assertIn("直しています", self.w.pack_state_label.text())
        self.w.block_tab.pack_name_edit.setText("名前のパック改")
        self.assertEqual(easy.generation_target()[0], "new")
        self.assertIn("新しいパック「名前のパック改」", self.w.pack_state_label.text())
        self.w.on_generate()
        self.assertTrue(os.path.isfile(self._zip("名前のパック改")))
        self.assertTrue(os.path.isfile(self._zip("名前のパック")))

    def test_12_no_settings_file_or_quit_buttons(self):
        """「設定を保存」「設定を読み込み」「終了」のボタンは無い（v2.4.2〜）。
        パックに設定も画像も入るので使い道がなく、パックの保存と取り違えやすかった。終了はウィンドウの ✕ で同じ。"""
        from PyQt6.QtWidgets import QPushButton
        texts = [b.text() for b in self.w.findChildren(QPushButton)]
        for gone in ("設定を保存", "設定を読み込み", "終了"):
            self.assertNotIn(gone, texts)
        for name in ("on_save_config", "on_load_config", "load_settings_file"):
            self.assertFalse(hasattr(self.w, name), name)
        self.assertIn("⛏ リソースパックを生成", texts)

    def test_detail_open_from_elsewhere_goes_to_chosen_minecraft(self):
        """くわしく設定でほかの場所のパックを開いても、かんたんモードと同じく選んだマイクラに入れる
        （元の場所のパックは上書きしない）。"""
        import shutil
        self._make_pack("よそから")
        elsewhere = tempfile.mkdtemp(prefix="ore_detail_elsewhere_")
        other_zip = os.path.join(elsewhere, "もらったパック.zip")
        shutil.copyfile(self._zip("よそから"), other_zip)
        before = os.path.getmtime(other_zip)
        self.w.set_ui_mode(M.UI_MODE_DETAIL)
        self.w.on_new_pack_clicked()
        from PyQt6.QtWidgets import QFileDialog
        orig = QFileDialog.getOpenFileName
        QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (other_zip, ""))
        try:
            self.w.block_tab.on_import_project_zip()
        finally:
            QFileDialog.getOpenFileName = orig
        bt = self.w.block_tab
        self.assertEqual(os.path.normcase(bt.output_dir), os.path.normcase(self.target.resourcepacks_dir))
        self.assertEqual(bt.get_pack_name(), "もらったパック")
        self.assertIn("新しいパック「もらったパック」として入れます", self.w.pack_state_label.text())
        self.w.on_generate()
        self.assertTrue(os.path.isfile(self._zip("もらったパック")))
        self.assertEqual(os.path.getmtime(other_zip), before, "元の場所のパックはそのまま")

    def test_detail_open_inside_minecraft_edits_in_place(self):
        self._make_pack("マイクラの中")
        self.w.set_ui_mode(M.UI_MODE_DETAIL)
        self.w.on_new_pack_clicked()
        from PyQt6.QtWidgets import QFileDialog
        orig = QFileDialog.getOpenFileName
        QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (self._zip("マイクラの中"), ""))
        try:
            self.w.block_tab.on_import_project_zip()
        finally:
            QFileDialog.getOpenFileName = orig
        self.assertEqual(self.w.easy_page.generation_target()[0], "self")
        self.assertIn("直しています", self.w.pack_state_label.text())

    def test_orphan_backups_are_kept_30_days_then_pruned(self):
        import datetime
        import pack_history
        easy = self._make_pack("消すパック2")
        easy.effect_buttons[EC.OUTLINE_RAINBOW].click()
        easy.on_generate_clicked()
        self._make_pack("残すパック")
        self.w.easy_page.effect_buttons[EC.OUTLINE_RAINBOW].click()
        self.w.easy_page.on_generate_clicked()
        os.remove(self._zip("消すパック2"))
        names = lambda: sorted({b[0] for b in pack_history.list_backups()})
        self.assertEqual(names(), ["残すパック", "消すパック2"])
        # 元のパックが消えても、すぐには片付けない（「元のパックは消えています」と出して戻せる）
        self.assertEqual(pack_history.prune_orphans(), 0)
        menu = self.w.build_edit_pack_menu()
        sub = [a.menu() for a in menu.actions() if a.menu() is not None][0]
        self.assertTrue(any("消すパック2" in a.text() and "消えています" in a.text() for a in sub.actions()))
        # 消したパックを戻せる
        b = next(b for b in pack_history.list_backups() if b[0] == "消すパック2")
        self.assertTrue(self.w.easy_page.restore_backup(b[3], b[1]))
        self.assertEqual(self.w.easy_page.generation_target()[0], "new")
        # 30日たったら片付ける（元のパックがあるものは残す）
        later = datetime.datetime.now() + datetime.timedelta(days=pack_history.ORPHAN_KEEP_DAYS + 1)
        self.assertEqual(pack_history.prune_orphans(now=later), 1)
        self.assertEqual(names(), ["残すパック"])

    def test_restore_when_minecraft_folder_is_gone(self):
        import pack_history
        import shutil
        gone_dir = tempfile.mkdtemp(prefix="ore_gone_rp_")
        pack = os.path.join(gone_dir, "消えたマイクラのパック.zip")
        shutil.copyfile(self._make_pack("写し元") and self._zip("写し元"), pack)
        backup = pack_history.make_backup(pack)
        pack_history.commit_backup(backup)
        shutil.rmtree(gone_dir)
        easy = self.w.easy_page
        self.assertTrue(easy.restore_backup(backup, pack))
        self.assertEqual(easy.pack_mode, E.PACK_NEW, "元の場所が無いので、新しいパックとして作る")
        self.assertEqual(os.path.normcase(self.w.block_tab.output_dir), os.path.normcase(self.target.resourcepacks_dir))

    def test_14_detail_open_replaces_and_asks_once(self):
        from PyQt6.QtWidgets import QMessageBox
        self._make_pack("入れ替えるパック")
        self.w.set_ui_mode(M.UI_MODE_DETAIL)
        self.w.on_new_pack_clicked()
        self.w.item_tab.deserialize(self._item_settings(self.w))
        asked = self._count_questions(QMessageBox.StandardButton.Yes)
        self.w.block_tab.open_pack(self._zip("入れ替えるパック"))
        self.assertEqual(asked, ["今の内容が消えます"])
        self.assertEqual(self.w.item_tab.get_filled_count(), 0, "足し合わせない")
        self.assertEqual(self.w.easy_page.pack_mode, E.PACK_EDIT)


class TestEasyModeOtherEffects(unittest.TestCase):
    """v2.1.12〜: ほかの光り方の見本と「くわしく設定で選ぶ →」、「今の光り方のまま」。"""

    def setUp(self):
        silence_dialogs()
        self.tmp = tempfile.mkdtemp(prefix="ore_easy_fx_")
        self.target = _fake_target(self.tmp)
        self.w = make_window()
        self.bt = self.w.block_tab
        self.bt.find_minecraft_targets = lambda: [self.target]
        self.w._find_minecraft_on_startup()
        self.easy = self.w.easy_page
        self.w.set_ui_mode(M.UI_MODE_EASY)
        self.easy.on_mc_chosen(0)

    def _keep(self):
        return self.easy.effect_buttons[E.KEEP_EFFECT]

    def test_choices_stay_three_and_others_are_samples_only(self):
        selectable = [k for k in self.easy.effect_buttons if k != E.KEEP_EFFECT]
        self.assertEqual(selectable, [k for k, _n, _d in E.EFFECT_CHOICES])
        self.assertEqual(set(self.easy.other_effect_labels), {k for k, _n in E.OTHER_EFFECTS})
        for key, label in self.easy.other_effect_labels.items():
            self.assertNotIn(key, self.easy.effect_buttons, "見本の光り方は選べない")
            self.assertGreater(len(self.easy._frames[key]), 1, key)
            self.assertFalse(label.pixmap().isNull(), key)
        # 選べる3つ＋見本の3つで、6種類の光り方が全部見える
        shown = set(E.CHOICE_KEYS) | set(self.easy.other_effect_labels)
        self.assertEqual(shown, set(EC.LEGACY_BLOCK_EFFECT_KEYS))

    def test_keep_is_hidden_normally(self):
        self.assertTrue(self._keep().isHidden())
        self.assertEqual(self.easy.chosen_effect(), EC.RAINBOW_OUTLINE)

    def test_open_detail_effects_goes_to_block_tab_with_chosen_ores(self):
        self.easy.on_open_detail_effects()
        self.assertEqual(self.w.ui_mode, M.UI_MODE_DETAIL)
        self.assertIs(self.w.tabs.currentWidget(), self.bt)
        names = {b["filename"] for b in self.bt.target_blocks}
        self.assertIn("diamond_ore.png", names, "かんたんモードで選んだ鉱石が書き込まれている")
        self.assertEqual(self.bt.target_list.currentRow(), 0, "すぐ光り方を変えられるよう最初の鉱石を選ぶ")

    def test_open_detail_effects_before_choosing_minecraft(self):
        w = make_window()
        w.set_ui_mode(M.UI_MODE_EASY)
        w.easy_page.on_open_detail_effects()
        self.assertEqual(w.ui_mode, M.UI_MODE_DETAIL)
        self.assertIs(w.tabs.currentWidget(), w.block_tab)
        self.assertEqual(w.block_tab.target_blocks, [])

    def _generate_as_is_keeps(self, expected):
        """緑のボタンで作っても、くわしく設定の中身のまま（かんたんモードの選択で書き換えない）。"""
        self.easy.on_generate_clicked()
        zips = [f for f in os.listdir(self.target.resourcepacks_dir) if f.endswith(".zip")]
        with zipfile.ZipFile(os.path.join(self.target.resourcepacks_dir, zips[0])) as z:
            project = json.loads(z.read("oreHighlighterProject.json").decode("utf-8"))
        self.assertEqual({b["filename"]: (b["effect"], b["frame_count"]) for b in project["target_blocks"]}, expected)

    def _assert_locked(self, reason):
        self.assertTrue(self.easy.is_choice_locked())
        self.assertIn(reason, self.easy.lock_label.text())
        self.assertFalse(self.easy.lock_label.isHidden())
        self.assertFalse(self.easy.ore_checks[0].isEnabled())
        self.assertFalse(self.easy.effect_buttons[EC.BLINK].isEnabled())
        self.assertTrue(self.easy.generate_btn.isEnabled(), "緑のボタンは押せる")

    def test_other_effect_locks_choices_and_is_kept(self):
        """くわしく設定で「レインボー」にした鉱石は、かんたんモードでは選び直せず、作っても変わらない（v2.1.15〜）。"""
        self.assertTrue(self.easy.apply_to_block_tab())
        for b in self.bt.target_blocks:
            b["effect"] = EC.RAINBOW
            b["frame_count"] = 8
        self.easy.sync_choices()
        self.assertFalse(self._keep().isHidden())
        self.assertTrue(self._keep().isChecked())
        self.assertIn("レインボー", self._keep().text())
        self._assert_locked("レインボー")
        self._generate_as_is_keeps({b["filename"]: (EC.RAINBOW, 8) for b in self.bt.target_blocks})

    def test_mixed_effects_lock_choices_and_are_kept(self):
        self.assertTrue(self.easy.apply_to_block_tab())
        expected = {}
        for b in self.bt.target_blocks:
            b["effect"] = EC.BLINK if b["filename"] == "iron_ore.png" else EC.RAINBOW_OUTLINE
            expected[b["filename"]] = (b["effect"], b["frame_count"])
        self.easy.sync_choices()
        self.assertTrue(self._keep().isChecked())
        self.assertIn("鉱石ごと", self._keep().text())
        self._assert_locked("鉱石ごとに光り方がちがう")
        self._generate_as_is_keeps(expected)

    def test_half_group_is_shown_partial_and_locked(self):
        """ダイヤの片方だけを（くわしく設定で）外したとき、チェックは「一部だけ」になり、作っても足し戻さない。"""
        self.assertTrue(self.easy.apply_to_block_tab())
        self.bt.target_blocks = [b for b in self.bt.target_blocks if b["filename"] != "deepslate_diamond_ore.png"]
        expected = {b["filename"]: (b["effect"], b["frame_count"]) for b in self.bt.target_blocks}
        self.easy.sync_choices()
        from PyQt6.QtCore import Qt
        self.assertEqual(self.easy.ore_checks[0].checkState(), Qt.CheckState.PartiallyChecked)
        self._assert_locked("ダイヤモンド")
        self._generate_as_is_keeps(expected)

    def test_tuned_settings_lock_choices(self):
        self.assertTrue(self.easy.apply_to_block_tab())
        self.bt.target_blocks[0]["frame_count"] = 3
        self.easy.sync_choices()
        self._assert_locked("細かい設定")

    def test_items_only_pack_does_not_get_default_ores(self):
        """鉱石を全部外した（アイテムだけの）中身では、おすすめの鉱石にチェックを入れて見せず、作っても足さない。"""
        self.w.item_tab.deserialize({
            "target_items": [{"filename": "diamond_pickaxe.png",
                              "path": os.path.join(self.w.item_tab.items_dir, "diamond_pickaxe.png")}],
            "item_configs": {"diamond_pickaxe.png": dict(EC.DEFAULT_ITEM_SETTINGS, effect=EC.RAINBOW)}})
        self.easy.sync_choices()
        self.assertEqual(self.easy.chosen_ore_names(), [])
        self._assert_locked("鉱石が入っていない")
        self._generate_as_is_keeps({})

    def test_new_pack_unlocks(self):
        self.assertTrue(self.easy.apply_to_block_tab())
        self.bt.target_blocks[0]["effect"] = EC.RAINBOW
        self.easy.sync_choices()
        self.assertTrue(self.easy.is_choice_locked())
        self.easy.start_new_pack(ask=False)
        self.assertFalse(self.easy.is_choice_locked())
        self.assertTrue(self.easy.ore_checks[0].isEnabled())
        self.assertTrue(self.easy.lock_label.isHidden())

    def test_choice_effect_does_not_show_keep(self):
        self.easy.effect_buttons[EC.OUTLINE_RAINBOW].setChecked(True)
        self.assertTrue(self.easy.apply_to_block_tab())
        self.easy.sync_choices()
        self.assertTrue(self._keep().isHidden())
        self.assertEqual(self.easy.chosen_effect(), EC.OUTLINE_RAINBOW)

    def test_new_pack_hides_keep(self):
        self.assertTrue(self.easy.apply_to_block_tab())
        for b in self.bt.target_blocks:
            b["effect"] = EC.RAINBOW
        self.easy.sync_choices()
        self.easy.apply_defaults()
        self.assertTrue(self._keep().isHidden())
        self.assertEqual(self.easy.chosen_effect(), EC.RAINBOW_OUTLINE)


if __name__ == "__main__":
    get_app()
    unittest.main()
