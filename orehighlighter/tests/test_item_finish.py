"""
アイテムの「仕上げ」（色：フルカラー／32色、側面：あり／なし。item_finish.py）のテスト。

背景:
  大きな絵（写真・色鉛筆風など）を手に持つと、マイクラが輪郭の1ピクセルずつの色で側面（厚み）を作るため、
  輪郭の色がバラバラだと側面が横じまになる。側面ありのときは輪郭を近くの色で整え（ドット絵や、
  輪郭がもともときれいな絵には何もしない）、側面なしのときは表と裏だけのモデルを入れる。
  32色にすると、面積の小さい色も残しながら色数を減らす。
"""

import json
import os
import random
import tempfile
import unittest
import zipfile

from helpers import make_ready_window, make_jar, make_window, silence_dialogs  # noqa: F401
from PIL import Image

import item_finish as F


def noisy_figure(size=200, margin=20, seed=1):
    """輪郭の色がバラバラな、大きな絵（写真のような絵の代わり）。まわりは透明。"""
    rnd = random.Random(seed)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    px = img.load()
    for y in range(margin, size - margin):
        for x in range(margin, size - margin):
            px[x, y] = (rnd.randrange(40, 120), rnd.randrange(80, 160), rnd.randrange(150, 255), 255)
    return img


def boundary_colors(img):
    a = F._opaque_mask(img)
    return F._boundary_colors(img.convert("RGBA"), a)


def colors_of(img):
    return {p[:3] for p in F._pixels(img.convert("RGBA")) if p[3] > 0}


def write_models(minecraft_dir, items_folder=True):
    """マイクラ本体と同じ形の、モデルのファイル（generated / handheld / ツルハシ / 弓）を作る。"""
    mdir = os.path.join(minecraft_dir, "models", "item")
    os.makedirs(mdir, exist_ok=True)
    files = {
        "generated.json": {"parent": "builtin/generated", "gui_light": "front",
                           "display": {"ground": {"rotation": [0, 0, 0], "translation": [0, 2, 0],
                                                  "scale": [0.5, 0.5, 0.5]},
                                       "fixed": {"rotation": [0, 180, 0], "scale": [1, 1, 1]}}},
        "handheld.json": {"parent": "minecraft:item/generated",
                          "display": {"firstperson_righthand": {"rotation": [0, -90, 25],
                                                                "translation": [1.13, 3.2, 1.13],
                                                                "scale": [0.68, 0.68, 0.68]}}},
        "diamond_pickaxe.json": {"parent": "minecraft:item/handheld",
                                 "textures": {"layer0": "minecraft:item/diamond_pickaxe"}},
        "bow.json": {"parent": "minecraft:item/generated", "textures": {"layer0": "minecraft:item/bow"}},
    }
    for name, data in files.items():
        with open(os.path.join(mdir, name), "w", encoding="utf-8") as f:
            json.dump(data, f)
    if items_folder:
        idir = os.path.join(minecraft_dir, "items")
        os.makedirs(idir, exist_ok=True)
        with open(os.path.join(idir, "diamond_pickaxe.json"), "w", encoding="utf-8") as f:
            json.dump({"model": {"type": "minecraft:model", "model": "minecraft:item/diamond_pickaxe"}}, f)
        with open(os.path.join(idir, "bow.json"), "w", encoding="utf-8") as f:
            json.dump({"model": {"type": "minecraft:condition", "property": "minecraft:using_item"}}, f)


