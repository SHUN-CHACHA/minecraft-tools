"""
Minecraft 鉱石視認性向上ツール - GUI (PyQt6)

機能:
- テクスチャフォルダ／jarファイルから、ブロックPNGの一覧を検索・選択できる
- 「対象ブロック」として登録し、ブロックごとに個別のエフェクト（レインボー / 枠線 /
  レインボー+枠線 / 点滅）とパラメータを設定できる
- プレビュー（アニメーションGIF）で見た目を確認できる
- 登録した全ブロックをまとめてリソースパックとして生成・出力する
- 設定は終了時に自動保存、起動時に自動読み込みされる
- Prism Launcherのインスタンスを自動検出できる

このファイルの役割:
  アプリ全体の骨組み（ウィンドウ・ヘッダー・タブの組み立て）と、
  タブをまたぐ共通処理だけを持つ。各タブの中身は別モジュールにある。
    easy_mode.py         … かんたんモード（1画面でパックを作る。データはくわしく設定と共通）
    block_tab.py         … ブロックエフェクトタブ（＋リソースパックの書き出し本体）
    gui_icon_editor.py   … GUIアイコン編集タブ（体力・満腹度・防具・酸素・照準）
    item_texture_editor.py … アイテムテクスチャ編集タブ
    launcher_scan.py     … ランチャー/インスタンス探索（UI非依存の純粋関数）

  ブロックタブはパック生成の起点であり、他2タブの内容もまとめて1つのパックに
  書き出す。そのため _build_ui() の中で block_tab.bind_host(...) を呼び、
  他タブ参照・ビジーダイアログ・サマリー更新をブロックタブへ注入している。

Copyright (c) 2026 旬茶
Licensed under the MIT License. 詳細は同梱の LICENSE ファイルを参照してください。
（改変・商用利用・再配布は自由です。ただしこの著作権表示は削除しないでください）
"""

from i18n import tr
import sys
import os
import json
import zipfile
import tempfile
import shutil

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QFileDialog, QMessageBox,
    QTabWidget, QTextEdit, QDialog, QStackedWidget, QScrollArea, QMenu, QSizePolicy, QComboBox
)
from PyQt6.QtGui import QDesktopServices, QIcon
from PyQt6.QtCore import Qt, QUrl, QTimer, QProcess
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply

from block_tab import BlockEffectTab
from gui_icon_editor import GuiIconEditorTab
from item_texture_editor import ItemTextureEditorTab
from source_tab import SourceImportTab
import i18n
import app_paths
import pack_history
import ui_scale
from easy_mode import EasyModeTab, PACK_NEW as EASY_PACK_NEW, PACK_EDIT as EASY_PACK_EDIT
from ui_utils import SCROLLBAR_QSS, fix_button_widths, apply_section_headings, scroll_lists_by_pixel

CONFIG_DEFAULT_NAME = "config.json"

if getattr(sys, "frozen", False):
    # PyInstallerでexe化されている場合: sys._MEIPASS 配下の一時展開フォルダではなく、
    # 実際にexeファイルが置かれているフォルダを使う（そうしないと終了時に消えてしまう）
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

# 「前回の設定を自動的に読み込む」ための保存先。
#
# 【なぜexe本体と同じフォルダに置かないか】
# 配布はGitHubのzipで、バージョンアップのたびに「新しいzipを展開して
# 古いフォルダごと入れ替える／上書きする」という運用になりやすい。
# 自動保存先がexeと同じフォルダ（旧: APP_DIR/config.json）だと、
# 新しいzipにはconfig.jsonが含まれていないため、フォルダを丸ごと
# 入れ替えると設定が消えてしまう。
# そこで、OS標準のユーザーデータ置き場（Windowsなら %APPDATA%）に
# 保存するようにし、exe本体のフォルダとは切り離す。
# v2.3.1〜 名前を Prism Ore に変えたので %APPDATA%\\PrismOre。古い %APPDATA%\\OreHighlighter の中身は
# app_paths を読み込んだときに一度だけ引き継ぐ。
USER_DATA_DIR = app_paths.USER_DATA_DIR
AUTO_CONFIG_PATH = os.path.join(USER_DATA_DIR, "config.json")
# 新しいバージョンの案内を閉じた版を覚えておくファイル（v2.1.14〜）。
# 「設定を保存」で他のPCへ渡す config.json に混ざらないよう、別のファイルにする。
UPDATE_NOTICE_PATH = os.path.join(USER_DATA_DIR, "update_notice.json")

# v2.1.3より前は APP_DIR/config.json （exe本体と同じフォルダ）に自動保存していた。
# そちらにまだ設定が残っている場合、初回起動時に一度だけ新しい保存先へ引き継ぐ
# （_migrate_legacy_auto_config_if_needed() 参照）。
LEGACY_AUTO_CONFIG_PATH = os.path.join(APP_DIR, "config.json")


def resource_path(relative_path):
    """
    アイコンなど「exeに同梱したリソースファイル」の場所を返す。
    - 開発時（python main.py）: main.pyと同じフォルダ
    - exe化（PyInstaller --add-data で同梱）時: 一時展開フォルダ(sys._MEIPASS)
    どちらの場合でも正しいパスを返す。
    """
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(APP_DIR, relative_path)


APP_NAME = tr("Minecraft 鉱石視認性向上ツール（Prism Ore）")
APP_VERSION = "2.4.1"  # リリースごとに build_and_package.py の VERSION と合わせて更新してください
APP_COPYRIGHT = tr("Copyright (c) 2026 旬茶")
MANUAL_HTML_FILENAME = "使用マニュアル.html"

# ---- 起動時のバージョン更新確認 ----
# GitHub Releasesの最新版と現在のバージョンを比較し、新しい版があれば
# ウィンドウ上部にバナーで案内する。追加のpip依存を増やさないため、
# PyQt6に同梱のQtNetworkのみを使う。失敗（オフライン・GitHub側の問題等）は
# すべて静かに無視し、起動やその他の動作を一切妨げない。
#
# リリースは minecraft-tools モノレポに他のツール（HeadFireworkなど）と同居している。
# /releases/latest だと他ツールのリリースを返してしまうため、一覧を取得して
# タグが RELEASE_TAG_PREFIX で始まるものだけから最新版を選ぶ。
GITHUB_REPO = "SHUN-CHACHA/minecraft-tools"
RELEASE_TAG_PREFIX = "prismore-v"
# 他ツールのリリースが増えても埋もれないよう、取得件数は上限の100件にしておく。
GITHUB_RELEASES_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases?per_page=100"
GITHUB_RELEASES_PAGE_URL = f"https://github.com/{GITHUB_REPO}/releases?q={RELEASE_TAG_PREFIX}&expanded=true"
ENABLE_UPDATE_CHECK = True  # テストではFalseに差し替えてネットワークアクセスを止める
# 案内の「ダウンロードページを開く」で開くページ（v2.1.14〜）。
# 以前は GitHub のリリースページを開いていたが、ツールの案内は GitHub の画面を見せず、
# 大きなダウンロードボタンと更新履歴がある紹介ページに寄せる。
DOWNLOAD_PAGE_URL = "https://shun-chacha.github.io/homekura-live/tools/prism-ore/"
# 起動時に、このPCのマイクラ（公式ランチャー・Prism）を自動で探して一覧にする（v2.1.7〜）。
# テストでは手元のPCの状態に結果が左右されないよう False に差し替える。
UI_MODE_EASY = "easy"      # かんたんモード（v2.1.10〜）
UI_MODE_DETAIL = "detail"  # くわしく設定（今までの画面）

AUTO_FIND_MINECRAFT = True


