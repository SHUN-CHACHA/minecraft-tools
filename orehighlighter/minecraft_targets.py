"""
「使うマイクラ」の候補を探す（v2.1.7〜）。

それまでは「読み込みタブでjarを探す」「出力設定タブでPrismインスタンスを検出する」
の2か所で、同じマイクラを別々の画面・別々のボタンで選ばせていた。
このモジュールは、このPCにあるマイクラを1つの一覧にまとめて返す。
1つ選ぶだけで「テクスチャの読み込み元（そのバージョンのjar）」と
「出力先（そのマイクラの resourcepacks フォルダ）」の両方が決まる。

探す場所:
  - Prism Launcher の各インスタンス
      名前は instance.cfg の name=、バージョンは mmc-pack.json の net.minecraft。
      jar は Prism の共有キャッシュ libraries/com/mojang/minecraft/<v>/minecraft-<v>-client.jar
      （インスタンスを一度も起動していないと、まだ無いことがある）
  - 公式ランチャー（%APPDATA%\\.minecraft）
      versions/<v>/<v>.jar のうち、正式版（26.3 や 1.20.1 のような番号だけの名前）。
      リソースパックは全バージョン共通の .minecraft/resourcepacks。

UI（PyQt）には一切触れない純粋関数だけを置く（launcher_scan.py と同じ方針）。

Copyright (c) 2026 旬茶
Licensed under the MIT License.
"""
from i18n import tr
import json
import os
import re
import sys
from dataclasses import dataclass
from typing import Optional

from launcher_scan import _prism_search_roots

RELEASE_VERSION_RE = re.compile(r"^\d+(\.\d+)+$")


@dataclass
class MinecraftTarget:
    kind: str                 # "prism" / "official"
    name: str                 # インスタンス名（公式ランチャーは "公式ランチャー"）
    version: Optional[str]    # "26.3" など。分からなければ None
    game_dir: str             # minecraft（.minecraft）フォルダ
    jar_path: Optional[str]   # 実在するときだけ。無ければ None

    @property
    def resourcepacks_dir(self):
        return os.path.join(self.game_dir, "resourcepacks")

    @property
    def key(self):
        """設定ファイルに覚えておくための識別子。"""
        return f"{self.kind}|{os.path.normcase(os.path.normpath(self.game_dir))}|{self.version or ''}"

    @property
    def short_label(self):
        """出力先の説明などに使う短い名前。例: 「サバイバル 26.3」「公式ランチャー」"""
        return self.name

    @property
    def label(self):
        """一覧に出す表示名。"""
        version = self.version or tr("バージョン不明")
        if self.kind == "prism":
            text = tr("{0}（Prism Launcher・{1}）", self.name, version)
        else:
            text = tr("{0}（{1}）", self.name, version)
        if not self.jar_path:
            text += tr("　※jar未ダウンロード")
        return text


def version_sort_key(version):
    """"26.3" > "26.2.1" > "1.20.1" の順に並べるためのキー（新しいほど大きい）。"""
    if not version:
        return ()
    return tuple(int(n) for n in re.findall(r"\d+", version))


def _read_instance_name(inst_path, fallback):
    cfg = os.path.join(inst_path, "instance.cfg")
    try:
        with open(cfg, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("name="):
                    name = line[len("name="):].strip()
                    return name or fallback
    except OSError:
        pass
    return fallback


def _read_instance_version(inst_path):
    pack = os.path.join(inst_path, "mmc-pack.json")
    try:
        with open(pack, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    for comp in data.get("components", []):
        if comp.get("uid") == "net.minecraft":
            return comp.get("version")
    return None


def find_prism_targets(prism_roots=None):
    roots = prism_roots if prism_roots is not None else _prism_search_roots()
    results = []
    seen = set()
    for root in roots:
        instances_dir = os.path.join(root, "instances")
        if not os.path.isdir(instances_dir):
            continue
        try:
            folder_names = sorted(os.listdir(instances_dir))
        except OSError:
            continue
        for folder in folder_names:
            inst_path = os.path.join(instances_dir, folder)
            game_dir = os.path.join(inst_path, "minecraft")
            if not os.path.isdir(game_dir):
                game_dir = os.path.join(inst_path, ".minecraft")
            if not os.path.isdir(game_dir):
                continue
            norm = os.path.normcase(os.path.normpath(game_dir))
            if norm in seen:
                continue
            seen.add(norm)

            version = _read_instance_version(inst_path)
            jar = None
            if version:
                for candidate in (
                    os.path.join(root, "libraries", "com", "mojang", "minecraft",
                                 version, f"minecraft-{version}-client.jar"),
                    os.path.join(game_dir, "versions", version, f"{version}.jar"),
                ):
                    if os.path.isfile(candidate):
                        jar = candidate
                        break
            results.append(MinecraftTarget(
                kind="prism",
                name=_read_instance_name(inst_path, folder),
                version=version,
                game_dir=game_dir,
                jar_path=jar,
            ))
    return results


def find_official_targets(appdata=None):
    if appdata is None:
        appdata = os.environ.get("APPDATA") if sys.platform == "win32" else None
    if not appdata:
        return []
    game_dir = os.path.join(appdata, ".minecraft")
    versions_dir = os.path.join(game_dir, "versions")
    try:
        names = os.listdir(versions_dir)
    except OSError:
        return []
    results = []
    for name in names:
        if not RELEASE_VERSION_RE.match(name):
            continue  # forge・fabric・スナップショットなどは「その他の場所から探す」で
        jar = os.path.join(versions_dir, name, f"{name}.jar")
        if os.path.isfile(jar):
            results.append(MinecraftTarget(
                kind="official", name=tr("公式ランチャー"), version=name,
                game_dir=game_dir, jar_path=jar,
            ))
    results.sort(key=lambda t: version_sort_key(t.version), reverse=True)
    return results


def find_minecraft_targets(appdata=None, prism_roots=None):
    """このPCのマイクラを、選びやすい順（Prismは新しいバージョン順→公式ランチャー）で返す。"""
    prism = find_prism_targets(prism_roots)
    prism.sort(key=lambda t: (version_sort_key(t.version), t.name), reverse=True)
    return prism + find_official_targets(appdata)
