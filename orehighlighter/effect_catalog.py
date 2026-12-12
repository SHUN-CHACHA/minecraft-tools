"""
エフェクトの定義を1箇所にまとめたモジュール（UI非依存）。

【なぜこのモジュールがあるか】
以前は、ブロックエフェクトタブとアイテムテクスチャ編集タブがそれぞれ独自に
EFFECT_NAMES と _generate_frames_for() を持っていた。その結果:

  - 同じ効果なのに名前が違った
    （ブロック「レインボーのみ（斜めグラデーション）」／アイテム「レインボー（斜めグラデーション）」）
  - ブロック側に後から追加した斜めグラデーションの「帯の本数」「透過度」が
    アイテム側に反映されておらず、機能差が生まれていた
  - アイテム側では枠線系のエフェクトがまるごと使えなかった
    （v2.1.3 で使えるようにしたが、v2.1.11 からは見た目の理由でブロック専用に戻した。
      ITEM_EFFECT_KEYS の説明を参照）

これらを避けるため、エフェクトの一覧・パラメータ・フレーム生成をここに集約し、
両タブは effect_ui.EffectSettingsPanel を通してこのモジュールだけを見る。

【最重要：保存される値は「内部キー」】
設定ファイル(config.json)と配布パックの oreHighlighterProject.json に保存されるのは、
表示名ではなく下の内部キー（"rainbow_outline" など）。表示名はいつでも自由に
変えてよいが、内部キーは絶対にリネームしないこと（過去に保存されたデータが読めなくなる）。

過去のバージョンは表示名そのものを保存していたため、LEGACY_NAME_TO_KEY で
内部キーへ読み替える。読み込み時は必ず normalize_effect() を通すこと。

Copyright (c) 2026 旬茶
Licensed under the MIT License.
"""

from i18n import tr
from texture_effects import (
    rainbow_frames, blink_frames, outline_frames, outline_rainbow_frames,
    rainbow_and_outline_frames, rainbow_gradient_frames, combined_frames,
)

# --- 内部キー（設定ファイルに保存される値。絶対にリネームしないこと） ---
NONE = "none"
RAINBOW_OUTLINE = "rainbow_outline"
RAINBOW = "rainbow"
RAINBOW_GRADIENT = "rainbow_gradient"
OUTLINE = "outline"
OUTLINE_RAINBOW = "outline_rainbow"
BLINK = "blink"

# --- 「中身の光り方」と「枠線」（v2.1.13〜） ---
# エフェクトは「中身（ブロックの絵そのもの）の変え方」と「枠線の付け方」の組み合わせ。
# 画面ではこの2つを別々に選ぶ。保存する値は今まで通り1つの内部キー(effect)で、
#   - v2.1.12 までにあった6つの組み合わせ → 今までの内部キー（古い版でも読める）
#   - それ以外の組み合わせ → "中身+枠線"（例 "blink+color"）
# にする（join_effect / split_effect）。
BODY_PLAIN = "plain"            # そのまま（元の絵）
BODY_RAINBOW = "rainbow"        # レインボー（色相が回る）
BODY_GRADIENT = "rainbow_gradient"  # 斜めグラデ
BODY_BLINK = "blink"            # 点滅（暗くなったり明るくなったり）
BODY_KEYS = [BODY_PLAIN, BODY_RAINBOW, BODY_GRADIENT, BODY_BLINK]

BORDER_NONE = "none"
BORDER_COLOR = "color"              # 好きな色の枠線（ずっと出ている）
BORDER_COLOR_BLINK = "color_blink"  # 好きな色の枠線が付いたり消えたり
BORDER_RAINBOW = "rainbow"          # 枠線の色が虹色に変わっていく
BORDER_KEYS = [BORDER_NONE, BORDER_COLOR, BORDER_COLOR_BLINK, BORDER_RAINBOW]

BODY_NAMES = {
    BODY_PLAIN: tr("そのまま"),
    BODY_RAINBOW: tr("レインボー"),
    BODY_GRADIENT: tr("レインボー（斜めグラデ）"),
    BODY_BLINK: tr("点滅"),
}
BORDER_NAMES = {
    BORDER_NONE: tr("なし"),
    BORDER_COLOR: tr("好きな色"),
    BORDER_COLOR_BLINK: tr("好きな色（点滅）"),
    BORDER_RAINBOW: tr("レインボー"),
}

