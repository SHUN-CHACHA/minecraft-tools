# -*- coding: utf-8 -*-
"""生成するパックの pack.mcmeta が、使っているマイクラのバージョンに合っていること。

v2.1.7 までは max_format が [100, 0] で、26.4（形式 104.0）では
リソースパック画面に「古いバージョン用」と出ていた。
"""
import json
import os
import unittest
import zipfile

from helpers import make_ready_window, silence_dialogs
import pack_format

# 実機の jar の version.json で確認した、各バージョンのリソースパック形式
KNOWN_RESOURCE_FORMATS = {"26.1.2": (84, 0), "26.2": (88, 0), "26.3": (97, 1), "26.4": (104, 0)}


class TestPackFormat(unittest.TestCase):
    def test_range_covers_all_supported_versions(self):
        lo, hi = tuple(pack_format.PACK_MIN_FORMAT), tuple(pack_format.PACK_MAX_FORMAT)
        for version, fmt in KNOWN_RESOURCE_FORMATS.items():
            self.assertTrue(lo <= fmt <= hi, f"{version}（{fmt}）が範囲 {lo}〜{hi} の外")

    def test_generated_pack_uses_the_shared_range(self):
        silence_dialogs()
        window, bt, _tmp, _block_dir, out = make_ready_window("FormatTest")
        try:
            window.on_generate()
            with zipfile.ZipFile(os.path.join(out, "FormatTest.zip")) as z:
                meta = json.loads(z.read("pack.mcmeta").decode("utf-8"))
            self.assertEqual(meta["pack"]["min_format"], pack_format.PACK_MIN_FORMAT)
            self.assertEqual(meta["pack"]["max_format"], pack_format.PACK_MAX_FORMAT)
        finally:
            window.close()


if __name__ == "__main__":
    unittest.main()
