"""
画面に出す文の言語の切り替え（言語パック。v2.3.0〜）

- 言語パックは「元の日本語の文 → その言語の文」の JSON。ファイル名が言語コード（例: en_us.json）。
  "_language" に、言語の一覧に出す名前（例: "English"）を書く。
- アプリに入っている言語パック: lang/ja_jp.json（日本語。元の文そのもの）と lang/en_us.json（英語）。
- 自分で足す言語パック: %APPDATA%\\OreHighlighter\\lang\\xx_xx.json。アプリに入っているものと同じ名前なら、
  こちらが優先（訳を直したいとき）。
- 訳が無い文は英語で、英語も無ければ元の日本語で出す（途中まで訳したパックでも画面が壊れない）。
- 使う言語は %APPDATA%\\OreHighlighter\\language.json に覚える（「設定を保存」でほかのPCへ渡す設定とは別）。
  画面の文の多くは起動時に作るので、切り替えは次の起動から。
- 環境変数 OREHIGHLIGHTER_LANG があれば、それを使う（テストは ja_jp に固定する）。

Copyright (c) 2026 旬茶
Licensed under the MIT License.
"""

import json
import os
import re
import sys

SOURCE_LANG = "ja_jp"
FALLBACK_LANG = "en_us"
ENV_LANG = "OREHIGHLIGHTER_LANG"
META_NAME = "_language"


def _bundled_dir():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "lang")


def _app_data_dir():
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(appdata, "OreHighlighter")


BUNDLED_DIR = _bundled_dir()
USER_DIR = os.path.join(_app_data_dir(), "lang")
SETTING_PATH = os.path.join(_app_data_dir(), "language.json")

_CODE = re.compile(r"^[a-z]{2,3}(_[a-z0-9]{2,8})?$")

_current = SOURCE_LANG
_table = {}      # 選んだ言語
_fallback = {}   # 英語


def _read_pack(path):
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}


def _pack_paths(code):
    """その言語のパック（アプリに入っているもの → 自分で足したもの の順。あとのものが優先）。"""
    return [p for p in (os.path.join(BUNDLED_DIR, code + ".json"), os.path.join(USER_DIR, code + ".json"))
            if os.path.isfile(p)]


def load_pack(code):
    table = {}
    for path in _pack_paths(code):
        data = _read_pack(path)
        if data:
            table.update({k: v for k, v in data.items() if v != ""})
    return table


def available_languages():
    """[(言語コード, 一覧に出す名前)]。日本語・英語を先に、あとは言語コード順。"""
    codes = set()
    for d in (BUNDLED_DIR, USER_DIR):
        try:
            for fn in os.listdir(d):
                code, ext = os.path.splitext(fn)
                if ext.lower() == ".json" and _CODE.match(code.lower()):
                    codes.add(code.lower())
        except OSError:
            pass
    codes.update({SOURCE_LANG, FALLBACK_LANG})
    result = []
    for code in sorted(codes, key=lambda c: (c != SOURCE_LANG, c != FALLBACK_LANG, c)):
        name = None
        for path in reversed(_pack_paths(code)):
            data = _read_pack(path) or {}
            if data.get(META_NAME):
                name = data[META_NAME]
                break
        result.append((code, name or {"ja_jp": "日本語", "en_us": "English"}.get(code, code)))
    return result


def saved_language():
    try:
        with open(SETTING_PATH, "r", encoding="utf-8") as f:
            code = json.load(f).get("language")
        if isinstance(code, str) and _CODE.match(code):
            return code
    except Exception:
        pass
    return None


def save_language(code):
    os.makedirs(os.path.dirname(SETTING_PATH), exist_ok=True)
    with open(SETTING_PATH, "w", encoding="utf-8") as f:
        json.dump({"language": code}, f, ensure_ascii=False)


def set_language(code):
    """使う言語を決める（画面の文に効くのは、このあとで作る部品から）。"""
    global _current, _table, _fallback
    code = (code or SOURCE_LANG).lower()
    if not _CODE.match(code):
        code = SOURCE_LANG
    _current = code
    _table = {} if code == SOURCE_LANG else load_pack(code)
    _fallback = {} if code in (SOURCE_LANG, FALLBACK_LANG) else load_pack(FALLBACK_LANG)


def current_language():
    return _current


def is_japanese():
    return _current == SOURCE_LANG


def tr(text, *args, **kwargs):
    """元の日本語の文 text を、今の言語にする。{0} {name} などは args / kwargs で埋める
    （訳の側の {} が壊れていても止まらないよう、そのときは元の文で埋める）。"""
    out = _table.get(text) or _fallback.get(text) or text
    if not args and not kwargs:
        return out
    try:
        return out.format(*args, **kwargs)
    except Exception:
        try:
            return text.format(*args, **kwargs)
        except Exception:
            return text


def translate_to(code, text):
    """text を、今の言語ではなく code の言語にする（言語を切り替えるときの案内用）。"""
    if (code or SOURCE_LANG) == SOURCE_LANG:
        return text
    return load_pack(code).get(text) or load_pack(FALLBACK_LANG).get(text) or text


def template(code_hint=""):
    """翻訳用のひな形（元の日本語の文 → 英語の文）。英語の文を自分の言語に書き換えて使う。"""
    en = load_pack(FALLBACK_LANG)
    ja = _read_pack(os.path.join(BUNDLED_DIR, SOURCE_LANG + ".json")) or {}
    keys = [k for k in ja if k != META_NAME] or [k for k in en if k != META_NAME]
    data = {META_NAME: code_hint or "My language"}
    for k in keys:
        data[k] = en.get(k, k)
    return data


def _initial_language():
    env = os.environ.get(ENV_LANG)
    if env:
        return env
    return saved_language() or SOURCE_LANG


set_language(_initial_language())
