"""
生成するリソースパックの pack.mcmeta に書く「対応するリソースパック形式」の範囲。

Minecraft 1.21.9 以降の形式（min_format / max_format）。マイクラ本体の形式が
この範囲の外だと、リソースパック画面で「古いバージョン用」「新しいバージョン用」と
警告が出る（読み込むには確認が要る）。

実機の jar の version.json で確認した値（2026-12-10）:
  26.1.2 = 84.0 / 26.2 = 88.0 / 26.3 = 97.1 / 26.4 = 104.0

v2.1.7 までは max_format を [100, 0] にしていたため、26.4 では「古いバージョン用」と
表示されていた。このツールが差し替える鉱石・アイテム・HUD のテクスチャは
26.2〜26.4 でパスが変わっていない（実機の jar で比較済み）ので、上限は大きめに取り、
マイクラを新しくするたびに警告が出ないようにしておく。
もし将来、テクスチャのパスが変わるバージョンが出たら、ここで上限を絞ること。

Copyright (c) 2026 旬茶
Licensed under the MIT License.
"""

PACK_MIN_FORMAT = [75, 0]
PACK_MAX_FORMAT = [999, 0]


def pack_section(description):
    """pack.mcmeta の "pack" 部分を返す。"""
    return {
        "description": description,
        "min_format": list(PACK_MIN_FORMAT),
        "max_format": list(PACK_MAX_FORMAT),
    }
