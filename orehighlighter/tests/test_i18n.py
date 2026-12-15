"""
言語パック（v2.3.0〜）のテスト。

Copyright (c) 2026 旬茶
Licensed under the MIT License.
"""
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

from helpers import make_window, silence_dialogs, get_app, SOURCE_ROOT  # noqa: F401  (先に import)
from PyQt6.QtWidgets import QMessageBox

import i18n
import texture_names

LANG_DIR = os.path.join(SOURCE_ROOT, "lang")
PLACEHOLDER = re.compile(r"\{[^{}]*\}")


def source_msgids():
    ids = set()
    for fn in os.listdir(SOURCE_ROOT):
        if not fn.endswith(".py") or fn == "build_and_package.py":
            continue
        with open(os.path.join(SOURCE_ROOT, fn), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr"
                    and node.args and isinstance(node.args[0], ast.Constant)):
                ids.add(node.args[0].value)
    return ids


def load(code):
    with open(os.path.join(LANG_DIR, code + ".json"), encoding="utf-8") as f:
        return json.load(f)


def placeholders(text):
    return sorted(PLACEHOLDER.findall(text.replace("{{", "").replace("}}", "")))


class LanguageCase(unittest.TestCase):
    def setUp(self):
        self._saved = (i18n.USER_DIR, i18n.SETTING_PATH, i18n.current_language())
        tmp = tempfile.mkdtemp(prefix="ore_i18n_")
        i18n.USER_DIR = os.path.join(tmp, "lang")
        i18n.SETTING_PATH = os.path.join(tmp, "language.json")

    def tearDown(self):
        i18n.USER_DIR, i18n.SETTING_PATH, code = self._saved
        i18n.set_language(code)


class TestLanguagePackFiles(unittest.TestCase):
    def test_every_text_on_screen_is_in_both_packs(self):
        """画面に出す文（tr の元の文）が、日本語と英語のパックに全部ある（訳し忘れが無い）。"""
        ids = source_msgids()
        ja, en = load("ja_jp"), load("en_us")
        self.assertEqual(sorted(ids - set(ja)), [])
        self.assertEqual(sorted(ids - set(en)), [])

    def test_english_keeps_the_same_placeholders(self):
        en = load("en_us")
        bad = [k for k, v in en.items() if k != "_language" and placeholders(k) != placeholders(v)]
        self.assertEqual(bad, [])

    def test_english_has_no_japanese_left(self):
        en = load("en_us")
        allowed = ("旬茶", "使用マニュアル.html", "한국어")
        bad = [v for k, v in en.items() if re.search(r"[\u3040-\u30ff]", v) and not any(a in v for a in allowed)]
        self.assertEqual(bad, [])

    def test_packs_have_a_display_name(self):
        self.assertEqual(load("ja_jp")["_language"], "日本語")
        self.assertEqual(load("en_us")["_language"], "English")


