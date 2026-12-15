"""
アイテムの「仕上げ」（v2.4.2 より後の版〜）: 色（フルカラー／32色）と、側面（厚み）のあり／なし。

【なぜ要るか】
マイクラは、手に持ったときやトーテムが発動したときなどに、アイテムの絵を「厚みのある形」で表示する。
厚みの側面は、絵の輪郭の1ピクセルずつの色をそのまま奥へ引き伸ばして作られる。
マイクラ本体の絵は 16×16・10色前後で、輪郭の色もそろっているので側面はきれいに見えるが、
写真や色鉛筆風の大きな絵は輪郭の色が1ピクセルごとに違う（背景を切り抜いたときの白っぽいふちも残る）ため、
側面が横じまになる。

- 側面あり（初めの値）: 大きくて輪郭の色がバラバラな絵だけ、輪郭を「近くの色をぼかして少し暗くした色」に
  塗り直し（元の輪郭の2px）、外側に同じ色の縁を1px足す（smooth_edges）。側面がなめらかな色の帯になる。
  64px 以下の絵（ドット絵）と、輪郭の色がもともとそろっている絵には何もしない（edge_fix_reason）。
  透明な部分が無い四角い絵は、四角い形のまま、いちばん外側の1pxだけを整える（_smooth_square_frame）。
- 側面なし: 表と裏の面だけのモデル（models/item/<名前>.json）をパックに入れ、厚みのない板にする（flat_model）。
  手に持ったときの角度・大きさは、マイクラ本体のモデルから読み取ってそのまま使う。
  引き具合や時間で絵が変わる弓・時計などは、モデルが特別なので選べない（flat_model_status）。
- 32色: 面積の小さい色（口の赤など）も残るよう、色の種類がかたよらないように32色を選んで減らす（reduce_colors）。
  色を混ぜて見せる点々（ディザ）は使わない（点々がまた横じまの元になるため）。

元の画像は書き換えない。パックを作るとき・プレビューのときに、毎回この仕上げをかける
（あとから「フルカラー」「側面あり」に戻しても、絵は傷まない）。
exe に numpy を入れていないので、Pillow だけで書いている。

Copyright (c) 2026 旬茶
Licensed under the MIT License. 詳細は同梱の LICENSE ファイルを参照してください。
"""

import json
import os

from PIL import Image, ImageChops, ImageFilter

from i18n import tr

# --- 設定のキーと値（oreHighlighterProject.json に保存される。名前を変えないこと） ---
COLORS = "colors"
SIDES = "sides"
COLORS_FULL = "full"
COLORS_32 = "32"
SIDES_ON = "on"
SIDES_OFF = "off"
FINISH_DEFAULTS = {COLORS: COLORS_FULL, SIDES: SIDES_ON}

REDUCED_COLOR_COUNT = 32
# 縁の明るさ（近くの色に掛ける）。ゲームの中で見比べて、少し暗いほうが自然だったので 0.72（サンプル C2）。
EDGE_DARKNESS = 0.72
# これ以下の大きさの絵はドット絵として扱い、縁の処理をしない
PIXEL_ART_MAX_SIZE = 64
# 輪郭の色がこれ以下の種類なら「もともときれい」として縁の処理をしない
CLEAN_EDGE_MAX_COLORS = 12

# edge_fix_reason の戻り値
EDGE_FIXED = "fixed"
EDGE_PIXEL_ART = "pixel_art"
EDGE_CLEAN = "clean"
EDGE_EMPTY = "empty"


def normalized(cfg):
    """設定辞書から、仕上げの2つの値を（不正な値は初めの値にして）取り出す。"""
    cfg = cfg or {}
    colors = cfg.get(COLORS, COLORS_FULL)
    sides = cfg.get(SIDES, SIDES_ON)
    if colors not in (COLORS_FULL, COLORS_32):
        colors = COLORS_FULL
    if sides not in (SIDES_ON, SIDES_OFF):
        sides = SIDES_ON
    return colors, sides


def is_default(cfg):
    return normalized(cfg) == (COLORS_FULL, SIDES_ON)


# ----------------------------------------------------------------------
# 縁の処理（側面あり）
# ----------------------------------------------------------------------
def _pixels(img):
    """全ピクセルの値の並び（Pillow 14 で getdata が無くなるので、新しい名前があればそちらを使う）。"""
    flat = getattr(img, "get_flattened_data", None)
    return flat() if flat else img.getdata()