class TestEdgeAndColors(unittest.TestCase):
    def test_pixel_art_and_clean_outline_are_left_as_is(self):
        small = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        small.paste((200, 0, 0, 255), (10, 10, 50, 50))
        self.assertEqual(F.edge_fix_reason(small), F.EDGE_PIXEL_ART, "64px 以下はドット絵として扱う")
        clean = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        clean.paste((200, 0, 0, 255), (40, 40, 200, 200))
        self.assertEqual(F.edge_fix_reason(clean), F.EDGE_CLEAN, "輪郭の色がそろっている大きな絵")
        out, reason = F.apply_finish(clean, {})
        self.assertEqual(reason, F.EDGE_CLEAN)
        self.assertEqual(list(F._pixels(out)), list(F._pixels(clean)), "何も変えない")
        self.assertEqual(F.edge_fix_reason(noisy_figure()), F.EDGE_FIXED)

    def test_smooth_edges_adds_a_rim_and_evens_out_the_outline(self):
        img = noisy_figure()
        out, reason = F.apply_finish(img, {F.SIDES: F.SIDES_ON})
        self.assertEqual(reason, F.EDGE_FIXED)
        self.assertEqual(out.size, img.size)
        a0 = sum(1 for p in F._pixels(img) if p[3])
        a1 = sum(1 for p in F._pixels(out) if p[3])
        self.assertEqual(a1, a0 + 4 * 160 + 4, "外側に1pxの縁が増える（四角の外周＋角）")
        self.assertEqual({p[3] for p in F._pixels(out)}, {0, 255}, "半透明は作らない")
        # 縁の色は、近くの色をぼかしたものなので、元の輪郭よりずっと色の差が小さい
        def spread(colors):
            return max(max(c[i] for c in colors) - min(c[i] for c in colors) for i in range(3))
        self.assertLess(spread(boundary_colors(out)), spread(boundary_colors(img)) / 2)
        # 少し暗くしてある（元の平均より暗い）
        avg_in = sum(sum(c) for c in colors_of(img)) / len(colors_of(img))
        avg_rim = sum(sum(c) for c in boundary_colors(out)) / len(boundary_colors(out))
        self.assertLess(avg_rim, avg_in)

    def test_figure_cut_by_the_image_border_gets_room_for_the_rim(self):
        img = noisy_figure(size=120, margin=0)
        img.paste((0, 0, 0, 0), (80, 0, 120, 120))  # 右側は透明（左・上・下の端で切れている絵）
        out, reason = F.apply_finish(img, {})
        self.assertEqual(reason, F.EDGE_FIXED)
        self.assertEqual(out.size, (124, 124), "まわりに2pxの余白を足す（正方形のまま）")
        self.assertIsNotNone(out.getbbox())
        a = out.getchannel("A")
        self.assertEqual(a.getpixel((0, 0)), 0)
        self.assertEqual(a.getpixel((1, 60)), 255, "切れていた辺の外側にも縁が付く")

    def test_square_picture_without_transparency_stays_square(self):
        """地図や絵画のように、わざと四角くしたい絵（透明な部分が無い）は、余白も縁も足さない。"""
        img = noisy_figure(size=128, margin=0)
        out, reason = F.apply_finish(img, {})
        self.assertEqual(reason, F.EDGE_FIXED)
        self.assertEqual(out.size, img.size, "大きさも形もそのまま")
        self.assertEqual(out.getchannel("A").getextrema(), (255, 255), "透明な部分は作らない")
        inner = lambda im: [im.getpixel((x, y)) for y in range(1, 127) for x in range(1, 127)]
        self.assertEqual(inner(out), inner(img), "いちばん外側の1px より内側は変えない")
        self.assertNotEqual(out.getpixel((0, 50)), img.getpixel((0, 50)))

    def test_32_colors_keep_small_accent_colors(self):
        img = noisy_figure(seed=3)
        img.paste((230, 20, 30, 255), (95, 95, 101, 101))  # 小さな赤（口のような）
        out, _reason = F.apply_finish(img, {F.COLORS: F.COLORS_32})
        cols = colors_of(out)
        self.assertLessEqual(len(cols), 32)
        self.assertTrue(any(r > 180 and g < 80 and b < 80 for r, g, b in cols), "面積の小さい赤も残る")
        self.assertEqual({p[3] for p in F._pixels(out)}, {0, 255})
        # 色を減らしても、透明の形はそのまま（縁を足した分だけ広がる）
        plain, _ = F.apply_finish(img, {})
        self.assertEqual(list(F._pixels(out.getchannel("A"))), list(F._pixels(plain.getchannel("A"))))

    def test_sides_off_does_not_touch_the_outline(self):
        img = noisy_figure()
        out, reason = F.apply_finish(img, {F.SIDES: F.SIDES_OFF})
        self.assertIsNone(reason)
        self.assertEqual(list(F._pixels(out)), list(F._pixels(img)))

    def test_messages(self):
        self.assertIn("なし", F.finish_message({F.SIDES: F.SIDES_OFF}, None))
        self.assertIn("ドット絵", F.finish_message({}, F.EDGE_PIXEL_ART))
        self.assertIn("輪郭がきれい", F.finish_message({}, F.EDGE_CLEAN))
        self.assertIn("なめらか", F.finish_message({}, F.EDGE_FIXED))
        self.assertEqual(F.normalized({F.COLORS: "?", F.SIDES: None}), (F.COLORS_FULL, F.SIDES_ON))


