# -*- coding: utf-8 -*-
"""リリース用ワークフロー（GitHub Actions）の exe ビルド指定の確認。

v2.1.4〜v2.1.6 の配布版は、ワークフローの PyInstaller に icon.ico の同梱指定が無く、
出力設定タブの「デフォルトのパックアイコン」が「?」になり、生成したパックに
pack.png も入らなかった（ローカルの build_and_package.py には指定があった）。
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(HERE)
WORKFLOW = os.path.join(os.path.dirname(APP_DIR), ".github", "workflows", "release-orehighlighter.yml")


@unittest.skipUnless(os.path.exists(WORKFLOW), "モノレポの外ではワークフローが無い")
class TestReleaseWorkflowBundlesIcon(unittest.TestCase):
    def setUp(self):
        with open(WORKFLOW, encoding="utf-8") as f:
            lines = [l for l in f.read().splitlines() if not l.strip().startswith("#")]
        self.pyinstaller = [l for l in lines if re.search(r"\bpyinstaller\b.*main\.py", l)]
        self.assertEqual(len(self.pyinstaller), 1, "pyinstaller の行が見つからない")

    def test_icon_is_bundled_into_exe(self):
        self.assertRegex(self.pyinstaller[0], r'--add-data\s+"?icon\.ico;\."?')

    def test_exe_file_icon_is_set(self):
        self.assertRegex(self.pyinstaller[0], r"--icon\s+icon\.ico")

    def test_language_packs_are_bundled_into_exe(self):
        """言語パック（v2.3.0〜）が exe に入らないと、英語などを選べない。"""
        self.assertRegex(self.pyinstaller[0], r'--add-data\s+"?lang;lang"?')

    def test_language_pack_files_exist(self):
        for code in ("ja_jp", "en_us"):
            self.assertTrue(os.path.exists(os.path.join(APP_DIR, "lang", code + ".json")), code)

    def test_icon_file_exists_next_to_main(self):
        self.assertTrue(os.path.exists(os.path.join(APP_DIR, "icon.ico")))


if __name__ == "__main__":
    unittest.main()