class TestTranslate(LanguageCase):
    def test_japanese_is_the_text_itself(self):
        i18n.set_language("ja_jp")
        self.assertEqual(i18n.tr("リソースパックを生成"), "リソースパックを生成")
        self.assertEqual(i18n.tr("対象ブロック: {0}件", 3), "対象ブロック: 3件")

    def test_english(self):
        i18n.set_language("en_us")
        self.assertEqual(i18n.tr("対象ブロック: {0}件", 3), "Target blocks: 3")
        self.assertEqual(i18n.tr("まだ訳の無い文"), "まだ訳の無い文")

    def test_user_pack_adds_a_language_and_falls_back_to_english(self):
        os.makedirs(i18n.USER_DIR)
        with open(os.path.join(i18n.USER_DIR, "ko_kr.json"), "w", encoding="utf-8") as f:
            json.dump({"_language": "한국어", "終了": "종료", "対象ブロック: {0}件": "대상 {0"}, f, ensure_ascii=False)
        self.assertIn(("ko_kr", "한국어"), i18n.available_languages())
        i18n.set_language("ko_kr")
        self.assertEqual(i18n.tr("終了"), "종료")
        self.assertEqual(i18n.tr("新しいパックを作る"), "Make a new pack", "訳の無い文は英語で出す")
        self.assertEqual(i18n.tr("対象ブロック: {0}件", 2), "対象ブロック: 2件", "壊れた訳でも止まらない")

    def test_user_pack_overrides_bundled_text(self):
        os.makedirs(i18n.USER_DIR)
        with open(os.path.join(i18n.USER_DIR, "en_us.json"), "w", encoding="utf-8") as f:
            json.dump({"終了": "Exit"}, f)
        i18n.set_language("en_us")
        self.assertEqual(i18n.tr("終了"), "Exit")
        self.assertEqual(i18n.tr("新しいパックを作る"), "Make a new pack")

    def test_broken_or_odd_files_are_ignored(self):
        os.makedirs(i18n.USER_DIR)
        with open(os.path.join(i18n.USER_DIR, "xx_yy.json"), "w", encoding="utf-8") as f:
            f.write("{ broken")
        with open(os.path.join(i18n.USER_DIR, "not a code.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        codes = [c for c, _ in i18n.available_languages()]
        self.assertIn("xx_yy", codes)
        self.assertNotIn("not a code", codes)
        i18n.set_language("xx_yy")
        self.assertEqual(i18n.tr("新しいパックを作る"), "Make a new pack")

    def test_language_choice_is_remembered(self):
        self.assertIsNone(i18n.saved_language())
        i18n.save_language("en_us")
        self.assertEqual(i18n.saved_language(), "en_us")

    def test_template_has_every_text_with_english(self):
        data = i18n.template()
        self.assertIn("_language", data)
        self.assertEqual(data["終了"], "Quit")
        self.assertGreaterEqual(len(data) - 1, len(source_msgids()))

    def test_block_names_follow_the_language(self):
        i18n.set_language("ja_jp")
        self.assertEqual(texture_names.block_jp_name("diamond_ore.png"), "ダイヤモンド鉱石")
        i18n.set_language("en_us")
        self.assertEqual(texture_names.block_jp_name("deepslate_diamond_ore.png"), "Deepslate Diamond Ore")
        self.assertIsNone(texture_names.block_jp_name("unknown_block.png"))


class TestLanguageMenu(LanguageCase):
    def test_choosing_a_language_saves_it_and_offers_restart(self):
        silence_dialogs()
        w = make_window()
        restarted = []
        w.restart_app = lambda: restarted.append(True)
        combo = w.language_combo
        codes = [combo.itemData(i) for i in range(combo.count())]
        self.assertEqual(codes[:2], ["ja_jp", "en_us"])
        combo.setCurrentIndex(1)
        w._on_language_chosen(1)
        self.assertEqual(i18n.saved_language(), "en_us")
        self.assertEqual(restarted, [True])
        self.assertEqual(i18n.current_language(), "ja_jp", "画面の言語は起動し直すまで変わらない")

    def test_export_template(self):
        from PyQt6.QtWidgets import QFileDialog
        w = make_window()
        silence_dialogs()
        out = os.path.join(tempfile.mkdtemp(), "ko_kr.json")
        orig = QFileDialog.getSaveFileName
        QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (out, ""))
        try:
            w.on_export_language_template()
        finally:
            QFileDialog.getSaveFileName = orig
        with open(out, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["新しいパックを作る"], "Make a new pack")


class TestModeHintElided(unittest.TestCase):
    def test_long_hint_ends_with_ellipsis_and_shows_full_text_on_hover(self):
        """ウィンドウが狭くて説明が入りきらないときは、途中で切れずに「…」になり、全文はマウスを乗せると出る。"""
        import main as M
        app = get_app()
        label = M.ElidedLabel("Set blocks, glow, icons and items in detail")
        label.resize(1200, 20)
        label.show()  # 画面に出ていないラベルには大きさの変化が届かない
        app.processEvents()
        self.assertEqual(label.text(), label.full_text())
        self.assertEqual(label.toolTip(), "")
        label.resize(120, 20)
        app.processEvents()
        self.assertTrue(label.text().endswith("…"), label.text())
        self.assertEqual(label.toolTip(), "Set blocks, glow, icons and items in detail")
        label.resize(1200, 20)
        app.processEvents()
        self.assertEqual(label.text(), label.full_text())


class TestWholeAppInEnglish(unittest.TestCase):
    def test_window_is_built_in_english(self):
        """英語で起動すると、上の行・タブ・かんたんモードの文が英語になる（別のプロセスで起動して確かめる）。"""
        code = r'''
import os, sys
sys.path.insert(0, os.path.join(sys.argv[1], "tests")); sys.path.insert(0, sys.argv[1])
from helpers import make_window
w = make_window()
texts = [w.tabs.tabText(i) for i in range(w.tabs.count())]
texts += [w.new_pack_btn.text(), w.easy_page.findChildren(__import__("PyQt6.QtWidgets", fromlist=["QPushButton"]).QPushButton)[0].text()]
print("|".join(texts))
'''
        env = dict(os.environ, PRISMORE_LANG="en_us", QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8")
        out = subprocess.run([sys.executable, "-c", code, SOURCE_ROOT], env=env, capture_output=True,
                             text=True, encoding="utf-8", timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr[-2000:])
        line = out.stdout.strip().splitlines()[-1]
        self.assertIn("Block effects", line)
        self.assertIn("Make a new pack", line)
        self.assertNotRegex(line, r"[\u3040-\u30ff]")


if __name__ == "__main__":
    unittest.main()