def _opaque_mask(img):
    return img.getchannel("A").point(lambda v: 255 if v > 0 else 0)


def _boundary_colors(img, mask):
    """不透明のうち、透明（または画像の外）と接しているピクセルの色の集まり。"""
    inner = mask.filter(ImageFilter.MinFilter(3))
    edge = ImageChops.subtract(mask, inner)
    w, h = img.size
    px = img.load()
    ep = edge.load()
    mp = mask.load()
    colors = set()
    for y in range(h):
        for x in range(w):
            if not mp[x, y]:
                continue
            if ep[x, y] or x in (0, w - 1) or y in (0, h - 1):
                colors.add(px[x, y][:3])
    return colors


def edge_fix_reason(img):
    """この絵に縁の処理をするか。EDGE_FIXED（する）/ EDGE_PIXEL_ART / EDGE_CLEAN / EDGE_EMPTY（しない）。"""
    img = img.convert("RGBA")
    if max(img.size) <= PIXEL_ART_MAX_SIZE:
        return EDGE_PIXEL_ART
    mask = _opaque_mask(img)
    if mask.getbbox() is None:
        return EDGE_EMPTY
    if len(_boundary_colors(img, mask)) <= CLEAN_EDGE_MAX_COLORS:
        return EDGE_CLEAN
    return EDGE_FIXED


def _touches_border(mask):
    box = mask.getbbox()
    if box is None:
        return False
    w, h = mask.size
    return box[0] == 0 or box[1] == 0 or box[2] == w or box[3] == h


def smooth_edges(img, darkness=EDGE_DARKNESS):
    """
    輪郭（元の外側2px）と、その外側に足す1pxを、近くの絵の色をぼかして混ぜ、少し暗くした色で塗る。
    近くの色は、輪郭から3px内側の色だけから作る（白っぽいふちの色を拾わないように）。
    絵が画像の端に触れているときは、まわりに2pxの透明な余白を足してから処理する
    （そのままでは、切れた部分の外側に縁を足す場所がないため）。
    """
    img = img.convert("RGBA")
    mask = _opaque_mask(img)
    if mask.getbbox() is None:
        return img
    if img.getchannel("A").getextrema()[0] == 255:
        return _smooth_square_frame(img, darkness)
    if _touches_border(mask):
        w, h = img.size
        padded = Image.new("RGBA", (w + 4, h + 4), (0, 0, 0, 0))
        padded.paste(img, (2, 2))
        img = padded
        mask = _opaque_mask(img)

    ring = ImageChops.subtract(mask.filter(ImageFilter.MaxFilter(3)), mask)
    inner2 = mask.filter(ImageFilter.MinFilter(5))
    band = ImageChops.lighter(ring, ImageChops.subtract(mask, inner2))

    blur = ImageFilter.GaussianBlur(6)
    rgb = img.convert("RGB")
    black = Image.new("RGB", img.size, (0, 0, 0))
    # 内側の色（主に使う）と、細い部分で内側が無いときの予備（絵全体の色）
    inner3 = mask.filter(ImageFilter.MinFilter(7))
    sources = []
    for weight in (inner3, mask):
        sources.append((Image.composite(rgb, black, weight).filter(blur).load(),
                        weight.filter(blur).load()))

    out = img.copy()
    op = out.load()
    bp = band.load()
    w, h = out.size
    for y in range(h):
        for x in range(w):
            if not bp[x, y]:
                continue
            color = None
            for cp, wp in sources:
                weight = wp[x, y]
                if weight >= 8:
                    r, g, b = cp[x, y]
                    color = tuple(min(255, int(c * 255 / weight * darkness)) for c in (r, g, b))
                    break
            if color is None:
                color = tuple(int(c * darkness) for c in op[x, y][:3])
            op[x, y] = color + (255,)
    return out


def _smooth_square_frame(img, darkness):
    """
    透明な部分が無い四角い絵（地図や絵画のように、わざと四角くしたい絵）のとき。
    余白も縁も足さず（四角い形のまま）、側面の色の元になる、いちばん外側の1pxだけを近くの色に整える。
    """
    w, h = img.size
    blurred = img.convert("RGB").filter(ImageFilter.GaussianBlur(6)).load()
    out = img.copy()
    op = out.load()
    for y in range(h):
        for x in range(w):
            if x in (0, w - 1) or y in (0, h - 1):
                op[x, y] = tuple(min(255, int(c * darkness)) for c in blurred[x, y]) + (255,)
    return out


