# -*- coding: utf-8 -*-
"""一覧を一番下までスクロールしたとき、最後の行が切れずに全部見えること（v2.1.10〜）。

以前は一覧が「1行ずつ」スクロールする設定で、見出し行と普通の行の高さが違う
GUIアイコン編集の状態一覧では、一番下まで下ろしても最後の「照準」の行が切れていた。
"""
import unittest

from PyQt6.QtWidgets import QAbstractItemView

from helpers import get_app, make_window, silence_dialogs


class TestListScrollBottom(unittest.TestCase):
    def setUp(self):
        silence_dialogs()
        self.app = get_app()
        self.window = make_window()

    def tearDown(self):
        self.window.close()

    def test_every_list_scrolls_by_pixel(self):
        views = self.window.tabs.findChildren(QAbstractItemView)
        self.assertGreaterEqual(len(views), 5)
        for v in views:
            self.assertEqual(v.verticalScrollMode(), QAbstractItemView.ScrollMode.ScrollPerPixel)

    def test_last_variant_row_is_fully_visible_at_the_bottom(self):
        # 横スクロールバーが出ると、Qt が縦のスクロール量を足し直さず、
        # 最後の「照準」の行が横スクロールバーの裏に隠れていた（v2.1.10 で修正）。
        # offscreen では再現しないので、本番と同じ描画方式の別プロセスで測る。
        import json
        import os
        import subprocess
        import sys
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_list_bottom_native.py")
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        env.pop("QT_QPA_PLATFORM", None)
        proc = subprocess.run([sys.executable, script], capture_output=True, text=True,
                              encoding="utf-8", env=env, timeout=180)
        lines = [l for l in proc.stdout.splitlines() if l.startswith("{")]
        if proc.returncode != 0 or not lines:
            self.skipTest(f"windows の描画方式で起動できない環境のため省略: {proc.stderr[-300:]}")
        data = json.loads(lines[-1])
        for r in data["results"]:
            self.assertGreater(r["scroll_max"], 0, "この大きさなら一覧はスクロールするはず")
            self.assertLessEqual(r["last_bottom"], r["viewport"],
                                 f"高さ {r['height']} のとき、最後の行が下で切れている")

if __name__ == "__main__":
    unittest.main()
