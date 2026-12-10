"""
エフェクト定義の集約（effect_catalog.py）と後方互換のテスト。

背景:
  ブロックエフェクトタブとアイテムテクスチャ編集タブが、それぞれ独自の
  EFFECT_NAMES と _generate_frames_for() を持っていた。その結果、
  同じ効果なのに名前が違い（「レインボーのみ（斜めグラデーション）」と
  「レインボー（斜めグラデーション）」）、ブロック側にだけ追加された
  帯の本数・透過度がアイテムに反映されない機能差も生まれていた。

  そこで定義を effect_catalog.py に集約し、保存する値を「表示名」から
  「内部キー」に変更した。これにより表示名は自由にリネームできる。

このファイルでは以下を確認する:
  1. 内部キーと表示名が1対1で揃っていること
  2. 旧バージョンが保存した表示名（ブロック側・アイテム側の両表記）が
     すべて内部キーへ読み替えられること
  3. 旧形式のconfig/プロジェクトを読み込んでも設定が失われないこと
  4. 枠線系はブロック専用で、アイテムでは選べない・古い設定は置き換えられること
"""

import json
import os
import tempfile
import unittest

from helpers import (  # noqa: F401
    make_window, make_texture_folder, silence_dialogs, silence_exec,
)
import effect_catalog as EC
from PIL import Image


class TestCatalogConsistency(unittest.TestCase):
    def test_every_key_has_a_display_name(self):
        for key in EC.ITEM_EFFECT_KEYS + EC.BLOCK_EFFECT_KEYS:
            self.assertIn(key, EC.DISPLAY_NAMES, f"{key} の表示名が無い")

    def test_display_names_are_unique(self):
        names = list(EC.DISPLAY_NAMES.values())
        self.assertEqual(len(names), len(set(names)), "表示名が重複している")

    OUTLINE_KEYS = (EC.RAINBOW_OUTLINE, EC.OUTLINE, EC.OUTLINE_RAINBOW)

    def test_outline_effects_are_block_only(self):
        """枠線系はブロック専用で、アイテムでは選べないこと（v2.1.11〜）。
        枠線は 16×16 の外周に描くので、剣などでは絵の周りに四角い枠が浮いて見えるため。
        枠線系以外は、ブロックで使えるものがアイテムでも全部使えること。"""
        for key in self.OUTLINE_KEYS:
            self.assertIn(key, EC.BLOCK_EFFECT_KEYS)
            self.assertNotIn(key, EC.ITEM_EFFECT_KEYS)
        for key in EC.BLOCK_EFFECT_KEYS:
            body, border = EC.split_effect(key)
            if border == EC.BORDER_NONE:
                self.assertIn(key, EC.ITEM_EFFECT_KEYS)
            else:
                self.assertNotIn(key, EC.ITEM_EFFECT_KEYS)
        self.assertIn(EC.NONE, EC.ITEM_EFFECT_KEYS)
        self.assertNotIn(EC.NONE, EC.BLOCK_EFFECT_KEYS,
                         "ブロックは必ず何かのエフェクトを付ける前提なので「なし」は持たない")


class TestLegacyNameMigration(unittest.TestCase):
    """旧バージョンが保存していた表示名が、内部キーに読み替えられること。"""

    LEGACY_BLOCK = {
        "レインボー + 枠線": EC.RAINBOW_OUTLINE,
        "レインボーのみ": EC.RAINBOW,
        "レインボーのみ（斜めグラデーション）": EC.RAINBOW_GRADIENT,
        "枠線のみ": EC.OUTLINE,
        "枠線のみ（レインボー）": EC.OUTLINE_RAINBOW,
        "点滅": EC.BLINK,
    }
    LEGACY_ITEM = {
        "なし（静止画のみ）": EC.NONE,
        "レインボーのみ": EC.RAINBOW,
        "レインボー（斜めグラデーション）": EC.RAINBOW_GRADIENT,
        "点滅": EC.BLINK,
    }

    def test_legacy_block_names(self):
        for old, expected in self.LEGACY_BLOCK.items():
            self.assertEqual(EC.normalize_effect(old), expected, f"旧ブロック名 {old} を読めない")

    def test_legacy_item_names(self):
        for old, expected in self.LEGACY_ITEM.items():
            self.assertEqual(EC.normalize_effect(old), expected, f"旧アイテム名 {old} を読めない")

    def test_same_effect_from_both_tabs_maps_to_one_key(self):
        """表記が違っていた斜めグラデーションが、同じ内部キーに寄ること。"""
        self.assertEqual(
            EC.normalize_effect("レインボーのみ（斜めグラデーション）"),
            EC.normalize_effect("レインボー（斜めグラデーション）"),
        )

    def test_internal_keys_pass_through(self):
        for key in EC.ITEM_EFFECT_KEYS + EC.BLOCK_EFFECT_KEYS:
            self.assertEqual(EC.normalize_effect(key), key)

    def test_unknown_value_falls_back_to_default(self):
        self.assertEqual(EC.normalize_effect("知らないエフェクト", default=EC.BLINK), EC.BLINK)
        self.assertIsNone(EC.normalize_effect(None))


