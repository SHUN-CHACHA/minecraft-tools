"""
アプリのデータ（設定・バックアップ・言語パック）を置くフォルダの場所（v2.3.1〜）。

- 置き場所は %APPDATA%\\PrismOre（Windows 以外は ~/PrismOre）。
- v2.3.0 までは「OreHighlighter」という名前で、%APPDATA%\\OreHighlighter に置いていた
  （Modrinth に同じ名前のリソースパックがあったため、Prism Ore に名前を変えた）。
  新しいフォルダがまだ無く、古いフォルダがあるときは、この module を読み込んだときに一度だけ
  古いフォルダの中身を新しいフォルダへコピーする（古いフォルダは消さずに残す）。
- 言語の設定はアプリの一番初めに読むので、ほかの module より先にここで引き継ぐ。
- テストでは環境変数 PRISMORE_NO_MIGRATE を立てて、手元のPCのフォルダをコピーしないようにする。

Copyright (c) 2026 旬茶
Licensed under the MIT License.
"""
import os
import shutil

APP_DIR_NAME = "PrismOre"
LEGACY_DIR_NAME = "OreHighlighter"
ENV_NO_MIGRATE = "PRISMORE_NO_MIGRATE"


def appdata_root():
    return os.environ.get("APPDATA") or os.path.expanduser("~")


USER_DATA_DIR = os.path.join(appdata_root(), APP_DIR_NAME)
LEGACY_USER_DATA_DIR = os.path.join(appdata_root(), LEGACY_DIR_NAME)


def migrate_legacy_user_data(new_dir=None, old_dir=None):
    """古いフォルダ（OreHighlighter）の中身を新しいフォルダ（PrismOre）へコピーする。

    新しいフォルダがもうあるとき・古いフォルダが無いときは何もしない。
    コピーしたら True。失敗しても止まらず False を返す（その場合は新しいフォルダで最初から使う）。
    """
    new_dir = new_dir or USER_DATA_DIR
    old_dir = old_dir or LEGACY_USER_DATA_DIR
    if os.path.exists(new_dir) or not os.path.isdir(old_dir):
        return False
    try:
        shutil.copytree(old_dir, new_dir)
        return True
    except OSError:
        shutil.rmtree(new_dir, ignore_errors=True)
        return False


if not os.environ.get(ENV_NO_MIGRATE):
    migrate_legacy_user_data()