def _parse_version_tuple(version_str):
    """"v2.1.2" や "2.1.2" のようなバージョン文字列を (2, 1, 2) のようなタプルに変換する。
    数字として解釈できない部分は無視する（例: "2.1.2-beta" -> (2, 1, 2)）。
    解釈できる数字が1つも無ければ None を返す。"""
    if not version_str:
        return None
    s = version_str.strip()
    if s.lower().startswith("v"):
        s = s[1:]
    parts = []
    for chunk in s.split("."):
        digits = ""
        for ch in chunk:
            if ch.isdigit():
                digits += ch
            else:
                break
        if digits == "":
            break
        parts.append(int(digits))
    if not parts:
        return None
    return tuple(parts)


def is_newer_version(remote_version_str, current_version_str) -> bool:
    """remote_version_str が current_version_str より新しければ True。
    どちらかが解釈できない場合は False（＝案内しない）を返す。"""
    remote = _parse_version_tuple(remote_version_str)
    current = _parse_version_tuple(current_version_str)
    if remote is None or current is None:
        return False
    return remote > current


def pick_latest_release(releases):
    """GitHub Releases APIの一覧（listのJSON）から、Prism Oreの最新の正式版を選ぶ。

    - タグが RELEASE_TAG_PREFIX（"prismore-v"）で始まるものだけを対象にする
      （同じリポジトリの HeadFirework などのリリースは無視する）
    - 下書き（draft）とプレリリース（ベータ版）は案内しない
    - 一覧の並び順には頼らず、バージョン番号が一番大きいものを選ぶ

    見つかれば ("2.1.5", リリースページのURL) を、無ければ None を返す。"""
    if not isinstance(releases, list):
        return None
    best = None
    for rel in releases:
        if not isinstance(rel, dict):
            continue
        if rel.get("draft") or rel.get("prerelease"):
            continue
        tag = rel.get("tag_name") or ""
        if not tag.startswith(RELEASE_TAG_PREFIX):
            continue
        version = tag[len(RELEASE_TAG_PREFIX):]
        parsed = _parse_version_tuple(version)
        if parsed is None:
            continue
        if best is None or parsed > best[0]:
            best = (parsed, version, rel.get("html_url") or GITHUB_RELEASES_PAGE_URL)
    if best is None:
        return None
    return best[1], best[2]

MIT_LICENSE_EN = tr("""MIT License

Copyright (c) 2026 旬茶

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.""")

MIT_LICENSE_JA = tr("""MITライセンス（日本語訳・参考）

Copyright (c) 2026 旬茶

以下に定める条件に従う場合に限り、本ソフトウェアおよび関連文書のファイル（以下「本ソフトウェア」）の複製を
取得するすべての人に対し、本ソフトウェアを無制限に扱うことを無償で許可します。これには、本ソフトウェアの複製を
使用、複写、変更、結合、掲載、頒布、サブライセンス、および/または販売する権利、および本ソフトウェアを提供する
相手方にこれらの行為を許可する権利も無制限に含まれます。

上記の著作権表示および本許諾表示を、本ソフトウェアのすべての複製または重要な部分に記載するものとします。

本ソフトウェアは「現状のまま」で、明示であるか黙示であるかを問わず、何らの保証もなく提供されます。
ここでいう保証とは、商品性、特定目的への適合性、および権利非侵害についての保証も含みますが、それに限定されるものではありません。
作者または著作権者は、契約行為、不法行為、またはそれ以外であろうと、本ソフトウェアに起因または関連し、あるいは
本ソフトウェアの使用またはその他の扱いによって生じる一切の請求、損害、その他の義務について何らの責任も負わないものとします。

※この日本語訳は参考訳であり、正式な効力を持つのは冒頭の英語原文（MIT License）です。""")


class ElidedLabel(QLabel):
    """入りきらないときは途中で切らずに末尾を「…」にし、全文はマウスを乗せると出す1行のラベル。"""

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self._full_text = ""
        self.setText(text)

    def setText(self, text):
        self._full_text = text or ""
        self._update_elided()

    def full_text(self):
        return self._full_text

    def _update_elided(self):
        width = self.contentsRect().width()
        shown = self.fontMetrics().elidedText(self._full_text, Qt.TextElideMode.ElideRight, max(width, 0))
        super().setText(shown)
        self.setToolTip(self._full_text if shown != self._full_text else "")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_elided()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (event.Type.FontChange, event.Type.StyleChange):
            self._update_elided()


class OreHighlighterWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        # 「直す」で作り直す前のパックのバックアップは、設定と同じフォルダの下に置く（v2.1.15〜）
        pack_history.BACKUP_ROOT = os.path.join(os.path.dirname(AUTO_CONFIG_PATH), "backups")
        try:
            # 元のパックが消えてから（最後のバックアップから）30日たったバックアップを片付ける
            pack_history.prune_orphans()
        except Exception:
            pass
        self.setWindowTitle(tr("鉱石視認性向上ツール　Prism Ore（v{0}）", APP_VERSION))
        # 1920×1080でも周囲に余裕を持って表示されるデフォルトサイズ。
        # 以前は各タブ（特にGUIアイコン編集タブ）の中身がQScrollAreaに
        # 収まっておらず、その最小サイズがウィンドウ全体に伝播してこの指定を
        # 上書きしてしまっていたが、各タブ側の修正によりこの指定が正しく効くようになった。
        self.resize(1300, 760)
        self.setAcceptDrops(True)

        icon_path = resource_path("icon.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self._build_ui()
        self._auto_load_config()
        # 起動したときは、いつも空の新しいパックから始める（v2.1.15〜）。前回の設定からは
        # 使うマイクラ・出力先・表示モードだけを引き継ぎ、前のパックは「今あるパックを直す」で開く。
        self.easy_page.begin_session()
        self._update_generate_summary()
        if AUTO_FIND_MINECRAFT:
            # 前回選んだマイクラ（設定の mc_target_key）を復元してから探すので、設定読み込みの後。
            # フォルダを見るだけで速いが、ウィンドウが出てから行う。
            QTimer.singleShot(0, self._find_minecraft_on_startup)

        self._update_banner = None
        if ENABLE_UPDATE_CHECK:
            self._check_for_updates()

    def _pages_to_fit(self):
        """大きさを合わせる対象の画面: (画面, くわしく設定のタブ番号, かんたんモードの「2.」の選択)。
        かんたんモードは「新しく作る」と「直す」で高さが変わるので、両方で測る。"""
        pages = [(self.easy_page, None, mode) for mode in (EASY_PACK_NEW, EASY_PACK_EDIT)]
        pages += [(self.detail_page, i, None) for i in range(self.tabs.count())]
        return pages

    @staticmethod
    def _scroll_shortfall(page):
        """page の中で見えているスクロール領域（QScrollArea）が、スクロールせずに全部見せるには
        あと何ピクセル足りないか（横, 縦）。一覧（QListView など）は長くなるのが普通なので数えない。"""
        need_w = need_h = 0
        for area in page.findChildren(QScrollArea):
            if not area.isVisibleTo(page):
                continue
            need_w = max(need_w, area.horizontalScrollBar().maximum())
            need_h = max(need_h, area.verticalScrollBar().maximum())
        return need_w, need_h

    def fit_window_to_contents(self, max_rounds=20, available=None):
        """起動直後に、どの画面（かんたん・くわしく設定の全タブ）を開いても
        スクロールせずに全部見える大きさにする（v2.1.10〜）。画面（作業領域）より大きくはしない。"""
        if available is None:  # テストでは画面の大きさ（QRect）を渡せる
            screen = self.screen() or QApplication.primaryScreen()
            if screen is None:
                return
            available = screen.availableGeometry()
        avail = available
        # ウィンドウの枠（タイトルバーなど）の分を引いた、中身に使える最大の大きさ
        frame_w = self.frameGeometry().width() - self.width()
        frame_h = self.frameGeometry().height() - self.height()
        max_w, max_h = avail.width() - frame_w, avail.height() - frame_h

        old_page = self.mode_stack.currentWidget()
        old_tab = self.tabs.currentIndex()
        old_pack_mode = self.easy_page.pack_mode
        self.tabs.blockSignals(True)  # 測るためにタブを切り替えるだけなので、確認などは出さない
        try:
            w, h = self.width(), self.height()
            for page, tab_index, pack_mode in self._pages_to_fit():
                self.mode_stack.setCurrentWidget(page)
                if tab_index is not None:
                    self.tabs.setCurrentIndex(tab_index)
                if pack_mode is not None:
                    self.easy_page._show_pack_mode(pack_mode)  # 見た目だけ切り替える（中身は変えない）
                for _ in range(max_rounds):
                    self.resize(w, h)
                    QApplication.processEvents()
                    need_w, need_h = self._scroll_shortfall(page)
                    new_w, new_h = min(max_w, w + need_w), min(max_h, h + need_h)
                    if (new_w, new_h) == (w, h):
                        break
                    w, h = new_w, new_h
        finally:
            self.mode_stack.setCurrentWidget(old_page)
            self.tabs.setCurrentIndex(old_tab)
            self.easy_page._show_pack_mode(old_pack_mode or EASY_PACK_NEW)
            self.tabs.blockSignals(False)
        self.resize(w, h)
        # 大きくした分、画面からはみ出さないように作業領域の中央へ
        frame = self.frameGeometry()
        frame.moveCenter(avail.center())
        self.move(max(avail.left(), frame.left()), max(avail.top(), frame.top()))

    def _find_minecraft_on_startup(self):
        self.block_tab.refresh_minecraft_targets()
        self.easy_page.sync_minecraft()

    def _build_ui(self):
        central = QWidget()
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        self._central_layout = central_layout  # 更新案内バナーをinsertWidget(0, ...)で差し込むために保持

        # v2.1.10〜: 「かんたん」と「くわしく設定」の2つの画面を重ねて、上の切り替えで入れ替える。
        # くわしく設定は今までの画面そのもの（上の帯・ボタン・タブ）。
        central_layout.addWidget(self._build_mode_bar())
        self.mode_stack = QStackedWidget()
        central_layout.addWidget(self.mode_stack, 1)
        detail_page = QWidget()
        detail_layout = QVBoxLayout(detail_page)
        detail_layout.setContentsMargins(0, 0, 0, 0)
        detail_layout.setSpacing(0)
        self.detail_page = detail_page

        # 以前はこの2文を赤い大きな文字で常に表示していたが、アイテムの注意は
        # ブロックだけを光らせたい人には関係が無く、画面がうるさくなっていた。
        # 一般的な案内は小さな灰色の文字で常に、アイテムの注意は
        # 「アイテムテクスチャ編集」タブを開いている間だけ赤で表示する（_on_tab_changed）。
        info_banner = QLabel(
            tr("このツールで作ったリソースパックは、他のPCでもこのツールがあれば簡単に編集できます。")
        )
        info_banner.setStyleSheet("color: #666; font-size: 13px; padding: 8px 12px 0;")
        info_banner.setWordWrap(True)
        detail_layout.addWidget(info_banner)

        self.item_warning_banner = QLabel(
            tr("⚠ ここで加工したアイテムは、自分の画面でしか見えません。マルチプレイなどで他のプレイヤーから見ると、"
            "標準（オリジナル）のテクスチャのまま表示されます。同じリソパを使用した場合のみ共有できます。")
        )
        self.item_warning_banner.setStyleSheet(
            "color: #c0392b; font-size: 14px; font-weight: bold;"
            "padding: 6px 12px 0;"
        )
        self.item_warning_banner.setWordWrap(True)
        self.item_warning_banner.setVisible(False)
        detail_layout.addWidget(self.item_warning_banner)

        self.generate_summary_label = QLabel(tr("生成予定: (未計算)"))
        self.generate_summary_label.setStyleSheet(
            "font-size: 13px; color: #2f77d8; font-weight: bold; padding: 4px 12px 0;"
        )
        self.generate_summary_label.setWordWrap(True)
        detail_layout.addWidget(self.generate_summary_label)

        # 「新しいパックを作る／今あるパックを直す」（かんたんモードの「2.」と同じ状態・同じ動き。v2.1.15〜）
        pack_row = QHBoxLayout()
        pack_row.setContentsMargins(12, 6, 12, 0)
        pack_row.setSpacing(10)
        self.pack_state_label = QLabel("")
        self.pack_state_label.setWordWrap(True)  # 長い表示でも、ウィンドウの最小の横幅を広げない
        self.pack_state_label.setStyleSheet("font-size: 13px; font-weight: bold; color: #1f5f3a;")
        pack_row.addWidget(self.pack_state_label, 1)
        self.new_pack_btn = QPushButton(tr("新しいパックを作る"))
        self.new_pack_btn.setToolTip(tr("今の内容を空にして、新しいパックを作り始めます。"))
        self.new_pack_btn.clicked.connect(self.on_new_pack_clicked)
        pack_row.addWidget(self.new_pack_btn)
        self.edit_pack_btn = QPushButton(tr("今あるパックを直す ▾"))
        self.edit_pack_btn.setToolTip(tr("このツールで作ったパックを開いて、その内容から直します。"))
        self.edit_pack_btn.clicked.connect(self.on_edit_pack_clicked)
        pack_row.addWidget(self.edit_pack_btn)
        detail_layout.addLayout(pack_row)

        header_btn_row = QHBoxLayout()
        header_btn_row.setContentsMargins(12, 4, 12, 8)
        header_btn_row.setSpacing(10)
        save_cfg_btn = QPushButton(tr("設定を保存"))
        save_cfg_btn.clicked.connect(self.on_save_config)
        load_cfg_btn = QPushButton(tr("設定を読み込み"))
        load_cfg_btn.clicked.connect(self.on_load_config)
        # 一番大事な操作なので、他のボタンと同じ見た目にせず、色を付けて大きくし、右端に置く
        generate_btn = QPushButton(tr("⛏ リソースパックを生成"))
        generate_btn.setObjectName("generateButton")
        generate_btn.setStyleSheet(
            "QPushButton#generateButton {"
            " background: #2e9e5b; color: white; font-size: 15px; font-weight: bold;"
            " padding: 8px 26px; border: none; border-radius: 5px; }"
            "QPushButton#generateButton:hover { background: #268a4e; }"
            "QPushButton#generateButton:pressed { background: #1f7441; }"
        )
        generate_btn.clicked.connect(self.on_generate)
        self.generate_btn = generate_btn
        quit_btn = QPushButton(tr("終了"))
        quit_btn.clicked.connect(self.close)

        # 生成ボタン以外の3つは同じ幅に揃える（一番長いテキストが収まる幅を基準にする）
        header_buttons = [save_cfg_btn, load_cfg_btn, quit_btn]
        widest = max(btn.fontMetrics().horizontalAdvance(btn.text()) for btn in header_buttons)
        uniform_width = widest + 40  # 左右の余白分
        for btn in header_buttons:
            btn.setMinimumWidth(uniform_width)
            header_btn_row.addWidget(btn)
        header_btn_row.addStretch(1)
        header_btn_row.addWidget(generate_btn)
        detail_layout.addLayout(header_btn_row)

        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabBar::tab {
                background: #e4e6ea;
                color: #444;
                padding: 8px 18px;
                margin-right: 2px;
                border: 1px solid #c7cbd1;
                border-bottom: none;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
            }
            QTabBar::tab:selected {
                background: white;
                color: #1c4a86;
                font-weight: bold;
                border: 2px solid #2f77d8;
                border-bottom: none;
            }
            QTabBar::tab:!selected:hover {
                background: #d3d7dc;
            }
            QTabWidget::pane {
                border: 1px solid #c7cbd1;
            }
        """)
        detail_layout.addWidget(self.tabs)
        self.setCentralWidget(central)

        self.block_tab = BlockEffectTab(app_version=APP_VERSION, resource_path=resource_path)

        # 読み込み系の操作（jar/フォルダ/ランチャー検出/既存プロジェクト/既存パック）は
        # 「読み込み」タブに集約した。作業の起点なので先頭に置く。
        # 中身は block_tab / gui_icon_tab が持つウィジェットを並べ直したもので、
        # SourceImportTab 自体は状態を持たない（source_tab.py の説明を参照）。
        self.source_tab = SourceImportTab()
        self.tabs.addTab(self.source_tab, tr("読み込み"))

        # パック名・出力先・パックアイコン等の「出力設定」は、以前はブロック
        # エフェクトタブの右側パネルに同居していたが、見つけやすさのため
        # 独立したタブに分離した。データ自体は引き続きblock_tabが保持する。
        # 「読み込み → 出力設定」と、パックの入口と出口を先頭2つに並べている。
        self.tabs.addTab(self.block_tab.output_settings_tab, tr("出力設定"))

        self.tabs.addTab(self.block_tab, tr("ブロックエフェクト"))

        self.gui_icon_tab = GuiIconEditorTab()
        self.gui_icon_tab.get_pack_output_info = self.block_tab.get_pack_output_info
        self.gui_icon_tab.get_source_dir_hint = self.block_tab.get_source_dir_hint
        self.gui_icon_tab.get_project_dir_hint = self.block_tab.get_project_dir_hint
        self.tabs.addTab(self.gui_icon_tab, tr("GUIアイコン編集（体力・満腹度・照準など）"))

        self.item_tab = ItemTextureEditorTab()
        self.tabs.addTab(self.item_tab, tr("アイテムテクスチャ編集"))

        # GUIアイコン・アイテムの内容が変わったら、「生成予定」の件数をすぐ数え直す
        # （ブロックタブは bind_host の notify_summary_changed で同じことをしている）
        self.gui_icon_tab.contentChanged.connect(self._update_generate_summary)
        self.item_tab.contentChanged.connect(self._update_generate_summary)

        # ブロックタブはパック生成の起点なので、他タブと共通処理をここで注入する
        self.block_tab.bind_host(
            gui_icon_tab=self.gui_icon_tab,
            item_tab=self.item_tab,
            show_busy_dialog=self._show_busy_dialog,
            close_busy_dialog=self._close_busy_dialog,
            notify_summary_changed=self._update_generate_summary,
        )

        # 「読み込み」タブに、他タブが作った読み込み用ウィジェットを並べる。
        # 全タブ生成後に一度だけ呼ぶこと。
        self.source_tab.bind_tabs(self.block_tab, self.gui_icon_tab)

        self.tabs.addTab(self._build_about_tab(), tr("その他"))

        # すべてのタブの枠の見出しを、読み込みタブと同じ大きな太字にする（v2.1.10〜）
        apply_section_headings(self.tabs)
        # 一覧を一番下までスクロールしたとき、最後の行が切れないようにする（v2.1.10〜）
        scroll_lists_by_pixel(self.tabs)

        # かんたんモードのページ（データは block_tab と共通）。重ねる順は 0=かんたん / 1=くわしく設定
        self.easy_page = EasyModeTab(self.block_tab, on_generate=self.on_generate,
                                     on_open_detail_effects=self.open_detail_block_effects)
        # 「新しく作る／直す」は、かんたん・くわしく設定で同じ状態を使う（v2.1.15〜）
        self.block_tab.on_pack_opened = self.easy_page.note_pack_opened
        self.block_tab.on_minecraft_changed = self.easy_page.after_minecraft_changed
        self.block_tab.confirm_switch_pack = lambda: self.easy_page.confirm_leave_current(tr("パックを開く"))
        self.block_tab.on_output_changed = self.easy_page.update_name_state
        self.easy_page.on_pack_state_changed = self._update_pack_state_label
        self._update_pack_state_label()
        self.mode_stack.addWidget(self.easy_page)
        self.mode_stack.addWidget(self.detail_page)
        # 最初はかんたんモード。前回の設定があれば、読み込んだ後に最後に使った方へ切り替える
        self.set_ui_mode(UI_MODE_EASY)

        self._prev_tab_index = self.tabs.currentIndex()
        self.tabs.currentChanged.connect(self._on_tab_changed)

    def _build_mode_bar(self):
        """画面の一番上の「かんたん／くわしく設定」の切り替え。"""
        bar = QWidget()
        bar.setObjectName("modeBar")
        bar.setStyleSheet("QWidget#modeBar { background: #eef1f5; border-bottom: 1px solid #d5d9df; }")
        row = QHBoxLayout(bar)
        row.setContentsMargins(12, 6, 12, 6)
        row.setSpacing(0)
        title = QLabel(tr("表示:"))
        title.setStyleSheet("font-size: 13px; color: #555; margin-right: 8px;")
        row.addWidget(title)
        # 太字は選んでいないときも同じにする（選んだときだけ太字にすると、文字が広がって
        # ボタンの端で欠けるため。英語の「Advanced」で目立った。v2.3.1〜）
        seg = (
            "QPushButton {{ font-size: 13px; font-weight: bold; padding: 5px 18px; border: 1px solid #2f77d8;"
            " background: white; color: #2f77d8; {radius} }}"
            "QPushButton:checked {{ background: #2f77d8; color: white; }}"
        )
        self.easy_mode_btn = QPushButton(tr("かんたん"))
        self.easy_mode_btn.setStyleSheet(seg.format(
            radius="border-top-left-radius: 5px; border-bottom-left-radius: 5px;"))
        self.detail_mode_btn = QPushButton(tr("くわしく設定"))
        self.detail_mode_btn.setStyleSheet(seg.format(
            radius="border-top-right-radius: 5px; border-bottom-right-radius: 5px; border-left: none;"))
        for btn in (self.easy_mode_btn, self.detail_mode_btn):
            btn.setCheckable(True)
            row.addWidget(btn)
        self.easy_mode_btn.clicked.connect(lambda: self.set_ui_mode(UI_MODE_EASY))
        self.detail_mode_btn.clicked.connect(lambda: self.set_ui_mode(UI_MODE_DETAIL))
        self.mode_hint_label = ElidedLabel("")
        self.mode_hint_label.setStyleSheet("font-size: 13px; color: #666; margin-left: 12px;")
        # ウィンドウが狭いときは、この説明だけ縮める（右の「文字の大きさ」のボタンを押せるように）。
        # 入りきらない分は「…」にして、全文はマウスを乗せると出す（英語は文が長いため。v2.3.1〜）
        self.mode_hint_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.mode_hint_label.setMinimumWidth(0)
        row.addWidget(self.mode_hint_label, 1)
        row.addStretch(1)

        # 言語（言語パック。v2.3.0〜）。切り替えは次の起動から
        lang_title = QLabel("🌐")
        lang_title.setStyleSheet("font-size: 13px; color: #555; margin-right: 4px;")
        row.addWidget(lang_title)
        self.language_combo = QComboBox()
        self.language_combo.setToolTip(tr("画面の言語を選びます（次に起動したときから変わります）。"))
        self._fill_language_combo()
        self.language_combo.activated.connect(self._on_language_chosen)
        row.addWidget(self.language_combo)
        row.addSpacing(14)

        # 文字の大きさ（標準・大きめ・特大）。選んだ大きさは次の起動でも使う（v2.1.15〜）
        size_title = QLabel(tr("文字の大きさ:"))
        size_title.setStyleSheet("font-size: 13px; color: #555; margin-right: 8px;")
        row.addWidget(size_title)
        self.font_choice = ui_scale.DEFAULT
        self.font_buttons = {}
        n = len(ui_scale.CHOICES)
        for i, (key, label, _scale) in enumerate(ui_scale.CHOICES):
            radius = ""
            if i == 0:
                radius = "border-top-left-radius: 5px; border-bottom-left-radius: 5px;"
            if i == n - 1:
                radius += "border-top-right-radius: 5px; border-bottom-right-radius: 5px;"
            if i > 0:
                radius += "border-left: none;"
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setStyleSheet(seg.format(radius=radius).replace("padding: 5px 18px", "padding: 5px 12px"))
            btn.setToolTip(tr("画面の文字の大きさを変えます（次に起動したときも、この大きさになります）。"))
            btn.clicked.connect(lambda _c=False, k=key: self.set_font_choice(k, fit=True))
            row.addWidget(btn)
            self.font_buttons[key] = btn
        self.font_buttons[self.font_choice].setChecked(True)
        return bar

    def _fill_language_combo(self):
        combo = self.language_combo
        combo.blockSignals(True)
        combo.clear()
        current = i18n.saved_language() or i18n.current_language()
        for code, name in i18n.available_languages():
            combo.addItem(name, code)
        idx = combo.findData(current)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        combo.blockSignals(False)

    def _on_language_chosen(self, index):
        code = self.language_combo.itemData(index)
        if not code or code == (i18n.saved_language() or i18n.current_language()):
            return
        try:
            i18n.save_language(code)
        except Exception as e:
            QMessageBox.warning(self, tr("言語"), tr("言語の設定を保存できませんでした: {0}", e))
            return
        if code == i18n.current_language():
            return
        # 切り替えたあとの言語でも読めるよう、両方の言語で書く
        msg = (tr("言語を切り替えるには、アプリを起動し直してください。今すぐ起動し直しますか？")
               + "\n\n" + i18n.translate_to(code, "言語を切り替えるには、アプリを起動し直してください。今すぐ起動し直しますか？"))
        ret = QMessageBox.question(self, tr("言語"), msg,
                                   QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                   QMessageBox.StandardButton.Yes)
        if ret == QMessageBox.StandardButton.Yes:
            self.restart_app()

    def restart_app(self):
        """アプリを閉じて、起動し直す（閉じるときの確認でやめたら、起動し直さない）。"""
        self._restart_after_close = True
        if not self.close():
            self._restart_after_close = False

    def _start_again(self):
        if getattr(sys, "frozen", False):
            QProcess.startDetached(sys.executable, sys.argv[1:])
        else:
            QProcess.startDetached(sys.executable, [os.path.abspath(sys.argv[0])] + sys.argv[1:])

    def on_export_language_template(self):
        """翻訳用のひな形（元の日本語 → 英語）を書き出す。英語の文を自分の言語に書き換えて、
        言語パックのフォルダに「言語コード.json」で置くと、言語の一覧に出る。"""
        os.makedirs(i18n.USER_DIR, exist_ok=True)
        path, _ = QFileDialog.getSaveFileName(
            self, tr("翻訳用のひな形を書き出す"), os.path.join(i18n.USER_DIR, "xx_xx.json"), "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(i18n.template(), f, ensure_ascii=False, indent=1)
        except Exception as e:
            QMessageBox.warning(self, tr("エラー"), tr("書き出せませんでした: {0}", e))
            return
        QMessageBox.information(
            self, tr("翻訳用のひな形を書き出す"),
            tr("書き出しました: {0}\n\n"
               "1. ファイル名を言語コードにします（例: 韓国語なら ko_kr.json、中国語（簡体字）なら zh_cn.json）。\n"
               "2. 「_language」に、一覧に出す言語の名前を書きます（例: 한국어）。\n"
               "3. 右側の英語の文を、自分の言語に書き換えます（左側の日本語と {{0}} などの記号は、そのままにしてください）。\n"
               "4. このフォルダに置いたまま、アプリを起動し直すと、言語の一覧に出ます。\n\n"
               "訳していない文は英語で表示されます。", path))

    def on_open_language_folder(self):
        os.makedirs(i18n.USER_DIR, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(i18n.USER_DIR))

    def set_font_choice(self, key, fit=False):
        """文字の大きさを切り替える。fit=True なら、ウィンドウも中身に合わせ直す（ボタンで選んだとき）。"""
        key = ui_scale.normalize(key)
        app = QApplication.instance()
        if key != ui_scale.DEFAULT or ui_scale.get_scaler(app).key != key:
            ui_scale.get_scaler(app).set_choice(key)
        self.font_choice = key
        for k, btn in self.font_buttons.items():
            btn.setChecked(k == key)
        if fit:
            QTimer.singleShot(0, self.fit_window_to_contents)

    def set_ui_mode(self, mode):
        """「かんたん」と「くわしく設定」を切り替える。切り替えられたら True。"""
        if mode not in (UI_MODE_EASY, UI_MODE_DETAIL):
            mode = UI_MODE_EASY
        requested = mode
        current = getattr(self, "ui_mode", None)
        if (current == UI_MODE_DETAIL and mode == UI_MODE_EASY
                and not self.gui_icon_tab.confirm_discard_if_dirty(self)):
            mode = UI_MODE_DETAIL  # 描きかけのアイコンを残したいので、くわしく設定のまま
        self.ui_mode = mode
        if current == UI_MODE_EASY and mode == UI_MODE_DETAIL:
            # かんたんモードで選び直した鉱石・光り方を、作る前でもくわしく設定に渡す
            self.easy_page.flush_choices()
        if mode == UI_MODE_EASY:
            self.easy_page.sync_all()
            self.mode_stack.setCurrentWidget(self.easy_page)
            self.mode_hint_label.setText(tr("上から順に選ぶだけでパックが作れます"))
        else:
            self.mode_stack.setCurrentWidget(self.detail_page)
            self.mode_hint_label.setText(tr("ブロック・光り方・アイコン・アイテムを細かく設定できます"))
            self._update_generate_summary()
        self.easy_mode_btn.setChecked(mode == UI_MODE_EASY)
        self.detail_mode_btn.setChecked(mode == UI_MODE_DETAIL)
        return self.ui_mode == requested

    def open_detail_block_effects(self):
        """かんたんモードの「くわしく設定で選ぶ →」。くわしく設定のブロックエフェクトのタブを開き、
        対象ブロックの最初の鉱石を選んでおく（すぐ光り方を変えられるように）。"""
        if not self.set_ui_mode(UI_MODE_DETAIL):
            return
        self.tabs.setCurrentWidget(self.block_tab)
        bt = self.block_tab
        bt._refresh_target_list()
        if bt.target_list.count() and bt.target_list.currentRow() < 0:
            bt.target_list.setCurrentRow(0)
        self._update_generate_summary()

    def _build_about_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(10)

        title = QLabel(APP_NAME)
        title.setStyleSheet("font-size: 18px; font-weight: bold;")
        layout.addWidget(title)

        version_label = QLabel(tr("バージョン: {0}", APP_VERSION))
        layout.addWidget(version_label)

        copyright_label = QLabel(APP_COPYRIGHT)
        layout.addWidget(copyright_label)

        manual_btn = QPushButton(tr("使用マニュアルを開く（ブラウザで表示）"))
        manual_btn.setToolTip(tr("同じフォルダにある「{0}」をブラウザで開きます", MANUAL_HTML_FILENAME))
        manual_btn.clicked.connect(self._on_open_manual)
        layout.addWidget(manual_btn)

        lang_title = QLabel(tr("言語パック（翻訳）"))
        lang_title.setStyleSheet("font-weight: bold; margin-top: 10px;")
        layout.addWidget(lang_title)
        lang_note = QLabel(tr(
            "画面の言語は、右上の 🌐 で選べます。自分の言語に翻訳したいときは、ひな形を書き出して、"
            "英語の文を書き換えてください。言語パックのフォルダに置くと、言語の一覧に出ます。"))
        lang_note.setWordWrap(True)
        layout.addWidget(lang_note)
        lang_row = QHBoxLayout()
        export_btn = QPushButton(tr("翻訳用のひな形を書き出す..."))
        export_btn.clicked.connect(self.on_export_language_template)
        lang_row.addWidget(export_btn)
        folder_btn = QPushButton(tr("言語パックのフォルダを開く"))
        folder_btn.clicked.connect(self.on_open_language_folder)
        lang_row.addWidget(folder_btn)
        layout.addLayout(lang_row)

        license_title = QLabel(tr("ライセンス（MIT License）"))
        license_title.setStyleSheet("font-weight: bold; margin-top: 10px;")
        layout.addWidget(license_title)

        license_note = QLabel(
            tr("改変・商用利用・再配布は自由です。ただし著作権表示（Copyright）は削除しないでください。")
        )
        license_note.setWordWrap(True)
        layout.addWidget(license_note)

        license_text = QTextEdit()
        license_text.setReadOnly(True)
        if i18n.is_japanese():
            license_text.setPlainText(MIT_LICENSE_EN + "\n\n" + "-" * 60 + "\n\n" + MIT_LICENSE_JA)
        else:
            license_text.setPlainText(MIT_LICENSE_EN)
        layout.addWidget(license_text, 1)

        # 他タブと同様、ボタンが押し縮められて文字が欠けないようにする（共通対策）。
        fix_button_widths(tab)

        return tab

    def _on_open_manual(self):
        manual_path = os.path.join(APP_DIR, MANUAL_HTML_FILENAME)
        if not os.path.exists(manual_path):
            QMessageBox.warning(
                self, tr("見つかりません"),
                tr("使用マニュアルが見つかりませんでした。\n「{0}」をmain.pyと同じフォルダに置いてください。", MANUAL_HTML_FILENAME)
            )
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(manual_path))

    def _on_tab_changed(self, index):
        # GUIアイコン編集タブから離れるとき、未保存の変更があれば確認する
        gui_tab_index = self.tabs.indexOf(self.gui_icon_tab)
        if self._prev_tab_index == gui_tab_index and index != gui_tab_index:
            if not self.gui_icon_tab.confirm_discard_if_dirty(self):
                self.tabs.blockSignals(True)
                self.tabs.setCurrentIndex(self._prev_tab_index)
                self.tabs.blockSignals(False)
                return
        self._prev_tab_index = self.tabs.currentIndex()
        self._update_item_warning_visibility()
        self._update_generate_summary()

    def _update_item_warning_visibility(self):
        """アイテムの注意書きは「アイテムテクスチャ編集」タブを開いている間だけ出す。"""
        self.item_warning_banner.setVisible(self.tabs.currentWidget() is self.item_tab)

    def _show_busy_dialog(self, message=tr("反映中...")):
        """
        時間のかかる処理（jarの展開など）の間、ユーザーに「処理中」だと分かるよう
        表示する簡易ウィンドウ。ボタンは無く、処理が終わったら呼び出し側でcloseする。
        表示直後にprocessEvents()で強制的に描画するので、そのまま重い処理をしても
        画面が真っ白のまま固まって見えることはない。

        QDialogのモーダル（setModal(True)）は使わない。close()した後もQtの内部的な
        モーダル状態が残り、以降の処理が固まることがあったため、代わりにメイン
        ウィンドウ全体を setEnabled(False) で操作不能にすることで同じ効果を得ている。
        """
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("しばらくお待ちください"))
        dlg.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(0, 0, 0, 0)
        label = QLabel(message)
        label.setStyleSheet(
            "font-size: 14px; font-weight: bold; color: #1c4a86;"
            "background: white; padding: 24px 32px; border: 2px solid #2f77d8; border-radius: 6px;"
        )
        layout.addWidget(label)
        dlg.adjustSize()
        # 親ウィンドウの中央に表示する
        parent_geo = self.geometry()
        dlg.move(
            parent_geo.center().x() - dlg.width() // 2,
            parent_geo.center().y() - dlg.height() // 2,
        )
        self.setEnabled(False)
        dlg.show()
        QApplication.processEvents()
        return dlg

    def _close_busy_dialog(self, dlg):
        if dlg is not None:
            dlg.close()
        self.setEnabled(True)
        QApplication.processEvents()

    # ---- 起動時のバージョン更新確認 ----
    def _check_for_updates(self):
        """GitHub Releasesの一覧を非同期に取得し、Prism Oreの最新版を確認する。
        失敗しても例外を外に投げない（オフライン・GitHub側の問題等は無視する）。"""
        try:
            self._update_manager = QNetworkAccessManager(self)
            request = QNetworkRequest(QUrl(GITHUB_RELEASES_API_URL))
            # GitHub APIはUser-Agentが無いリクエストを拒否するため必須。
            request.setHeader(QNetworkRequest.KnownHeaders.UserAgentHeader, "PrismOre-UpdateCheck")
            reply = self._update_manager.get(request)
            reply.finished.connect(lambda: self._on_update_check_finished(reply))
        except Exception:
            pass

    def _on_update_check_finished(self, reply):
        try:
            if reply.error() != QNetworkReply.NetworkError.NoError:
                return
            data = bytes(reply.readAll())
            releases = json.loads(data.decode("utf-8"))
            latest = pick_latest_release(releases)
            if latest is None:
                return
            latest_version, release_url = latest
            if not is_newer_version(latest_version, APP_VERSION):
                return
            # 一度閉じた（またはダウンロードページを開いた）版は、もう案内しない。
            # それより新しい版が出たら、また1回だけ案内する。
            dismissed = self._read_dismissed_update_version()
            if dismissed and not is_newer_version(latest_version, dismissed):
                return
            self._show_update_banner(f"v{latest_version}", release_url)
        except Exception:
            pass
        finally:
            reply.deleteLater()

    def _show_update_banner(self, latest_version, release_url):
        if self._update_banner is not None:
            return  # 二重表示を防ぐ
        banner = QWidget()
        banner.setStyleSheet("background: #fff4d6; border-bottom: 1px solid #e0c56a;")
        row = QHBoxLayout(banner)
        row.setContentsMargins(12, 6, 12, 6)
        label = QLabel(
            tr("新しいバージョン {0} が公開されています（現在: v{1}）。", latest_version, APP_VERSION)
        )
        label.setStyleSheet("color: #6b5300; font-weight: bold;")
        row.addWidget(label)
        row.addStretch(1)
        self._update_banner_version = latest_version.lstrip("v")
        open_btn = QPushButton(tr("ダウンロードページを開く"))
        open_btn.clicked.connect(self._open_download_page_from_banner)
        row.addWidget(open_btn)
        close_btn = QPushButton("×")
        close_btn.setFixedWidth(28)
        close_btn.setToolTip(tr("閉じる（この版のお知らせは、次からは出しません）"))
        close_btn.clicked.connect(self._close_update_banner_for_good)
        row.addWidget(close_btn)
        self._central_layout.insertWidget(0, banner)
        self._update_banner = banner

    def _open_download_page_from_banner(self):
        QDesktopServices.openUrl(QUrl(DOWNLOAD_PAGE_URL))
        self._close_update_banner_for_good()

    def _close_update_banner_for_good(self):
        """案内を閉じ、この版はもう案内しないよう覚えておく。"""
        version = getattr(self, "_update_banner_version", None)
        if version:
            self._write_dismissed_update_version(version)
        self._dismiss_update_banner()

    def _read_dismissed_update_version(self):
        try:
            with open(UPDATE_NOTICE_PATH, "r", encoding="utf-8") as f:
                value = json.load(f).get("dismissed_version")
            return value if isinstance(value, str) else None
        except Exception:
            return None

    def _write_dismissed_update_version(self, version):
        try:
            os.makedirs(os.path.dirname(UPDATE_NOTICE_PATH), exist_ok=True)
            with open(UPDATE_NOTICE_PATH, "w", encoding="utf-8") as f:
                json.dump({"dismissed_version": version}, f)
        except Exception:
            pass

    def _dismiss_update_banner(self):
        if self._update_banner is not None:
            self._update_banner.setParent(None)
            self._update_banner.deleteLater()
            self._update_banner = None

    def _update_generate_summary(self):
        block_count = self.block_tab.get_target_count()
        gui_count = self.gui_icon_tab.get_filled_count()
        item_count = self.item_tab.get_filled_count()
        total = block_count + gui_count + item_count
        if total == 0:
            self.generate_summary_label.setText(
                tr("生成予定: まだ何も対象がありません（対象ブロック・GUIアイコン・アイテムのいずれかを設定してください）")
            )
        else:
            self.generate_summary_label.setText(
                tr("生成予定: ブロック{0}件・GUIアイコン{1}件・アイテムテクスチャ{2}件", block_count, gui_count, item_count)
            )


    # ---------------------------------------------------------------
    # ドラッグ&ドロップ対応（アクティブなタブと拡張子で振り分ける）
    # ---------------------------------------------------------------
    def dragEnterEvent(self, event):
        if getattr(self, "ui_mode", None) == UI_MODE_EASY:
            event.ignore()  # かんたんモードでは、2. の点線の枠（PackDropZone）だけが受け取る
            return
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        if getattr(self, "ui_mode", None) == UI_MODE_EASY:
            return  # かんたんモードでは、2. の点線の枠（PackDropZone）だけが受け取る
        urls = event.mimeData().urls()
        if not urls:
            return
        path = urls[0].toLocalFile()
        if not path or not os.path.exists(path):
            return

        current_tab = self.tabs.currentWidget()

        if os.path.isdir(path):
            if current_tab is self.gui_icon_tab:
                self.gui_icon_tab._start_pack_import(path)
            else:
                self.block_tab.load_textures_folder(path)
                self.block_tab.set_status(tr("ドラッグ&ドロップでフォルダを読み込みました: {0}", path))
            event.acceptProposedAction()
            return

        ext = os.path.splitext(path)[1].lower()

        if ext == ".jar":
            self.block_tab.load_jar(path)
            event.acceptProposedAction()
            return

        if ext == ".zip":
            try:
                extract_dir = tempfile.mkdtemp(prefix="prism_ore_drop_")
                with zipfile.ZipFile(path, "r") as z:
                    z.extractall(extract_dir)
            except zipfile.BadZipFile:
                QMessageBox.critical(self, tr("エラー"), tr("zipファイルとして読み込めませんでした。"))
                return
            except Exception as e:
                QMessageBox.critical(self, tr("エラー"), tr("読み込みに失敗しました: {0}", e))
                return
            if current_tab is self.gui_icon_tab:
                self.gui_icon_tab._start_pack_import(extract_dir)
            elif current_tab in (self.block_tab, self.source_tab):
                # 「読み込み」タブは既存プロジェクトを開く導線を持つので、
                # ブロックエフェクトタブと同じ扱いにする。
                self.block_tab.import_project(extract_dir)
            else:
                QMessageBox.information(
                    self, tr("インポート"),
                    tr("zipファイルの読み込みは「読み込み」「ブロックエフェクト」または\n"
                    "「GUIアイコン編集」タブでドラッグ&ドロップしてください。")
                )
            event.acceptProposedAction()
            return

        if ext in (".png", ".jpg", ".jpeg", ".bmp", ".gif"):
            if current_tab is self.gui_icon_tab:
                if self.gui_icon_tab._current_variant is None:
                    QMessageBox.information(
                        self, tr("インポート"), tr("先にGUIアイコン編集タブでバリアントを選んでください。")
                    )
                else:
                    self.gui_icon_tab.import_png_path(path)
            elif current_tab is self.item_tab:
                if self.item_tab._current_filename is None:
                    QMessageBox.information(
                        self, tr("インポート"),
                        tr("先にアイテムテクスチャ編集タブで対象アイテムを1件選んでください。")
                    )
                else:
                    self.item_tab.import_image_path(path)
            else:
                QMessageBox.information(
                    self, tr("インポート"),
                    tr("画像ファイルは「GUIアイコン編集」または「アイテムテクスチャ編集」タブで、\n"
                    "対象を選んだ状態でドラッグ&ドロップしてください。")
                )
            event.acceptProposedAction()
            return


    # ---------------------------------------------------------------
    # 設定（config.json）の保存・読み込み
    # ---------------------------------------------------------------
    def on_generate(self):
        # 新しく作る（同じ名前があれば作らない）／直す（作り直す前にバックアップ）は、かんたんモードと共通
        self.easy_page.run_generate()

    # ---------------------------------------------------------------
    # 新しいパックを作る／今あるパックを直す（くわしく設定の上のボタン。v2.1.15〜）
    # ---------------------------------------------------------------
    def _update_pack_state_label(self):
        label = getattr(self, "pack_state_label", None)
        easy = getattr(self, "easy_page", None)
        if label is None or easy is None:
            return
        name = self.block_tab.get_pack_name()
        kind = easy._target_kind
        red = "font-size: 13px; font-weight: bold; color: #c0392b;"
        green = "font-size: 13px; font-weight: bold; color: #1f5f3a;"
        if kind == "noname":
            label.setStyleSheet(red)
            label.setText(tr("⚠ パックの名前が空です（「出力設定」タブの「パック名」で名前を付けてください）"))
            return
        if kind == "taken":
            label.setStyleSheet(red)
            label.setText(tr("⚠ 「{0}」という別のパックが出力先にもうあります（作るときに、上書きしてよいか確認します）", name))
            return
        label.setStyleSheet(green)
        if easy.pack_mode == EASY_PACK_EDIT and kind == "self":
            label.setText(tr("📦 今あるパック「{0}」を直しています（作ると、このパックを作り直します）", name))
        elif easy.pack_mode == EASY_PACK_EDIT:
            label.setText(tr("📦 「{0}」を開いています → 作ると、新しいパック「{1}」として入れます", easy._opened_name(), name))
        else:
            label.setText(tr("🆕 新しいパック「{0}」を作っています", name))

    def on_new_pack_clicked(self):
        if self.easy_page.start_new_pack(ask=True):
            self.block_tab.set_status(tr("新しいパックを作り始めました。"))

    def build_edit_pack_menu(self):
        """「今あるパックを直す」のメニュー: 選んだマイクラのパック＋ほかの場所のパック＋バックアップ。"""
        menu = QMenu(self)
        easy = self.easy_page
        packs = easy.list_packs()
        dest_name = self.block_tab.output_destination_name()
        if packs:
            head = menu.addAction(tr("「{0}」のパック", dest_name) if dest_name else tr("出力先のパック"))
            head.setEnabled(False)
            for name, path in packs:
                act = menu.addAction(f"　{name}")
                act.triggered.connect(lambda _checked=False, p=path: self._open_pack_for_edit(p))
        else:
            empty = menu.addAction(
                tr("（「読み込み」タブで使うマイクラを選ぶと、そのマイクラのパックがここに出ます）")
                if self.block_tab.mc_target_combo.currentIndex() < 0
                else tr("（このマイクラには、まだこのツールで作ったパックがありません）"))
            empty.setEnabled(False)
        menu.addSeparator()
        zip_act = menu.addAction(tr("ほかの場所のパック（zip）を選ぶ…"))
        zip_act.triggered.connect(self.block_tab.on_import_project_zip)
        folder_act = menu.addAction(tr("ほかの場所のパック（フォルダ）を選ぶ…"))
        folder_act.triggered.connect(self.block_tab.on_import_project_folder)
        menu.addSeparator()
        easy.build_backup_menu(menu.addMenu(tr("バックアップから戻す")))
        return menu

    def _open_pack_for_edit(self, path):
        # まだパックにしていない内容があるときの確認は、開く処理の中で（どの入口でも同じに）出す
        self.easy_page.open_pack_path(path)

    def on_edit_pack_clicked(self):
        menu = self.build_edit_pack_menu()
        menu.exec(self.edit_pack_btn.mapToGlobal(self.edit_pack_btn.rect().bottomLeft()))

    def _current_config(self):
        # ブロックタブ側のキー（textures_dir / output_dir / target_blocks /
        # pack_name / pack_desc / pack_icon_path）はトップレベルのまま維持する。
        cfg = dict(self.block_tab.serialize())
        cfg.update({
            "gui_icons": self.gui_icon_tab.serialize(),
            "gui_icon_reference_dir": self.gui_icon_tab.reference_dir,
            "item_textures": self.item_tab.serialize(),
            "ui_mode": getattr(self, "ui_mode", UI_MODE_EASY),
            "font_scale": getattr(self, "font_choice", ui_scale.DEFAULT),
        })
        return cfg

    def _save_config_to_path(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self._current_config(), f, indent=2, ensure_ascii=False)

    def _apply_config(self, cfg):
        # 順序に意味がある: ブロックタブが textures_dir を確定させる過程で
        # アイテムタブの items_dir も設定されるため、必ずブロック → GUI → アイテムの順。
        self.block_tab.deserialize(cfg)

        self.gui_icon_tab.deserialize(cfg.get("gui_icons", {}))

        ref_dir = cfg.get("gui_icon_reference_dir")
        if ref_dir and os.path.isdir(ref_dir):
            self.gui_icon_tab.set_reference_dir(ref_dir)

        self.item_tab.deserialize(cfg.get("item_textures", {}))

    def _load_config_from_path(self, path):
        with open(path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        self._apply_config(cfg)

    def _migrate_legacy_auto_config_if_needed(self):
        """
        新しい保存先（AUTO_CONFIG_PATH、OS標準のユーザーデータ置き場）にまだ
        設定が無く、旧バージョンの保存先（LEGACY_AUTO_CONFIG_PATH、exe本体と
        同じフォルダ）にだけ設定が残っている場合、一度だけ新しい場所へコピーする。
        これにより、v2.1.3より前から使っている人がバージョンアップしても、
        今回引き継いだこの1回だけは既存の設定が失われない。
        """
        if os.path.exists(AUTO_CONFIG_PATH):
            return  # 既に新しい場所に設定がある（移行済み、または新規に保存済み）
        if not os.path.exists(LEGACY_AUTO_CONFIG_PATH):
            return  # 旧い場所にも何も無い（新規インストール）
        try:
            os.makedirs(os.path.dirname(AUTO_CONFIG_PATH), exist_ok=True)
            shutil.copyfile(LEGACY_AUTO_CONFIG_PATH, AUTO_CONFIG_PATH)
        except Exception:
            pass

    def _auto_load_config(self):
        self._migrate_legacy_auto_config_if_needed()
        if os.path.exists(AUTO_CONFIG_PATH):
            try:
                self._load_config_from_path(AUTO_CONFIG_PATH)
                self.block_tab.set_status(tr("前回の設定（使うマイクラ・出力先など）を読み込みました。新しいパックから始めます"))
                with open(AUTO_CONFIG_PATH, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                self.set_font_choice(saved.get("font_scale", ui_scale.DEFAULT))
                self.set_ui_mode(saved.get("ui_mode", UI_MODE_EASY))
            except Exception:
                pass

    def closeEvent(self, event):
        if not self.gui_icon_tab.confirm_discard_if_dirty(self):
            event.ignore()
            return
        if self.easy_page.has_unsaved_content():
            # 次の起動は空の新しいパックから始まるので、パックにしていない内容は使えなくなる
            ret = QMessageBox.question(
                self, tr("終了"),
                tr("まだパックにしていない内容があります。\n"
                "次に起動したときは新しいパックから始まるので、この内容は使えなくなります"
                "（残したいときは、先に「リソースパックを生成」でパックにしてください）。\n\n終了しますか？"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ret != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        try:
            os.makedirs(os.path.dirname(AUTO_CONFIG_PATH), exist_ok=True)
            self._save_config_to_path(AUTO_CONFIG_PATH)
        except Exception:
            pass
        event.accept()
        if getattr(self, "_restart_after_close", False):
            self._start_again()

    def on_save_config(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("設定を保存"), CONFIG_DEFAULT_NAME, "JSON (*.json)")
        if not path:
            return
        self.easy_page.flush_choices()
        self._save_config_to_path(path)
        self.easy_page.note_settings_saved()  # 保存した内容は、終了しても失われない
        self.block_tab.set_status(tr("設定を保存しました: {0}", path))

    def on_load_config(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("設定を読み込み"), "", "JSON (*.json)")
        if not path:
            return
        self.load_settings_file(path)

    def load_settings_file(self, path):
        """設定ファイルを読み込む。中身が入れ替わるので、まだパックにしていない内容があれば先に確かめる。
        読み込んだ中身は、どのパックとも結びつかない「新しいパック」として扱う（v2.1.15〜）。"""
        if not self.easy_page.confirm_leave_current(tr("設定ファイルを読み込む")):
            return False
        try:
            self._load_config_from_path(path)
        except Exception as e:
            QMessageBox.warning(self, tr("エラー"), tr("読み込みに失敗しました: {0}", e))
            return False
        self.easy_page.note_settings_loaded()
        self.block_tab.set_status(tr("設定を読み込みました: {0}（新しいパックとして作ります）", path))
        return True



BUTTON_STYLESHEET = """
QPushButton {
    background-color: #2f77d8;
    color: white;
    border: 1px solid #1f5aa8;
    border-radius: 4px;
    padding: 6px 14px;
}
QPushButton:hover {
    background-color: #4a90e2;
    border: 1px solid #2f6fc4;
}
QPushButton:pressed {
    background-color: #1c4a86;
    border: 1px solid #123561;
}
QPushButton:checked {
    background-color: #123561;
    border: 2px solid #ffd54a;
}
QPushButton:disabled {
    background-color: #b6bfc9;
    color: #7c8794;
    border: 1px solid #9aa4b0;
}
""" + SCROLLBAR_QSS
# スクロールバー（太く・つまみを大きく）は全タブ・全ダイアログに共通で
# 効かせたいので、アプリ全体のスタイルシート（app.setStyleSheet）に
# 連結している。ui_utils.SCROLLBAR_QSS を参照。


APP_FONT_POINT_SIZE = 10.0  # Windows の標準（9pt・約12px）より1段大きく。項目名や一覧の文字を読みやすく（v2.1.15〜）


def apply_app_font(app):
    font = app.font()
    if font.pointSizeF() < APP_FONT_POINT_SIZE:
        font.setPointSizeF(APP_FONT_POINT_SIZE)
        app.setFont(font)


def main():
    app = QApplication(sys.argv)
    apply_app_font(app)
    app.setStyleSheet(BUTTON_STYLESHEET)
    icon_path = resource_path("icon.ico")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))
    window = OreHighlighterWindow()
    window.show()
    # マイクラを探した後（かんたんモードの内容が決まった後）に、全部の画面が収まる大きさにする
    QTimer.singleShot(0, window.fit_window_to_contents)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()