# 今までの内部キー ⇔ (中身, 枠線)
_LEGACY_PARTS = {
    NONE: (BODY_PLAIN, BORDER_NONE),
    RAINBOW_OUTLINE: (BODY_RAINBOW, BORDER_RAINBOW),
    RAINBOW: (BODY_RAINBOW, BORDER_NONE),
    RAINBOW_GRADIENT: (BODY_GRADIENT, BORDER_NONE),
    OUTLINE: (BODY_PLAIN, BORDER_COLOR_BLINK),
    OUTLINE_RAINBOW: (BODY_PLAIN, BORDER_RAINBOW),
    BLINK: (BODY_BLINK, BORDER_NONE),
}
_PARTS_TO_LEGACY = {parts: key for key, parts in _LEGACY_PARTS.items()}


def join_effect(body, border):
    """(中身, 枠線) を保存用の内部キーにする。"""
    return _PARTS_TO_LEGACY.get((body, border)) or f"{body}+{border}"


def split_effect(key):
    """内部キーを (中身, 枠線) に分ける。分からないキーは None。"""
    if key in _LEGACY_PARTS:
        return _LEGACY_PARTS[key]
    if isinstance(key, str) and "+" in key:
        body, _, border = key.partition("+")
        if body in BODY_KEYS and border in BORDER_KEYS:
            return body, border
    return None


_SHORT_BODY = {BODY_RAINBOW: tr("レインボー"), BODY_GRADIENT: tr("斜めグラデ"), BODY_BLINK: tr("点滅")}
_SHORT_BORDER = {BORDER_COLOR: tr("好きな色"), BORDER_COLOR_BLINK: tr("好きな色・点滅"), BORDER_RAINBOW: tr("レインボー")}


def _combo_name(body, border):
    border_part = tr("枠線（{0}）", _SHORT_BORDER[border])
    if body == BODY_PLAIN:
        return border_part
    return tr("{0}＋{1}", _SHORT_BODY[body], border_part)


# --- 表示名（UIに出る文字列。内部キーと分離してあるので自由に変更してよい） ---
DISPLAY_NAMES = {
    NONE: tr("なし（静止画）"),
    RAINBOW_OUTLINE: tr("レインボー＋枠線"),
    RAINBOW: tr("レインボー"),
    RAINBOW_GRADIENT: tr("レインボー（斜めグラデ）"),
    OUTLINE: tr("枠線（好きな色・点滅）"),
    OUTLINE_RAINBOW: tr("枠線（レインボー）"),
    BLINK: tr("点滅"),
}

# ブロックは必ず何らかのエフェクトを付ける前提なので「なし」（そのまま＋枠線なし）を持たない。
# 並びは 中身 → 枠線 の順（画面の2つの一覧と同じ順）。
BLOCK_EFFECT_KEYS = [
    join_effect(body, border)
    for body in BODY_KEYS for border in BORDER_KEYS
    if (body, border) != (BODY_PLAIN, BORDER_NONE)
]
for _key in BLOCK_EFFECT_KEYS:
    if _key not in DISPLAY_NAMES:
        DISPLAY_NAMES[_key] = _combo_name(*split_effect(_key))
# v2.1.12 までの6つ（かんたんモードの見本やテストで使う）
LEGACY_BLOCK_EFFECT_KEYS = [
    RAINBOW_OUTLINE, RAINBOW, RAINBOW_GRADIENT, OUTLINE, OUTLINE_RAINBOW, BLINK,
]
# アイテムは「外部PNGに差し替えるだけでエフェクトは付けない」があり得るので「なし」を持つ。
# 枠線系（レインボー＋枠線・枠線・枠線（レインボー））はブロック専用（v2.1.11〜）。
# 枠線は 16×16 の画像の外周に描くため、剣などのアイテムでは絵の周りに
# 四角い枠が浮いて見えてしまう。
ITEM_EFFECT_KEYS = [NONE, RAINBOW, RAINBOW_GRADIENT, BLINK]

# 以前（v2.1.3〜v2.1.10）のアイテム設定に枠線系が保存されていたときの置き換え先。
# 読み込み時に normalize_item_settings() で使う。
ITEM_EFFECT_REPLACEMENTS = {
    RAINBOW_OUTLINE: RAINBOW,
    OUTLINE: NONE,
    OUTLINE_RAINBOW: NONE,
}

