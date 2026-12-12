"""
2点の修正のテスト:

1. 既存のOreHighlighterプロジェクト（フォルダ／zip）を開いたとき、次回の
   「リソースパックを生成」がその場所を上書きするよう、出力先・パック名を
   自動で引き継ぐこと。
2. 「リソースパックを生成」時、出力先に同名のパックが既にある場合は
   Windowsのファイル置き換え確認と同じ考え方で上書き可否を確認すること。
   確認せず黙って上書きしていたのが元の問題。
"""

import os
import tempfile
import unittest
import zipfile

from helpers import make_ready_window, make_window, silence_dialogs  # noqa: F401
import effect_catalog as EC
from PyQt6.QtWidgets import QMessageBox


class TestProjectOpenInheritsOutputDir(unittest.TestCase):
    def setUp(self):
        silence_dialogs()
        self.window, self.bt, self.tmp, self.block_dir, self.out = make_ready_window("TestPack")
        self.window.on_generate()
        self.zip_path = os.path.join(self.out, "TestPack.zip")
        self.assertTrue(os.path.isfile(self.zip_path))

    def test_opening_extracted_folder_sets_output_dir_to_parent_and_pack_name_to_folder(self):
        pack_folder = os.path.join(self.tmp, "SomeExtractedPack")
        os.makedirs(pack_folder)
        with zipfile.ZipFile(self.zip_path) as z:
            z.extractall(pack_folder)

        other = make_window()
        other.block_tab.load_textures_folder(self.block_dir)
        other.block_tab._start_project_import(pack_folder, origin_kind="folder", origin_path=pack_folder)

        self.assertEqual(other.block_tab.output_dir, self.tmp)
        self.assertEqual(other.block_tab.pack_name_edit.text(), "SomeExtractedPack")
        self.assertEqual(other.block_tab.output_dir_label.text(), self.tmp)

    def test_opening_zip_sets_output_dir_to_zips_folder_and_pack_name_to_zip_filename(self):
        extract_dir = tempfile.mkdtemp(prefix="ore_test_zip_extract_")
        with zipfile.ZipFile(self.zip_path) as z:
            z.extractall(extract_dir)

        other = make_window()
        other.block_tab.load_textures_folder(self.block_dir)
        # on_import_project_zip() が展開後にやるのと同じ呼び方
        # （展開先の一時フォルダではなく、元のzip自体の場所を引き継ぎ元にする）
        other.block_tab._start_project_import(extract_dir, origin_kind="zip", origin_path=self.zip_path)

        self.assertEqual(other.block_tab.output_dir, self.out)
        self.assertEqual(other.block_tab.pack_name_edit.text(), "TestPack")

    def test_opening_with_existing_targets_still_switches_output_dir(self):
        """
        「開く」＝そのプロジェクトを続けて編集したい、という意図のはずなので、
        既に何か対象がある状態で読み込んでも出力先は切り替わること。
        """
        pack_folder = os.path.join(self.tmp, "OtherPack")
        os.makedirs(pack_folder)
        with zipfile.ZipFile(self.zip_path) as z:
            z.extractall(pack_folder)

        other = make_window()
        other.block_tab.load_textures_folder(self.block_dir)
        other.block_tab.output_dir = "/some/unrelated/old/output"
        other.block_tab.pack_name_edit.setText("OldName")
        other.block_tab.browse_list.selectAll()
        other.block_tab.on_add_to_targets()  # 既存の対象がある状態を作る

        other.block_tab._start_project_import(pack_folder, origin_kind="folder", origin_path=pack_folder)

        self.assertEqual(other.block_tab.output_dir, self.tmp)
        self.assertEqual(other.block_tab.pack_name_edit.text(), "OtherPack")