# ----------------------------------------------------------------------
# 32色に減らす
# ----------------------------------------------------------------------
def _farthest_colors(candidates, k):
    """候補の色から、互いになるべく遠い色を k 個選ぶ（面積の小さい色も選ばれやすい）。"""
    chosen = [candidates[0]]
    dist = [sum((a - b) ** 2 for a, b in zip(c, chosen[0])) for c in candidates]
    while len(chosen) < min(k, len(candidates)):
        i = max(range(len(candidates)), key=dist.__getitem__)
        chosen.append(candidates[i])
        c0 = candidates[i]
        dist = [min(d, sum((a - b) ** 2 for a, b in zip(c, c0))) for c, d in zip(candidates, dist)]
    return chosen


def reduce_colors(img, count=REDUCED_COLOR_COUNT, iterations=15):
    """不透明な部分の色を count 色に減らす（ディザなし）。透明な部分は透明のまま。"""
    img = img.convert("RGBA")
    alpha = img.getchannel("A")
    opaque = [p[:3] for p in _pixels(img) if p[3] > 0]
    if len(set(opaque)) <= count:
        return img.copy()
    # 似た色を箱にまとめ、箱ごとの平均の色と数で計算する（全ピクセルで計算すると遅いため）
    boxes = {}
    for r, g, b in opaque:
        key = (r >> 3, g >> 3, b >> 3)
        s = boxes.get(key)
        if s is None:
            boxes[key] = [r, g, b, 1]
        else:
            s[0] += r
            s[1] += g
            s[2] += b
            s[3] += 1
    items = [((s[0] / s[3], s[1] / s[3], s[2] / s[3]), s[3]) for s in boxes.values()]
    items.sort(key=lambda it: -it[1])
    colors = [c for c, _n in items]
    centers = [list(c) for c in _farthest_colors(colors, count)]
    for _ in range(iterations):
        sums = [[0.0, 0.0, 0.0, 0] for _c in centers]
        for c, n in items:
            best = min(range(len(centers)),
                       key=lambda j: (c[0] - centers[j][0]) ** 2 + (c[1] - centers[j][1]) ** 2
                       + (c[2] - centers[j][2]) ** 2)
            s = sums[best]
            s[0] += c[0] * n
            s[1] += c[1] * n
            s[2] += c[2] * n
            s[3] += n
        for j, s in enumerate(sums):
            if s[3]:
                centers[j] = [s[0] / s[3], s[1] / s[3], s[2] / s[3]]
    flat = []
    for c in centers:
        flat += [max(0, min(255, round(v))) for v in c]
    flat += flat[:3] * (256 - len(centers))
    pal = Image.new("P", (1, 1))
    pal.putpalette(flat)
    reduced = img.convert("RGB").quantize(palette=pal, dither=Image.Dither.NONE).convert("RGB")
    out = reduced.convert("RGBA")
    out.putalpha(alpha)
    return out


# ----------------------------------------------------------------------
# まとめて仕上げる
# ----------------------------------------------------------------------
def apply_finish(img, cfg):
    """設定どおりに仕上げた画像と、縁の処理の結果（EDGE_* か、側面なしなら None）を返す。
    側面ありなら縁を整えてから色を減らす（縁の色も32色の中に入る）。"""
    colors, sides = normalized(cfg)
    img = img.convert("RGBA")
    reason = None
    if sides == SIDES_ON:
        reason = edge_fix_reason(img)
        if reason == EDGE_FIXED:
            img = smooth_edges(img)
    if colors == COLORS_32:
        img = reduce_colors(img)
    return img, reason


def finish_message(cfg, reason):
    """プレビューの下に出す一文。"""
    _colors, sides = normalized(cfg)
    if sides == SIDES_OFF:
        return tr("側面：なし（表と裏だけの、厚みのない板になります）")
    if reason == EDGE_FIXED:
        return tr("側面：輪郭をなめらかな色に整えました（手に持ったときの横じまを防ぎます）")
    if reason == EDGE_PIXEL_ART:
        return tr("側面：ドット絵なので、マイクラの標準どおりに表示します")
    if reason == EDGE_CLEAN:
        return tr("側面：輪郭がきれいなので、マイクラの標準どおりに表示します")
    return ""


