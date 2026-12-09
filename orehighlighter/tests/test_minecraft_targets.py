# -*- coding: utf-8 -*-
"""「使うマイクラを選ぶ」（v2.1.7〜）のテスト。

- minecraft_targets: このPCの Prism インスタンス・公式ランチャーを1つの一覧にする
- 画面: 1つ選ぶだけで、読み込み元（jar）と出力先（resourcepacks）が両方決まる
"""
import json
import os
import shutil
import tempfile
import unittest
import zipfile

from helpers import (  # noqa: F401
    get_app, make_window, make_texture_folder, silence_dialogs, silence_exec,
)
import minecraft_targets as MT
from texture_effects import create_placeholder_ore_texture


def _make_client_jar(path):
    """ブロックテクスチャを1枚だけ含む、最小の「マイクラ本体jar」を作る。"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_png = path + ".png"
    create_placeholder_ore_texture().save(tmp_png)
    with zipfile.ZipFile(path, "w") as z:
        z.write(tmp_png, "assets/minecraft/textures/block/diamond_ore.png")
        z.write(tmp_png, "assets/minecraft/textures/item/diamond_pickaxe.png")
    os.remove(tmp_png)


def _make_prism(root, folder, name, version, with_jar=True):
    inst = os.path.join(root, "instances", folder)
    os.makedirs(os.path.join(inst, "minecraft"))
    with open(os.path.join(inst, "instance.cfg"), "w", encoding="utf-8") as f:
        f.write(f"[General]\nname={name}\niconKey=default\n")
    with open(os.path.join(inst, "mmc-pack.json"), "w", encoding="utf-8") as f:
        json.dump({"components": [
            {"uid": "org.lwjgl3", "version": "3.4.3"},
            {"uid": "net.minecraft", "version": version},
            {"uid": "net.fabricmc.fabric-loader", "version": "0.20.1"},
        ]}, f)
    if with_jar:
        _make_client_jar(os.path.join(root, "libraries", "com", "mojang", "minecraft",
                                      version, f"minecraft-{version}-client.jar"))
    return os.path.join(inst, "minecraft")


class TestFindMinecraftTargets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ore_mc_targets_")
        self.prism = os.path.join(self.tmp, "PrismLauncher")
        self.appdata = os.path.join(self.tmp, "AppData")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _find(self):
        return MT.find_minecraft_targets(appdata=self.appdata, prism_roots=[self.prism])

    def test_prism_instance_name_version_and_jar(self):
        mc = _make_prism(self.prism, "まいまい鯖　26.3(1)", "まいまい鯖　26.3", "26.3")
        [t] = self._find()
        self.assertEqual(t.kind, "prism")
        self.assertEqual(t.name, "まいまい鯖　26.3", "フォルダ名ではなく instance.cfg の名前を使う")
        self.assertEqual(t.version, "26.3")
        self.assertTrue(t.jar_path.endswith("minecraft-26.3-client.jar"))
        self.assertEqual(t.resourcepacks_dir, os.path.join(mc, "resourcepacks"))
        self.assertIn("Prism Launcher・26.3", t.label)

    def test_prism_instance_without_downloaded_jar_is_still_listed(self):
        _make_prism(self.prism, "New", "New", "26.4", with_jar=False)
        [t] = self._find()
        self.assertIsNone(t.jar_path)
        self.assertIn("未ダウンロード", t.label)

    def test_official_launcher_lists_only_release_versions_newest_first(self):
        versions = os.path.join(self.appdata, ".minecraft", "versions")
        for v in ("1.20.1", "26.3", "26.2", "fabric-loader-0.16.5-1.21.1", "26.4-snapshot-7"):
            _make_client_jar(os.path.join(versions, v, f"{v}.jar"))
        targets = self._find()
        self.assertEqual([t.version for t in targets], ["26.3", "26.2", "1.20.1"])
        self.assertTrue(all(t.kind == "official" for t in targets))
        self.assertEqual(targets[0].resourcepacks_dir,
                         os.path.join(self.appdata, ".minecraft", "resourcepacks"))

    def test_prism_comes_first_sorted_by_newest_version(self):
        _make_prism(self.prism, "a", "古い鯖", "1.20.1")
        _make_prism(self.prism, "b", "新しい鯖", "26.4")
        _make_client_jar(os.path.join(self.appdata, ".minecraft", "versions", "26.3", "26.3.jar"))
        self.assertEqual([t.name for t in self._find()], ["新しい鯖", "古い鯖", "公式ランチャー"])

    def test_nothing_installed_returns_empty_list(self):
        self.assertEqual(self._find(), [])

    def test_version_sort_key_handles_multi_digit(self):
        self.assertGreater(MT.version_sort_key("26.10"), MT.version_sort_key("26.9"))
        self.assertGreater(MT.version_sort_key("26.1.2"), MT.version_sort_key("26.1"))


class TestChooseMinecraftOnScreen(unittest.TestCase):
    def setUp(self):
        silence_dialogs()
        self.tmp = tempfile.mkdtemp(prefix="ore_mc_screen_")
        prism = os.path.join(self.tmp, "PrismLauncher")
        appdata = os.path.join(self.tmp, "AppData")
        self.mc_263 = _make_prism(prism, "s263", "まいまい鯖　26.3", "26.3")
        self.mc_264 = _make_prism(prism, "s264", "まいまい鯖　26.4", "26.4", with_jar=False)
        _make_client_jar(os.path.join(appdata, ".minecraft", "versions", "26.3", "26.3.jar"))
        _make_client_jar(os.path.join(appdata, ".minecraft", "versions", "26.2", "26.2.jar"))
        self.official_rp = os.path.join(appdata, ".minecraft", "resourcepacks")

        self.window = make_window()
        self.bt = self.window.block_tab
        self.bt.find_minecraft_targets = lambda: MT.find_minecraft_targets(
            appdata=appdata, prism_roots=[prism])
        self.bt._synced_output_pack_root = "確認済み扱い"
        self.bt.refresh_minecraft_targets()

    def tearDown(self):
        self.window.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _index_of(self, name, version):
        return next(i for i, t in enumerate(self.bt._mc_targets)
                    if t.name == name and t.version == version)

    def test_both_lists_are_filled(self):
        self.assertEqual(self.bt.mc_target_combo.count(), 4)  # Prism 2 + 公式 2
        # 出力先は resourcepacks 単位なので、公式ランチャーは1つにまとまる
        self.assertEqual(self.bt.output_target_combo.count(), 3)
        self.assertIn("全バージョン共通", self.bt.output_target_combo.itemText(2))

    def test_choosing_once_sets_source_and_output(self):
        self.bt.on_mc_target_chosen(self._index_of("まいまい鯖　26.3", "26.3"))
        self.assertTrue(self.bt.textures_dir and os.path.isdir(self.bt.textures_dir),
                        "そのバージョンのjarからテクスチャを読み込んでいる")
        self.assertEqual(self.bt.output_dir, os.path.join(self.mc_263, "resourcepacks"))
        self.assertTrue(os.path.isdir(self.bt.output_dir), "resourcepacks が無ければ作る")
        self.assertIn("まいまい鯖　26.3", self.bt.output_dest_label.text())
        self.assertEqual(self.bt.output_target_combo.currentText(), "まいまい鯖　26.3（Prism Launcher）")

    def test_instance_without_jar_still_sets_output_and_explains(self):
        self.bt.on_mc_target_chosen(self._index_of("まいまい鯖　26.4", "26.4"))
        self.assertIsNone(self.bt.textures_dir)
        self.assertEqual(self.bt.output_dir, os.path.join(self.mc_264, "resourcepacks"))
        self.assertIn("一度起動", self.bt.mc_target_info_label.text())

    def test_official_launcher_output_is_shared_resourcepacks(self):
        self.bt.on_mc_target_chosen(self._index_of("公式ランチャー", "26.2"))
        self.assertEqual(self.bt.output_dir, self.official_rp)
        self.assertIn("公式ランチャー", self.bt.output_dest_label.text())

    def test_output_can_be_changed_separately(self):
        """読み込みは 26.3 のまま、入れ先だけ別のマイクラにできる。"""
        self.bt.on_mc_target_chosen(self._index_of("まいまい鯖　26.3", "26.3"))
        source = self.bt.textures_dir
        self.bt.on_output_target_chosen(2)  # 公式ランチャー
        self.assertEqual(self.bt.output_dir, self.official_rp)
        self.assertEqual(self.bt.textures_dir, source)

    def test_manual_folder_shows_as_custom(self):
        other = os.path.join(self.tmp, "どこか")
        os.makedirs(other)
        self.bt.output_dir = other
        self.bt._update_output_dest()
        self.assertIn("指定したフォルダ", self.bt.output_dest_label.text())
        self.assertEqual(self.bt.output_target_combo.currentIndex(), -1)

    def test_choice_is_remembered_in_config(self):
        self.bt.on_mc_target_chosen(self._index_of("まいまい鯖　26.3", "26.3"))
        cfg = self.bt.serialize()
        other = make_window()
        try:
            other.block_tab.find_minecraft_targets = self.bt.find_minecraft_targets
            other.block_tab.deserialize(cfg)
            other.block_tab.refresh_minecraft_targets()
            self.assertEqual(other.block_tab.mc_target_combo.currentText(),
                             self.bt.mc_target_combo.currentText())
            self.assertIn("まいまい鯖　26.3", other.block_tab.output_dest_label.text())
        finally:
            other.close()

    def test_finder_error_does_not_break_the_screen(self):
        def boom():
            raise OSError("見られないドライブ")
        self.bt.find_minecraft_targets = boom
        self.bt.refresh_minecraft_targets()
        self.assertEqual(self.bt.mc_target_combo.count(), 0)
        self.assertIn("見つかりませんでした", self.bt.mc_target_combo.placeholderText())

    def test_generate_done_names_the_destination(self):
        self.bt.on_mc_target_chosen(self._index_of("まいまい鯖　26.3", "26.3"))
        self.assertEqual(self.bt.output_destination_name(), "まいまい鯖　26.3")
        self.bt.browse_list.selectAll()
        self.bt.on_add_to_targets()
        self.bt.on_generate()  # 完了の案内（exec）はテストでは OK を押したことになる
        self.assertTrue(os.path.exists(os.path.join(self.bt.output_dir, "OreHighlighter.zip")))


if __name__ == "__main__":
    unittest.main()