class TestFlatModel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ore_flat_")
        self.mc = os.path.join(self.tmp, "assets", "minecraft")
        self.items_dir = os.path.join(self.mc, "textures", "item")
        os.makedirs(self.items_dir)

    def test_no_models_loaded(self):
        self.assertEqual(F.flat_model_status(self.items_dir, "diamond_pickaxe.png"), F.FLAT_NO_MODELS)
        self.assertEqual(F.flat_model_status(None, "diamond_pickaxe.png"), F.FLAT_NO_MODELS)
        self.assertIn("読み込み", F.flat_status_message(F.FLAT_NO_MODELS))

    def test_simple_item_gets_a_two_sided_model_with_the_same_display(self):
        write_models(self.mc)
        self.assertEqual(F.flat_model_status(self.items_dir, "diamond_pickaxe.png"), F.FLAT_OK)
        model = F.flat_model(self.items_dir, "diamond_pickaxe.png")
        self.assertEqual(model["textures"]["layer0"], "minecraft:item/diamond_pickaxe")
        faces = model["elements"][0]["faces"]
        self.assertEqual(set(faces), {"north", "south"}, "側面（east/west/up/down）は作らない")
        self.assertEqual(model["elements"][0]["from"][2], 7.5)
        self.assertEqual(model["elements"][0]["to"][2], 8.5, "厚みの位置は本体と同じ")
        self.assertIn("firstperson_righthand", model["display"], "親（handheld）の持ち方")
        self.assertIn("ground", model["display"], "そのまた親（generated）の持ち方")
        self.assertEqual(model["gui_light"], "front")
        self.assertNotIn("parent", model, "builtin/generated を親にすると側面が作られてしまう")

    def test_special_items_cannot_be_flat(self):
        write_models(self.mc)
        self.assertEqual(F.flat_model_status(self.items_dir, "bow.png"), F.FLAT_SPECIAL, "条件で切り替わる")
        self.assertEqual(F.flat_model_status(self.items_dir, "unknown.png"), F.FLAT_SPECIAL)
        self.assertIsNone(F.flat_model(self.items_dir, "bow.png"))

    def test_older_versions_without_items_folder(self):
        write_models(self.mc, items_folder=False)
        self.assertEqual(F.flat_model_status(self.items_dir, "diamond_pickaxe.png"), F.FLAT_OK)
        self.assertEqual(F.flat_model_status(self.items_dir, "bow.png"), F.FLAT_OK,
                         "1.21.4 より前は、overrides が無ければふつうのモデル")