class TestLegacyProjectLoads(unittest.TestCase):
    """旧形式の oreHighlighterProject.json を開いても、エフェクト設定が失われないこと。"""

    def test_old_project_with_display_name_is_migrated(self):
        _tmp, block_dir, _item = make_texture_folder()
        filename = sorted(os.listdir(block_dir))[0]
        old_project = {
            "format_version": 3,
            "generated_by": "OreHighlighter v2.0.2",
            "target_blocks": [{
                "filename": filename,
                "effect": "枠線のみ（レインボー）",   # ← 旧表示名
                "frame_count": 16, "frametime": 2, "thickness": 2,
                "border_saturation": 0.7, "border_brightness": 0.7, "dark_factor": 0.35,
            }],
        }
        root = tempfile.mkdtemp(prefix="ore_test_legacy_effect_")
        with open(os.path.join(root, "oreHighlighterProject.json"), "w", encoding="utf-8") as f:
            json.dump(old_project, f, ensure_ascii=False)

        silence_dialogs()
        silence_exec()
        w = make_window()
        w.block_tab.load_textures_folder(block_dir)
        w.block_tab.import_project(root)

        self.assertEqual(len(w.block_tab.target_blocks), 1)
        loaded = w.block_tab.target_blocks[0]
        self.assertEqual(loaded["effect"], EC.OUTLINE_RAINBOW, "旧表示名が内部キーに移行していない")
        self.assertEqual(loaded["thickness"], 2, "他のパラメータまで既定値に戻ってしまっている")

        # 移行後の設定でフレーム生成まで通ること
        image = Image.open(loaded["path"]).convert("RGBA")
        frames = w.block_tab._generate_frames_for(image, loaded)
        self.assertGreater(len(frames), 1)

    def test_old_item_config_with_display_name_is_migrated(self):
        w = make_window()
        item = w.item_tab
        item.deserialize({
            "target_items": [{"filename": "diamond_pickaxe.png", "path": "/dev/null"}],
            "item_configs": {
                "diamond_pickaxe.png": {
                    "effect": "レインボー（斜めグラデーション）",  # ← アイテム側の旧表示名
                    "frame_count": 8, "frametime": 3, "dark_factor": 0.35,
                }
            },
        })
        cfg = item.item_configs["diamond_pickaxe.png"]
        self.assertEqual(cfg["effect"], EC.RAINBOW_GRADIENT)
        self.assertEqual(cfg["frame_count"], 8)
        # 旧アイテム設定に無かったキーは既定値で補われる
        self.assertEqual(cfg["gradient_band_count"], EC.DEFAULT_EFFECT_SETTINGS["gradient_band_count"])


class TestSharedFrameGeneration(unittest.TestCase):
    """ブロックとアイテムが同じ生成関数を使い、結果が一致すること。"""

    def test_block_and_item_produce_identical_frames(self):
        w = make_window()
        img = Image.new("RGBA", (16, 16), (100, 140, 200, 255))
        settings = dict(EC.DEFAULT_BLOCK_SETTINGS, effect=EC.RAINBOW_GRADIENT,
                        frame_count=4, gradient_band_count=5, gradient_transparency=0.2)
        block_frames = w.block_tab._generate_frames_for(img, settings)
        item_frames = w.item_tab._generate_frames_for(img, settings)
        self.assertEqual(len(block_frames), len(item_frames))
        for bf, itf in zip(block_frames, item_frames):
            self.assertEqual(bf.tobytes(), itf.tobytes())

    def test_item_gradient_now_honours_band_count(self):
        """以前はアイテム側が帯の本数・透過度を渡しておらず、設定しても効かなかった。"""
        w = make_window()
        img = Image.new("RGBA", (16, 16), (100, 140, 200, 255))
        few = w.item_tab._generate_frames_for(
            img, dict(EC.DEFAULT_ITEM_SETTINGS, effect=EC.RAINBOW_GRADIENT,
                      frame_count=2, gradient_band_count=1))
        many = w.item_tab._generate_frames_for(
            img, dict(EC.DEFAULT_ITEM_SETTINGS, effect=EC.RAINBOW_GRADIENT,
                      frame_count=2, gradient_band_count=8))
        self.assertNotEqual(few[0].tobytes(), many[0].tobytes(),
                            "帯の本数を変えても結果が変わっていない")



