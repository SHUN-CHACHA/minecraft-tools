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
        self.bt.pack_name_edit.setText("OreHighlighter")
        self.easy.on_generate_clicked()
        self.bt._add_targets(["stone.png"])
        self.easy.ore_checks[0].setChecked(False)
        self.easy.new_radio.click()  # 確認は silence_dialogs で「はい」
        self.assertEqual(self.easy.pack_mode, E.PACK_NEW)
        self.assertEqual(self.bt.target_blocks, [])
        self.assertTrue(self.easy.ore_checks[0].isChecked())  # おすすめに戻る
        self.assertEqual(self.bt.get_pack_name(), "OreHighlighter2")
        self.easy.on_generate_clicked()
        self.assertTrue(os.path.isfile(self._zip_of("OreHighlighter")))
        self.assertTrue(os.path.isfile(self._zip_of("OreHighlighter2")))

    def test_start_new_pack_can_be_cancelled(self):
        from PyQt6.QtWidgets import QMessageBox
        self._choose_minecraft()
        self.bt.pack_name_edit.setText("残す")
        self.easy.on_generate_clicked()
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

    def test_startup_shows_edit_when_pack_exists(self):
        self._choose_minecraft()
        self.bt.pack_name_edit.setText("前回のパック")
        self.easy.on_generate_clicked()
        self.easy._opened_pack_path = None
        self.easy.sync_minecraft()
        self.assertEqual(self.easy.pack_mode, E.PACK_EDIT)
        # 前回の続きはパックの中身と同じとは限らないので、作り直す前に確認する
        self.assertFalse(self.easy._editing_in_place())
        self.assertIn("前回の続き", self.easy.edit_state_label.text())
        self.bt.pack_name_edit.setText("まだ無い名前")
        self.easy.sync_minecraft()
        self.assertEqual(self.easy.pack_mode, E.PACK_NEW)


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

    def test_other_effect_is_kept_when_reopened(self):
        """くわしく設定で「レインボー」にした鉱石は、かんたんモードで作り直しても変わらない。"""
        self.assertTrue(self.easy.apply_to_block_tab())
        for b in self.bt.target_blocks:
            b["effect"] = EC.RAINBOW
            b["frame_count"] = 8
        self.easy.sync_choices()
        self.assertFalse(self._keep().isHidden())
        self.assertTrue(self._keep().isChecked())
        self.assertIn("レインボー", self._keep().text())
        coal = next(cb for cb in self.easy.ore_checks if "coal_ore" in cb.ore_names)
        coal.setChecked(True)  # 鉱石を足す
        self.assertTrue(self.easy.apply_to_block_tab())
        by_name = {b["filename"]: b for b in self.bt.target_blocks}
        self.assertIn("coal_ore.png", by_name)
        for b in by_name.values():
            self.assertEqual(b["effect"], EC.RAINBOW, b["filename"])
            self.assertEqual(b["frame_count"], 8, "細かい設定も変わらない・足した鉱石にも写る")

    def test_mixed_effects_are_kept_per_ore(self):
        self.assertTrue(self.easy.apply_to_block_tab())
        effects = {}
        for b in self.bt.target_blocks:
            b["effect"] = EC.BLINK if b["filename"] == "iron_ore.png" else EC.RAINBOW_GRADIENT
            effects[b["filename"]] = b["effect"]
        self.easy.sync_choices()
        self.assertTrue(self._keep().isChecked())
        self.assertIn("鉱石ごと", self._keep().text())
        self.assertTrue(self.easy.apply_to_block_tab())
        self.assertEqual({b["filename"]: b["effect"] for b in self.bt.target_blocks}, effects)

    def test_can_still_change_from_keep(self):
        self.assertTrue(self.easy.apply_to_block_tab())
        for b in self.bt.target_blocks:
            b["effect"] = EC.RAINBOW
        self.easy.sync_choices()
        self.easy.effect_buttons[EC.BLINK].setChecked(True)
        self.assertTrue(self.easy.apply_to_block_tab())
        self.assertTrue(all(b["effect"] == EC.BLINK for b in self.bt.target_blocks))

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
