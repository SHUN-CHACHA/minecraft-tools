"""
「今あるパックを直す」で作り直す前の、元のパックの自動バックアップ（v2.1.15〜）。

【なぜこのモジュールがあるか】
「直す」で作ると、マイクラの中のそのパックを上書きする（マイクラで選び直さなくて済むように、
同じ名前のまま作り直す）。直し間違えたときに戻せるよう、上書きする前の元のパックを
ここに取っておく。

- 置き場所は BACKUP_ROOT（%APPDATA%\\OreHighlighter\\backups）。マイクラの resourcepacks には
  置かない（マイクラの一覧や「今あるパックを直す」の一覧に、本物と並んで出てしまうため）。
- パックの置き場所ごとにフォルダを分ける（同じ名前のパックが、別々のマイクラにあっても混ざらない）。
- パックごとに直近 KEEP_PER_PACK 個だけ残す（知らないうちに増え続けないように）。
- 作り直しが成功したときだけ数に入れる（失敗したら、今回取ったバックアップは消す）。
- 元のパックが消えたバックアップは、最後のバックアップから ORPHAN_KEEP_DAYS 日たったら、
  起動したときに片付ける（すぐには消さない。うっかり消したパックを戻せるように）。

Copyright (c) 2026 旬茶
Licensed under the MIT License.
"""

import datetime
import hashlib
import json
import os
import shutil
import zipfile

KEEP_PER_PACK = 5
ORPHAN_KEEP_DAYS = 30
INFO_FILE = "pack.json"

# main.py が起動時に、設定（config.json）と同じフォルダの下に決める。テストでは一時フォルダに向ける。
BACKUP_ROOT = None


def _norm(path):
    return os.path.normcase(os.path.abspath(path))


def _pack_dir(pack_path):
    """パックの置き場所（フルパス）ごとのフォルダ。名前だけで分けると、別のマイクラの同じ名前の
    パック同士が混ざるので、場所から作った短い目印を名前に付ける。"""
    name = os.path.splitext(os.path.basename(pack_path.rstrip("\\/")))[0]
    key = hashlib.sha1(_norm(pack_path).encode("utf-8")).hexdigest()[:8]
    safe = "".join(c if c not in '<>:"/\\|?*' else "_" for c in name)
    return os.path.join(BACKUP_ROOT, f"{safe}_{key}")


def make_backup(pack_path):
    """上書きする前の元のパック（zip かフォルダ）をバックアップに写す。写したファイルのパスを返す
    （元が無い・写せないときは None）。数の整理は、作り直しが成功してから commit_backup で行う。"""
    if not BACKUP_ROOT or not pack_path or not os.path.exists(pack_path):
        return None
    folder = _pack_dir(pack_path)
    os.makedirs(folder, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    dest = os.path.join(folder, f"{stamp}.zip")
    tmp = dest + ".part"
    try:
        if os.path.isfile(pack_path):
            shutil.copyfile(pack_path, tmp)
        else:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                for base, _dirs, files in os.walk(pack_path):
                    for fn in files:
                        full = os.path.join(base, fn)
                        z.write(full, os.path.relpath(full, pack_path))
        os.replace(tmp, dest)
        with open(os.path.join(folder, INFO_FILE), "w", encoding="utf-8") as f:
            json.dump({"name": os.path.splitext(os.path.basename(pack_path.rstrip("\\/")))[0],
                       "pack_path": os.path.abspath(pack_path)}, f, ensure_ascii=False)
    except Exception:
        for p in (tmp, dest):
            try:
                os.remove(p)
            except OSError:
                pass
        return None
    return dest


def discard_backup(backup_path):
    """作り直しに失敗したとき: 今回取ったバックアップを消す（数に入れない）。"""
    if not backup_path:
        return
    try:
        os.remove(backup_path)
    except OSError:
        pass
    folder = os.path.dirname(backup_path)
    if not _backup_files(folder):
        shutil.rmtree(folder, ignore_errors=True)


def commit_backup(backup_path):
    """作り直しが成功したとき: そのパックのバックアップを直近 KEEP_PER_PACK 個だけ残す。"""
    if not backup_path:
        return
    folder = os.path.dirname(backup_path)
    for old in _backup_files(folder)[KEEP_PER_PACK:]:
        try:
            os.remove(os.path.join(folder, old))
        except OSError:
            pass


def _backup_files(folder):
    """新しい順のバックアップのファイル名。"""
    try:
        names = [n for n in os.listdir(folder) if n.lower().endswith(".zip")]
    except OSError:
        return []
    return sorted(names, reverse=True)


def list_backups():
    """すべてのバックアップ [(パック名, 元のパックのパス, 日時, バックアップのパス)]。新しい順。"""
    if not BACKUP_ROOT or not os.path.isdir(BACKUP_ROOT):
        return []
    result = []
    for entry in os.listdir(BACKUP_ROOT):
        folder = os.path.join(BACKUP_ROOT, entry)
        try:
            with open(os.path.join(folder, INFO_FILE), "r", encoding="utf-8") as f:
                info = json.load(f)
        except Exception:
            continue
        for fn in _backup_files(folder):
            try:
                when = datetime.datetime.strptime(fn[:22], "%Y%m%d-%H%M%S-%f")
            except ValueError:
                continue
            result.append((info.get("name", entry), info.get("pack_path", ""), when, os.path.join(folder, fn)))
    result.sort(key=lambda r: r[2], reverse=True)
    return result


def prune_orphans(now=None, keep_days=None):
    """元のパックが消えた（マイクラから消した・名前を変えた・マイクラごと消した）バックアップのうち、
    最後のバックアップから keep_days 日たったものを片付ける。片付けたパックの数を返す。"""
    if not BACKUP_ROOT or not os.path.isdir(BACKUP_ROOT):
        return 0
    now = now or datetime.datetime.now()
    keep = datetime.timedelta(days=ORPHAN_KEEP_DAYS if keep_days is None else keep_days)
    removed = 0
    for entry in os.listdir(BACKUP_ROOT):
        folder = os.path.join(BACKUP_ROOT, entry)
        if not os.path.isdir(folder):
            continue
        try:
            with open(os.path.join(folder, INFO_FILE), "r", encoding="utf-8") as f:
                pack_path = json.load(f).get("pack_path", "")
        except Exception:
            continue
        if pack_path and os.path.exists(pack_path):
            continue
        newest = None
        for fn in _backup_files(folder):
            try:
                newest = datetime.datetime.strptime(fn[:22], "%Y%m%d-%H%M%S-%f")
                break
            except ValueError:
                continue
        if newest is None or now - newest >= keep:
            shutil.rmtree(folder, ignore_errors=True)
            removed += 1
    return removed

