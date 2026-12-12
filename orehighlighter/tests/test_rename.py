"""
名前を OreHighlighter から Prism Ore に変えたこと（v2.3.1〜）のテスト。

Copyright (c) 2026 旬茶
Licensed under the MIT License.
"""
import json
import os
import tempfile
import unittest

from helpers import make_window, SOURCE_ROOT  # noqa: F401  (先に import)

import app_paths
import main as M


class TestUserDataMigration(unittest.TestCase):
    def _dirs(self):
        root = tempfile.mkdtemp(prefix="ore_rename_")
        return os.path.join(root, "PrismOre"), os.path.join(root, "OreHighlighter")

    def test_old_folder_is_copied_once_and_kept(self):
        new, old = self._dirs()
        os.makedirs(os.path.join(old, "backups", "pack_1234abcd"))
        os.makedirs(os.path.join(old, "lang"))
        with open(os.path.join(old, "config.json"), "w", encoding="utf-8") as f:
            json.dump({"pack_name": "MyPack"}, f)
        with open(os.path.join(old, "lang", "ko_kr.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        self.assertTrue(app_paths.migrate_legacy_user_data(new, old))
        with open(os.path.join(new, "config.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["pack_name"], "MyPack")
        self.assertTrue(os.path.isdir(os.path.join(new, "backups", "pack_1234abcd")))
        self.assertTrue(os.path.isfile(os.path.join(new, "lang", "ko_kr.json")))
        self.assertTrue(os.path.isfile(os.path.join(old, "config.json")), "古いフォルダは消さない")
        # 2回目からは何もしない（新しいフォルダの内容を古いもので上書きしない）
        with open(os.path.join(new, "config.json"), "w", encoding="utf-8") as f:
            json.dump({"pack_name": "Changed"}, f)
        self.assertFalse(app_paths.migrate_legacy_user_data(new, old))
        with open(os.path.join(new, "config.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["pack_name"], "Changed")

    def test_nothing_to_copy(self):
        new, old = self._dirs()
        self.assertFalse(app_paths.migrate_legacy_user_data(new, old))
        self.assertFalse(os.path.exists(new))

    def test_user_data_folder_name(self):
        self.assertEqual(os.path.basename(app_paths.USER_DATA_DIR), "PrismOre")
        self.assertEqual(os.path.basename(app_paths.LEGACY_USER_DATA_DIR), "OreHighlighter")


class TestNewName(unittest.TestCase):
    def test_update_check_ignores_old_tags(self):
        rel = [{"tag_name": "orehighlighter-v9.9.9", "prerelease": False, "draft": False,
                "html_url": "https://example.invalid/old"}]
        self.assertIsNone(M.pick_latest_release(rel))

    def test_default_pack_name_and_title(self):
        w = make_window()
        self.assertEqual(w.block_tab.pack_name_edit.text(), "PrismOre")
        self.assertIn("Prism Ore", w.windowTitle())
        self.assertTrue(M.DOWNLOAD_PAGE_URL.endswith("/tools/prism-ore/"))

    def test_no_old_name_on_screen(self):
        """画面に出す文（言語パック）に、古い名前が残っていない。"""
        for code in ("ja_jp", "en_us"):
            with open(os.path.join(SOURCE_ROOT, "lang", code + ".json"), encoding="utf-8") as f:
                text = f.read()
            self.assertNotIn("OreHighlighter", text, code)
            self.assertNotIn("Ore Highlighter", text, code)


if __name__ == "__main__":
    unittest.main()