class TestFinishInItemTab(unittest.TestCase):
    def setUp(self):
        silence_dialogs()
        self.window, self.bt, self.tmp, self.block_dir, self.out = make_ready_window("FinishTest")
        self.item = self.window.item_tab
        self.fn = "diamond_pickaxe.png"
        self.item.target_items.append({"filename": self.fn, "path": os.path.join(self.item.items_dir, self.fn)})
        self.item._refresh_target_list()
        self.item.target_list.setCurrentRow(0)
        self.mc = os.path.dirname(os.path.dirname(self.item.items_dir))

    def _import_noisy(self):
        path = os.path.join(self.tmp, "noisy.png")
        noisy_figure().save(path)
        self.assertTrue(self.item.import_image_path(path))

    def _export(self):
        assets = os.path.join(self.tmp, "pack", "assets", "minecraft")
        os.makedirs(assets, exist_ok=True)
        self.item.export_all(assets)
        return assets

    def test_form_and_defaults(self):
        self.assertTrue(self.item.finish_group.isEnabled())
        self.assertEqual(self.item.colors_combo.currentData(), F.COLORS_FULL)
        self.assertEqual(self.item.sides_combo.currentData(), F.SIDES_ON)
        self.assertFalse(self.item.sides_combo.model().item(1).isEnabled(),
                         "マイクラ本体のモデルが無いときは「側面なし」を選べない")

    def test_preview_shows_what_happened_to_the_sides(self):
        self.item._on_preview(quiet=True)
        self.assertIn("ドット絵", self.item.finish_note.text(), "本体の16pxの絵")
        self._import_noisy()
        self.item._on_preview(quiet=True)
        self.assertIn("なめらか", self.item.finish_note.text())

    def test_32_colors_are_written_and_saved_with_the_pack_settings(self):
        self._import_noisy()
        self.item.colors_combo.setCurrentIndex(self.item.colors_combo.findData(F.COLORS_32))
        cfg = self.item.item_configs[self.fn]
        self.assertEqual(cfg[F.COLORS], F.COLORS_32)
        assets = self._export()
        written = Image.open(os.path.join(assets, "textures", "item", self.fn))
        self.assertLessEqual(len(colors_of(written)), 32)
        self.assertGreater(len(colors_of(cfg["custom_image"])), 1000, "元の画像は書き換えない")
        data = self.item.serialize()
        self.assertEqual(data["item_configs"][self.fn][F.COLORS], F.COLORS_32)
        self.item.deserialize(data)
        self.assertEqual(self.item.item_configs[self.fn][F.COLORS], F.COLORS_32)

    def test_finish_alone_counts_as_an_edit(self):
        self.assertFalse(self.item._has_content(self.fn))
        self.item.colors_combo.setCurrentIndex(self.item.colors_combo.findData(F.COLORS_32))
        self.assertTrue(self.item._has_content(self.fn))
        self.assertEqual(self.item.get_filled_count(), 1)

    def test_sides_off_writes_a_flat_model(self):
        write_models(self.mc)
        self.item.target_list.clearSelection()
        self.item.target_list.setCurrentRow(0)
        self.assertTrue(self.item.sides_combo.model().item(1).isEnabled())
        self._import_noisy()
        self.item.sides_combo.setCurrentIndex(self.item.sides_combo.findData(F.SIDES_OFF))
        self.assertEqual(self.item.item_configs[self.fn][F.SIDES], F.SIDES_OFF)
        self.item._on_preview(quiet=True)
        self.assertIn("厚みのない板", self.item.finish_note.text())
        assets = self._export()
        with open(os.path.join(assets, "models", "item", "diamond_pickaxe.json"), encoding="utf-8") as f:
            model = json.load(f)
        self.assertEqual(set(model["elements"][0]["faces"]), {"north", "south"})
        written = Image.open(os.path.join(assets, "textures", "item", self.fn)).convert("RGBA")
        self.assertEqual(list(F._pixels(written)), list(F._pixels(self.item.item_configs[self.fn]["custom_image"])),
                         "側面なしでは輪郭を整えない")

    def test_sides_on_writes_no_model_and_smooths_the_outline(self):
        self._import_noisy()
        assets = self._export()
        self.assertFalse(os.path.exists(os.path.join(assets, "models")))
        written = Image.open(os.path.join(assets, "textures", "item", self.fn)).convert("RGBA")
        custom = self.item.item_configs[self.fn]["custom_image"]
        self.assertGreater(sum(1 for p in F._pixels(written) if p[3]), sum(1 for p in F._pixels(custom) if p[3]))

    def test_image_without_transparent_parts_gets_a_gentle_notice(self):
        opaque = os.path.join(self.tmp, "opaque.png")
        Image.new("RGBA", (64, 64), (10, 20, 30, 255)).save(opaque)
        self.assertTrue(self.item.import_image_path(opaque))
        self.assertIn("透明な部分が無いので、四角い絵として表示されます", self.item.status_label.text())
        self.assertNotIn("⚠", self.item.status_label.text(), "四角い絵にしたい人もいるので、警告にはしない")
        wide = os.path.join(self.tmp, "wide_opaque.png")
        Image.new("RGB", (64, 32), (10, 20, 30)).save(wide)
        self.assertTrue(self.item.import_image_path(wide))
        self.assertIn("透明な部分が無い", self.item.status_label.text(),
                      "正方形にするために足した透明な余白は数えない")
        self._import_noisy()
        self.assertNotIn("透明な部分が無い", self.item.status_label.text())
        self.assertIn("透過PNG", self.item.notice_btn._notices[0], "注意事項の一番上")

    def test_loading_a_jar_also_loads_item_models(self):
        jar = make_jar(self.tmp)
        with zipfile.ZipFile(jar, "a") as z:
            z.writestr("assets/minecraft/models/item/generated.json", json.dumps({"parent": "builtin/generated"}))
            z.writestr("assets/minecraft/models/item/diamond_pickaxe.json",
                       json.dumps({"parent": "minecraft:item/generated",
                                   "textures": {"layer0": "minecraft:item/diamond_pickaxe"}}))
            z.writestr("assets/minecraft/items/diamond_pickaxe.json",
                       json.dumps({"model": {"type": "minecraft:model", "model": "minecraft:item/diamond_pickaxe"}}))
        self.bt._load_jar_path(jar)
        self.assertEqual(F.flat_model_status(self.item.items_dir, "diamond_pickaxe.png"), F.FLAT_OK)


if __name__ == "__main__":
    unittest.main()