# --- 旧バージョンが保存していた表示名 → 内部キー ---
# ブロック側とアイテム側で表記が違ったものも、同じ内部キーに寄せる。
LEGACY_NAME_TO_KEY = {
    # ブロックエフェクトタブの旧表示名
    "レインボー + 枠線": RAINBOW_OUTLINE,
    "レインボーのみ": RAINBOW,
    "レインボーのみ（斜めグラデーション）": RAINBOW_GRADIENT,
    "枠線のみ": OUTLINE,
    "枠線のみ（レインボー）": OUTLINE_RAINBOW,
    "点滅": BLINK,
    "枠線": OUTLINE,  # v2.1.12 までの「枠線」の表示名
    # アイテムテクスチャ編集タブの旧表示名（「レインボーのみ」「点滅」は共通）
    "なし（静止画のみ）": NONE,
    "レインボー（斜めグラデーション）": RAINBOW_GRADIENT,
}

# 表示名→キーの逆引き（現行の表示名が保存されていた場合の保険）
_DISPLAY_TO_KEY = {name: key for key, name in DISPLAY_NAMES.items()}

# --- パラメータの既定値（ブロック・アイテム共通） ---
DEFAULT_EFFECT_SETTINGS = {
    "frame_count": 16,
    "frametime": 2,
    "thickness": 1,
    "border_saturation": 0.7,
    "border_brightness": 0.7,
    "dark_factor": 0.35,
    "border_color": "#ff3c3c",     # 「枠線」（固定色）の枠線色。#RRGGBB形式
    "gradient_band_count": 3,      # 「レインボー（斜めグラデ）」の帯の本数
    "gradient_transparency": 0.4,  # 同上。虹色に元の絵をどれだけ透けさせるか(0=不透明, 1=元の絵そのまま)
}

DEFAULT_BLOCK_SETTINGS = dict(DEFAULT_EFFECT_SETTINGS, effect=RAINBOW_OUTLINE)
DEFAULT_ITEM_SETTINGS = dict(DEFAULT_EFFECT_SETTINGS, effect=NONE)

# --- どのエフェクトがどのパラメータを使うか（UIの有効/無効の判定に使う） ---
# 中身と枠線の組み合わせから決める。
_ALL_KEYS = [NONE] + BLOCK_EFFECT_KEYS


def _keys_where(test):
    return {k for k in _ALL_KEYS if test(*split_effect(k))}


USES_FRAME_COUNT = _keys_where(
    lambda body, border: body in (BODY_RAINBOW, BODY_GRADIENT) or border == BORDER_RAINBOW)
USES_THICKNESS = _keys_where(lambda body, border: border != BORDER_NONE)
# 枠線の色を「毎フレームの色相」から自動計算する＝彩度・明るさで調整するもの
USES_BORDER_HSV = _keys_where(lambda body, border: border == BORDER_RAINBOW)
# 枠線の色が変化しない＝固定色を選ぶもの
USES_BORDER_COLOR = _keys_where(lambda body, border: border in (BORDER_COLOR, BORDER_COLOR_BLINK))
USES_GRADIENT = _keys_where(lambda body, border: body == BODY_GRADIENT)
USES_DARK_FACTOR = _keys_where(lambda body, border: body == BODY_BLINK)


def is_animated(key):
    """コマが2つ以上になるか（「枠線（好きな色）」だけのときは1コマの静止画）。"""
    parts = split_effect(key)
    return bool(parts) and parts not in ((BODY_PLAIN, BORDER_NONE), (BODY_PLAIN, BORDER_COLOR))


def uses_interpolation(key):
    """マイクラでコマの間をなめらかにつなぐか。中身が点滅するものは、
    なめらかにすると点滅に見えないのでつながない（以前の「点滅」と同じ）。"""
    parts = split_effect(key)
    return not (parts and parts[0] == BODY_BLINK)


def normalize_effect(value, default=None):
    """保存されていた effect の値を内部キーに正規化する。

    受け付けるもの:
      - 内部キー（現行）
      - 旧バージョンの表示名（ブロック側・アイテム側どちらの表記でも可）
      - 現行の表示名（保険）
    どれにも当てはまらなければ default を返す。
    """
    if value in DISPLAY_NAMES:
        return value
    if value in LEGACY_NAME_TO_KEY:
        return LEGACY_NAME_TO_KEY[value]
    if value in _DISPLAY_TO_KEY:
        return _DISPLAY_TO_KEY[value]
    return default