class TestItemOutlineRemoved(unittest.TestCase):
    """アイテムでは枠線系を選べず、古い設定に入っていたら読み込み時に置き換えること。"""

    EXPECTED = {
        EC.RAINBOW_OUTLINE: EC.RAINBOW,
        EC.OUTLINE: EC.NONE,
        EC.OUTLINE_RAINBOW: EC.NONE,
    }

    def _configs(self):
        return {
            f"item_{key}.png": {"effect": key, "frame_count": 8}
            for key in self.EXPECTED
        }

    def test_item_combo_has_no_outline_effects(self):
        w = make_window()
        panel = w.item_tab.effect_panel
        self.assertFalse(panel._form.isRowVisible(panel.border_combo), "アイテムには枠線の一覧を出さない")
        combo = panel.body_combo
        keys = [EC.join_effect(combo.itemData(i), EC.BORDER_NONE) for i in range(combo.count())]
        self.assertEqual(keys, EC.ITEM_EFFECT_KEYS)
        for key in self.EXPECTED:
            self.assertNotIn(key, keys)

    def test_normalize_item_effect(self):
        for old, new in self.EXPECTED.items():
            self.assertEqual(EC.normalize_item_effect(old), new)
        # 旧表示名で保存されていた枠線系も置き換わる
        self.assertEqual(EC.normalize_item_effect("レインボー + 枠線"), EC.RAINBOW)
        self.assertEqual(EC.normalize_item_effect("枠線のみ"), EC.NONE)
        # 枠線系以外はそのまま
        for key in EC.ITEM_EFFECT_KEYS:
            self.assertEqual(EC.normalize_item_effect(key), key)

    def test_old_config_json_outline_is_replaced(self):
        w = make_window()
        w.item_tab.deserialize({"target_items": [], "item_configs": self._configs()})
        for old, new in self.EXPECTED.items():
            cfg = w.item_tab.item_configs[f"item_{old}.png"]
            self.assertEqual(cfg["effect"], new)
            self.assertEqual(cfg["frame_count"], 8, "ほかの設定は残る")

    def test_old_pack_outline_is_replaced(self):
        w = make_window()
        configs = self._configs()
        with tempfile.TemporaryDirectory() as items_dir:
            # 配布パックは、読み込んだ jar に同じアイテムがあるものだけを読み込む
            for fn in configs:
                Image.new("RGBA", (16, 16), (200, 200, 200, 255)).save(
                    os.path.join(items_dir, fn))
            w.item_tab.items_dir = items_dir
            count, skipped = w.item_tab.import_portable({
                "target_items": [{"filename": fn} for fn in configs],
                "item_configs": configs,
            })
        self.assertEqual((count, skipped), (len(configs), []))
        for old, new in self.EXPECTED.items():
            cfg = w.item_tab.item_configs[f"item_{old}.png"]
            self.assertEqual(cfg["effect"], new)

    def test_block_outline_is_kept(self):
        """ブロックの枠線系は今までどおり使えること。"""
        for key in self.EXPECTED:
            self.assertEqual(EC.normalize_effect(key), key)


if __name__ == "__main__":
    unittest.main()