# ----------------------------------------------------------------------
# 側面なしのモデル
# ----------------------------------------------------------------------
FLAT_OK = "ok"
FLAT_NO_MODELS = "no_models"     # マイクラ本体のモデルが読み込まれていない（jar 以外から読み込んだ）
FLAT_SPECIAL = "special"         # 弓・時計など、モデルが特別なアイテム

_GENERATED_ROOTS = ("builtin/generated", "minecraft:builtin/generated")


def _strip_ns(name):
    return name.split(":", 1)[1] if ":" in name else name


def models_dir_for(items_dir):
    """.../assets/minecraft/textures/item から .../assets/minecraft を求める。"""
    if not items_dir:
        return None
    return os.path.dirname(os.path.dirname(os.path.normpath(items_dir)))


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _resolve_model(minecraft_dir, model_name):
    """モデルの親をたどり、(根が builtin/generated か, display, gui_light, 自分のモデル) を返す。"""
    display = {}
    gui_light = None
    own = None
    name = model_name
    for _ in range(10):
        if _strip_ns(name) in ("builtin/generated",):
            return True, display, gui_light, own
        path = os.path.join(minecraft_dir, "models", *(_strip_ns(name) + ".json").split("/"))
        data = _read_json(path)
        if data is None:
            return False, display, gui_light, own
        if own is None:
            own = data
        for k, v in (data.get("display") or {}).items():
            display.setdefault(k, v)
        if gui_light is None and data.get("gui_light"):
            gui_light = data["gui_light"]
        parent = data.get("parent")
        if not parent:
            return False, display, gui_light, own
        name = parent
    return False, display, gui_light, own


def flat_model_status(items_dir, filename):
    """このアイテムで「側面なし」を選べるか（FLAT_OK / FLAT_NO_MODELS / FLAT_SPECIAL）。"""
    return _flat_model(items_dir, filename)[0]


def _flat_model(items_dir, filename):
    minecraft_dir = models_dir_for(items_dir)
    stem = os.path.splitext(filename)[0]
    if not minecraft_dir or not os.path.isdir(os.path.join(minecraft_dir, "models", "item")):
        return FLAT_NO_MODELS, None
    model_name = "item/" + stem
    # 1.21.4〜: items/<名前>.json が、ふつうのモデル1つを指しているときだけ（弓・時計などは条件で切り替わる）
    items_def_dir = os.path.join(minecraft_dir, "items")
    if os.path.isdir(items_def_dir):
        definition = _read_json(os.path.join(items_def_dir, stem + ".json"))
        model = (definition or {}).get("model") or {}
        if _strip_ns(model.get("type", "")) != "model" or _strip_ns(model.get("model", "")) != model_name:
            return FLAT_SPECIAL, None
    generated, display, gui_light, own = _resolve_model(minecraft_dir, model_name)
    if not generated or own is None or own.get("overrides"):
        return FLAT_SPECIAL, None
    textures = own.get("textures") or {}
    if set(textures) != {"layer0"}:
        return FLAT_SPECIAL, None  # 何枚も重ねる絵（革の防具・ポーションなど）
    layer0 = textures["layer0"]
    if _strip_ns(layer0) != "item/" + stem:
        return FLAT_SPECIAL, None  # 別の名前の絵を使っているモデル
    model = {
        "textures": {"layer0": layer0, "particle": layer0},
        # マイクラ本体と同じ厚み（z 7.5〜8.5）のまま、表と裏の面だけを作る（側面は作らない）
        "elements": [{
            "from": [0, 0, 7.5],
            "to": [16, 16, 8.5],
            "faces": {
                "south": {"uv": [0, 0, 16, 16], "texture": "#layer0"},
                "north": {"uv": [16, 0, 0, 16], "texture": "#layer0"},
            },
        }],
        "display": display,
    }
    if gui_light:
        model["gui_light"] = gui_light
    return FLAT_OK, model


def flat_model(items_dir, filename):
    """「側面なし」のモデル（辞書）。選べないアイテムなら None。"""
    status, model = _flat_model(items_dir, filename)
    return model if status == FLAT_OK else None


def flat_status_message(status):
    if status == FLAT_NO_MODELS:
        return tr("「側面なし」は、「読み込み」タブで使うマイクラを選ぶと選べるようになります")
    if status == FLAT_SPECIAL:
        return tr("このアイテムは形が特別なので、「側面なし」は選べません")
    return ""