class TestGuiIconTabFollowsOpenedProject(unittest.TestCase):
    """
    GUIアイコンタブの「フォルダから読み込む/zipから読み込む」の初期位置が、
    直近で開いたOreHighlighterプロジェクトの場所に揃うことの確認。
    """

    def setUp(self):
        silence_dialogs()
        self.window, self.bt, self.tmp, self.block_dir, self.out = make_ready_window("TestPack")
        self.window.on_generate()
        self.zip_path = os.path.join(self.out, "TestPack.zip")

    def test_before_opening_any_project_falls_back_to_vanilla_source_hint(self):
        hint = self.window.gui_icon_tab._get_start_dir_hint()
        self.assertEqual(hint, self.bt.get_source_dir_hint())

    def test_after_opening_project_folder_gui_tab_hint_points_there(self):
        pack_folder = os.path.join(self.tmp, "SomeExtractedPack")
        os.makedirs(pack_folder)
        with zipfile.ZipFile(self.zip_path) as z:
            z.extractall(pack_folder)

        self.bt._start_project_import(pack_folder, origin_kind="folder", origin_path=pack_folder)

        self.assertEqual(self.window.gui_icon_tab._get_start_dir_hint(), pack_folder)

    def test_after_opening_project_zip_gui_tab_hint_points_to_zips_folder(self):
        extract_dir = tempfile.mkdtemp(prefix="ore_test_zip_extract_")
        with zipfile.ZipFile(self.zip_path) as z:
            z.extractall(extract_dir)

        self.bt._start_project_import(extract_dir, origin_kind="zip", origin_path=self.zip_path)

        self.assertEqual(self.window.gui_icon_tab._get_start_dir_hint(), self.out)


class TestGenerateOverwriteConfirmation(unittest.TestCase):
    def setUp(self):
        self.criticals = silence_dialogs()
        self.window, self.bt, self.tmp, self.block_dir, self.out = make_ready_window("TestPack")
        self.zip_path = os.path.join(self.out, "TestPack.zip")

    def _patch_question(self, answer):
        calls = []

        def fake_question(_self_or_parent, title, text, *a, **k):
            calls.append(title)
            return answer

        QMessageBox.question = staticmethod(fake_question)
        return calls

    def test_first_generation_does_not_ask_to_overwrite(self):
        calls = self._patch_question(QMessageBox.StandardButton.Yes)
        self.window.on_generate()
        self.assertTrue(os.path.isfile(self.zip_path))
        self.assertNotIn("上書きの確認", calls, "既存パックが無いのに確認が出た")

    def _new_pack_with_same_name(self):
        """「新しいパックを作る」で、もうあるパックと同じ名前を付けて作り始めた状態にする。"""
        names = [b["filename"] for b in self.bt.target_blocks]
        self.window.easy_page.start_new_pack(ask=False)
        self.bt.pack_name_edit.setText("TestPack")
        self.bt._add_targets(names)
        # 内容を変え、2回目の生成で中身が変わることを検出できるようにする
        self.bt.target_list.setCurrentRow(0)
        self.bt.effect_panel.set_effect_key(EC.BLINK)

    def test_regenerating_the_same_pack_does_not_ask(self):
        """作ったパックを直して作り直すときは、上書きの確認を出さない（かんたんモードと同じ。v2.1.15〜）。"""
        silence_dialogs()
        self.window.on_generate()
        self.bt.target_list.setCurrentRow(0)
        self.bt.effect_panel.set_effect_key(EC.BLINK)
        calls = self._patch_question(QMessageBox.StandardButton.No)
        self.window.on_generate()
        self.assertNotIn("上書きの確認", calls)

    def test_new_pack_with_existing_name_is_refused(self):
        """新しく作るときは、同じ名前のパックがもうあれば作らない（別名だけ。v2.1.15〜）。"""
        silence_dialogs()  # 1回目は普通に生成させる
        self.window.on_generate()
        self.assertTrue(os.path.isfile(self.zip_path))
        old_mtime = os.path.getmtime(self.zip_path)
        old_size = os.path.getsize(self.zip_path)

        self._new_pack_with_same_name()
        self.assertEqual(self.window.easy_page.generation_target()[0], "taken")
        self.assertIn("作れません", self.window.pack_state_label.text())
        warnings = []
        QMessageBox.warning = staticmethod(lambda _p, title, text, *a, **k: warnings.append(title))
        self.assertFalse(self.window.easy_page.run_generate())

        self.assertEqual(warnings, ["この名前では作れません"])
        self.assertEqual(os.path.getmtime(self.zip_path), old_mtime, "同じ名前の別のパックを上書きしている")
        self.assertEqual(os.path.getsize(self.zip_path), old_size)

        # 名前を変えれば作れる
        self.bt.pack_name_edit.setText("TestPack別名")
        self.assertEqual(self.window.easy_page.generation_target()[0], "new")
        self.assertTrue(self.window.easy_page.run_generate())
        self.assertTrue(os.path.isfile(os.path.join(self.out, "TestPack別名.zip")))


if __name__ == "__main__":
    unittest.main()