class TestBodyBorderCombination(unittest.TestCase):
    """中身の光り方と枠線を別々に選ぶ形（v2.1.13〜）。"""

    def test_legacy_keys_are_kept_for_old_combinations(self):
        """今までの6つの組み合わせは、古い版でも読めるよう今までの内部キーで保存する。"""
        self.assertEqual(EC.join_effect(EC.BODY_RAINBOW, EC.BORDER_RAINBOW), EC.RAINBOW_OUTLINE)
        self.assertEqual(EC.join_effect(EC.BODY_PLAIN, EC.BORDER_COLOR_BLINK), EC.OUTLINE)
        self.assertEqual(EC.join_effect(EC.BODY_PLAIN, EC.BORDER_RAINBOW), EC.OUTLINE_RAINBOW)
        self.assertEqual(EC.join_effect(EC.BODY_BLINK, EC.BORDER_NONE), EC.BLINK)
        self.assertEqual(EC.join_effect(EC.BODY_BLINK, EC.BORDER_COLOR), "blink+color")
        for key in EC.BLOCK_EFFECT_KEYS:
            self.assertEqual(EC.join_effect(*EC.split_effect(key)), key)
            self.assertEqual(EC.normalize_effect(key), key)
        self.assertIsNone(EC.split_effect("blink+unknown"))
        self.assertEqual(EC.normalize_effect("枠線"), EC.OUTLINE, "v2.1.12 までの表示名")

    def test_legacy_frames_are_unchanged(self):
        """今までの6つは、組み合わせで作っても今までと同じ絵になる。"""
        from texture_effects import combined_frames
        img = _sample_image()
        s = EC.DEFAULT_EFFECT_SETTINGS
        for key in EC.LEGACY_BLOCK_EFFECT_KEYS:
            if key == EC.RAINBOW_OUTLINE:
                continue  # 中身と枠線の色をそろえる特別な作り方（彩度・明るさの既定が違う）
            old = EC.generate_frames(img, dict(s, effect=key))
            body, border = EC.split_effect(key)
            new = combined_frames(img, body, border, frame_count=s["frame_count"],
                                  thickness=s["thickness"], border_color=EC.hex_to_rgba(s["border_color"]),
                                  border_saturation=s["border_saturation"],
                                  border_brightness=s["border_brightness"],
                                  dark_factor=s["dark_factor"], band_count=s["gradient_band_count"],
                                  pattern_visibility=s["gradient_transparency"])
            self.assertEqual([f.tobytes() for f in old], [f.tobytes() for f in new], key)

    def test_blink_with_border_keeps_border_bright(self):
        img = _sample_image()
        frames = EC.generate_frames(img, dict(EC.DEFAULT_BLOCK_SETTINGS, effect="blink+color",
                                              border_color="#00ff00"))
        self.assertEqual(len(frames), 2)
        for f in frames:
            self.assertEqual(f.getpixel((0, 0)), (0, 255, 0, 255), "枠線は暗くならない")
        self.assertLess(sum(frames[1].getpixel((8, 8))[:3]), sum(frames[0].getpixel((8, 8))[:3]))
        self.assertFalse(EC.uses_interpolation("blink+color"))
        self.assertTrue(EC.uses_interpolation("rainbow+color"))

    def test_frame_counts_loop_cleanly(self):
        """点滅（2コマ）と虹色（奇数コマ）を合わせても、両方がちょうど1周するコマ数になる。"""
        img = _sample_image()
        frames = EC.generate_frames(img, dict(EC.DEFAULT_BLOCK_SETTINGS, effect="blink+rainbow",
                                              frame_count=5))
        self.assertEqual(len(frames), 10)
        self.assertEqual(len(EC.generate_frames(img, dict(EC.DEFAULT_BLOCK_SETTINGS,
                                                          effect="plain+color"))), 1)
        self.assertFalse(EC.is_animated("plain+color"))

    def test_item_drops_border_from_combination(self):
        self.assertEqual(EC.normalize_item_effect("blink+color"), EC.BLINK)
        self.assertEqual(EC.normalize_item_effect("plain+color"), EC.NONE)
        self.assertEqual(EC.normalize_item_effect("rainbow_gradient+rainbow"), EC.RAINBOW_GRADIENT)

    def test_panel_never_selects_plain_without_border(self):
        w = make_window()
        panel = w.block_tab.effect_panel
        panel.set_editing_enabled(True)
        panel.set_effect_key(EC.RAINBOW)       # レインボー＋枠線なし
        panel.body_combo.setCurrentIndex(panel.body_combo.findData(EC.BODY_PLAIN))
        self.assertIn(panel.current_effect_key(), EC.BLOCK_EFFECT_KEYS)
        self.assertEqual(panel.current_effect_key(), "plain+color")
        none_row = panel.border_combo.findData(EC.BORDER_NONE)
        self.assertFalse(panel.border_combo.model().item(none_row).isEnabled())
        panel.body_combo.setCurrentIndex(panel.body_combo.findData(EC.BODY_BLINK))
        self.assertTrue(panel.border_combo.model().item(none_row).isEnabled())
        self.assertEqual(panel.current_effect_key(), "blink+color")


def _sample_image():
    from PIL import Image
    img = Image.new("RGBA", (16, 16), (90, 90, 90, 255))
    for x in range(4, 12):
        img.putpixel((x, 8), (40, 200, 220, 255))
    return img