def normalize_settings(settings, default_effect):
    """設定辞書の "effect" をその場で内部キーに直す（辞書自体を返す）。
    デフォルトとのマージ直後に必ず通すこと。"""
    settings["effect"] = normalize_effect(settings.get("effect"), default=default_effect)
    return settings


def normalize_item_effect(value, default=NONE):
    """アイテム用に effect を内部キーへ直す。アイテムで使えない枠線系は
    ITEM_EFFECT_REPLACEMENTS で置き換える（古い config.json や配布パック用）。"""
    key = normalize_effect(value, default=default)
    key = ITEM_EFFECT_REPLACEMENTS.get(key, key)
    if key not in ITEM_EFFECT_KEYS and split_effect(key):
        # 枠線つきの組み合わせ（v2.1.13〜）は、中身の光り方だけを残す
        key = join_effect(split_effect(key)[0], BORDER_NONE)
    return key if key in ITEM_EFFECT_KEYS else default


def normalize_item_settings(settings, default_effect=NONE):
    """アイテムの設定辞書の "effect" をその場で直す（辞書自体を返す）。"""
    settings["effect"] = normalize_item_effect(settings.get("effect"), default=default_effect)
    return settings


def display_name(key):
    return DISPLAY_NAMES.get(key, key)


def hex_to_rgba(hex_color, alpha=255):
    """"#RRGGBB" 形式の文字列を (r, g, b, a) タプルにする。
    不正な値なら既定の枠線色にフォールバックする（設定ファイルが壊れていても落ちないように）。"""
    value = (hex_color or "").lstrip("#")
    if len(value) != 6:
        value = DEFAULT_EFFECT_SETTINGS["border_color"].lstrip("#")
    try:
        r = int(value[0:2], 16)
        g = int(value[2:4], 16)
        b = int(value[4:6], 16)
    except ValueError:
        r, g, b = 255, 60, 60
    return (r, g, b, alpha)


def rgb_to_hex(r, g, b):
    return "#{:02x}{:02x}{:02x}".format(r, g, b)


def generate_frames(image, settings):
    """設定辞書に従ってアニメーションの各フレーム画像を作る。
    ブロック・アイテムのどちらからも同じ関数を使う（以前は別実装だった）。"""
    key = normalize_effect(settings.get("effect"), default=NONE)

    def p(name):
        return settings.get(name, DEFAULT_EFFECT_SETTINGS[name])

    if key == RAINBOW_OUTLINE:
        return rainbow_and_outline_frames(
            image,
            frame_count=p("frame_count"),
            thickness=p("thickness"),
            border_saturation=p("border_saturation"),
            border_brightness=p("border_brightness"),
        )
    if key == RAINBOW:
        return rainbow_frames(image, frame_count=p("frame_count"))
    if key == RAINBOW_GRADIENT:
        return rainbow_gradient_frames(
            image,
            frame_count=p("frame_count"),
            band_count=p("gradient_band_count"),
            reverse=True,  # 右下→左上方向（ユーザー要望の向き）
            pattern_visibility=p("gradient_transparency"),
        )
    if key == OUTLINE:
        return outline_frames(
            image,
            color=hex_to_rgba(p("border_color")),
            thickness=p("thickness"),
            frame_count=2,
        )
    if key == OUTLINE_RAINBOW:
        return outline_rainbow_frames(
            image,
            frame_count=p("frame_count"),
            thickness=p("thickness"),
            border_saturation=p("border_saturation"),
            border_brightness=p("border_brightness"),
        )
    if key == BLINK:
        return blink_frames(image, frame_count=2, dark_factor=p("dark_factor"))
    parts = split_effect(key)
    if parts and key != NONE:
        # v2.1.13 で増えた組み合わせ（今までの6つは上で今まで通りに作る）
        body, border = parts
        return combined_frames(
            image, body, border,
            frame_count=p("frame_count"),
            thickness=p("thickness"),
            border_color=hex_to_rgba(p("border_color")),
            border_saturation=p("border_saturation"),
            border_brightness=p("border_brightness"),
            dark_factor=p("dark_factor"),
            band_count=p("gradient_band_count"),
            pattern_visibility=p("gradient_transparency"),
        )
    return [image]
