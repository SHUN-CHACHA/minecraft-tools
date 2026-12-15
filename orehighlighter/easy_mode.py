"""
かんたんモード（v2.1.10〜）

PCに詳しくない人でも、「1. 使うマイクラ → 2. 光らせたい鉱石 → 3. 光り方 → 作る」の
1画面だけでリソースパックを作れるようにするページ。

データは「くわしく設定」（今までのタブの画面）と共通:
  - 使うマイクラの一覧・選択・読み込み・パックの入れ先 … BlockEffectTab のものをそのまま使う
  - 光らせる鉱石と光り方 … BlockEffectTab.target_blocks に書き込む
そのため、かんたんモードで作ってから「くわしく設定」で細かく直すこともできる。
かんたんモードが触るのは鉱石（ORE_GROUPS に載っているブロック）だけで、
くわしく設定で足した鉱石以外のブロック・GUIアイコン・アイテムはそのまま残る。

Copyright (c) 2026 旬茶
Licensed under the MIT License.
"""

from i18n import tr
import json
import os
import zipfile
from collections import Counter

from PIL import Image
from PyQt6.QtCore import Qt, QTimer, QSize
from PyQt6.QtGui import QIcon, QImage, QPixmap
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QComboBox,
    QPushButton, QCheckBox, QToolButton, QButtonGroup, QFrame, QScrollArea,
    QMessageBox, QLineEdit, QRadioButton, QFileDialog,
)

import effect_catalog as EC
import pack_history
from effect_catalog import DEFAULT_BLOCK_SETTINGS

# 鉱石の選択肢（表示名, その鉱石のテクスチャ名, 最初からチェックを入れるか）。
# 深層岩版などはまとめて1つのチェックにする。
# 最初は1つもチェックを入れない（v2.5.2〜。以前はダイヤ・古代の残骸・エメラルド・金・鉄に
# 入れていたが、選んでいない鉱石まで光るパックができてしまうため、光らせる鉱石は自分で選んでもらう）。
ORE_GROUPS = [
    (tr("ダイヤモンド"), ["diamond_ore", "deepslate_diamond_ore"], False),
    (tr("古代の残骸"), ["ancient_debris_side", "ancient_debris_top"], False),
    (tr("エメラルド"), ["emerald_ore", "deepslate_emerald_ore"], False),
    (tr("金"), ["gold_ore", "deepslate_gold_ore"], False),
    (tr("鉄"), ["iron_ore", "deepslate_iron_ore"], False),
    (tr("レッドストーン"), ["redstone_ore", "deepslate_redstone_ore"], False),
    (tr("ラピスラズリ"), ["lapis_ore", "deepslate_lapis_ore"], False),
    (tr("銅"), ["copper_ore", "deepslate_copper_ore"], False),
    (tr("石炭"), ["coal_ore", "deepslate_coal_ore"], False),
    (tr("ネザー金・クォーツ"), ["nether_gold_ore", "nether_quartz_ore"], False),
]
ALL_ORE_FILES = {f"{n}.png" for _label, names, _on in ORE_GROUPS for n in names}
# 最初にチェックを入れる鉱石の表示名（ORE_GROUPS の3つ目が True のもの。今は空）。
# テストでは、以前のおすすめ（ダイヤ・古代の残骸・エメラルド・金・鉄）をここに入れて使う（tests/helpers.py）
DEFAULT_CHECKED = {label for label, _names, on in ORE_GROUPS if on}

# 光り方の選択肢（エフェクト, 表示名, ひとこと説明）
EFFECT_CHOICES = [
    (EC.RAINBOW_OUTLINE, tr("虹色＋枠線"), tr("おすすめ。いちばん見つけやすい")),
    (EC.OUTLINE_RAINBOW, tr("枠線だけ"), tr("元の見た目に、色の変わる枠")),
    (EC.BLINK, tr("点滅"), tr("暗くなったり明るくなったり")),
]
CHOICE_KEYS = {key for key, _name, _desc in EFFECT_CHOICES}

# かんたんモードでは選べないが、見本だけ見せる光り方（v2.1.12〜）。
# 似た見た目のものが並ぶと迷うので選択肢は3つのままにし、残りは「くわしく設定」で選んでもらう。
OTHER_EFFECTS = [
    (EC.RAINBOW, tr("レインボー")),
    (EC.RAINBOW_GRADIENT, tr("斜めグラデ")),
    (EC.OUTLINE, tr("枠線（好きな色）")),
]
OTHER_PREVIEW_PX = 40

# 「今の光り方のまま」（v2.1.12〜）。くわしく設定で3つ以外の光り方にしたパックや、
# 鉱石ごとに光り方を変えたパックを開いたときだけ出す。選んでいる間は、今の光り方と細かい設定を変えない。
KEEP_EFFECT = "keep"

PACK_NEW = "new"    # 新しいパックを作る
PACK_EDIT = "edit"  # 今あるパックを直す
PROJECT_FILE = "oreHighlighterProject.json"

PREVIEW_PX = 64      # 光り方の見本の大きさ
ORE_ICON_PX = 32     # 鉱石のチェックの横に出す絵の大きさ
TICK_MS = 100        # 見本のアニメーションの1コマ（マイクラの2tick＝0.1秒と同じ）

CARD_STYLE = (
    "QFrame#easyCard { background: white; border: 1px solid #c7cbd1; border-radius: 8px; }"
)
STEP_STYLE = "font-size: 17px; font-weight: bold; color: #333; background: transparent;"
HINT_STYLE = "font-size: 13px; color: #666; background: transparent;"
EFFECT_BUTTON_STYLE = (
    "QToolButton { background: #f7f8fa; border: 1px solid #c7cbd1; border-radius: 8px;"
    " padding: 8px; font-size: 14px; color: #333; }"
    "QToolButton:hover { background: #eef3fb; }"
    "QToolButton:checked { background: #e3eefc; border: 2px solid #2f77d8; color: #1c4a86;"
    " font-weight: bold; }"
)
GENERATE_STYLE = (
    "QPushButton#easyGenerateButton {"
    " background: #2e9e5b; color: white; font-size: 18px; font-weight: bold;"
    " padding: 12px 30px; border: none; border-radius: 6px; }"
    "QPushButton#easyGenerateButton:hover { background: #268a4e; }"
    "QPushButton#easyGenerateButton:pressed { background: #1f7441; }"
)


def _pil_to_pixmap(img, size):
    img = img.convert("RGBA").resize((size, size), Image.NEAREST)
    qimg = QImage(img.tobytes("raw", "RGBA"), img.width, img.height, QImage.Format.Format_RGBA8888)
    return QPixmap.fromImage(qimg.copy())


def _placeholder_ore():
    """マイクラを選ぶ前でも光り方の見本が見えるように使う、ダイヤ鉱石っぽい仮の絵。"""
    img = Image.new("RGBA", (16, 16), (125, 125, 125, 255))
    px = img.load()
    for y in range(16):
        for x in range(16):
            if (x * 7 + y * 13) % 11 == 0:
                px[x, y] = (100, 100, 100, 255)
    for x, y in [(3, 3), (4, 3), (3, 4), (10, 5), (11, 5), (11, 6), (5, 10), (6, 10),
                 (6, 11), (12, 11), (12, 12), (8, 8)]:
        px[x, y] = (90, 220, 210, 255)
    return img


DROP_ZONE_STYLE = (
    "QFrame#packDropZone {{ background: {bg}; border: 2px dashed {border}; border-radius: 8px; }}"
)


class PackDropZone(QFrame):
    """パックの zip やフォルダを落とせる点線の枠。ここに落としたものだけを開く。"""

    def __init__(self, on_drop, parent=None):
        super().__init__(parent)
        self.setObjectName("packDropZone")
        self.setAcceptDrops(True)
        self._on_drop = on_drop
        self.setMinimumHeight(34)
        self._set_highlight(False)

    def _set_highlight(self, on):
        self.setStyleSheet(DROP_ZONE_STYLE.format(
            bg="#e3eefc" if on else "#f7f9fc", border="#2f77d8" if on else "#9aa8bb"))

    @staticmethod
    def _path_of(event):
        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        path = urls[0].toLocalFile() if urls else ""
        return path if path and os.path.exists(path) else ""

    def dragEnterEvent(self, event):
        if self._path_of(event):
            event.acceptProposedAction()
            self._set_highlight(True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._set_highlight(False)

    def dropEvent(self, event):
        self._set_highlight(False)
        path = self._path_of(event)
        if path:
            event.acceptProposedAction()
            self._on_drop(path)


class EasyModeTab(QWidget):
    """かんたんモードのページ。block_tab のデータを直接読み書きする。"""

    def __init__(self, block_tab, on_generate, on_open_detail_effects=None, parent=None):
        super().__init__(parent)
        self.block_tab = block_tab
        self._on_generate = on_generate
        self._on_open_detail_effects = on_open_detail_effects  # 「くわしく設定で選ぶ →」で呼ぶ
        self._keep_template = None  # 「今の光り方のまま」で新しく足した鉱石に写す設定（対象ブロックの1件）
        self._textures_dir_for_icons = object()  # 絵を作り直すかどうかの判定用（最初は必ず作る）
        self._frames = {}       # エフェクト → 見本のフレーム（QPixmap のリスト）
        self._tick = 0
        self.pack_mode = None
        self._opened_pack_path = None  # 「今あるパックを直す」で開いたパック（zip かフォルダ）
        # 開いたパック・作ったパックの中身の目印（mark_content_as_pack で記録）。
        # 今の中身がこれと同じなら「まだ手を加えていない」＝消しても作業は失われない。
        self._pack_content_signature = None
        # 起動の準備（前回の設定の読み込み）が終わるまでは、マイクラの切り替えで中身を触らない
        self._ready = False
        # 「新しく作る／直す」の状態が変わったら呼ぶ（くわしく設定の上の表示を合わせる。main が設定）
        self.on_pack_state_changed = None
        # 名前を付けてもらう欄へ移る（main が設定。くわしく設定なら「出力設定」タブの「パック名」へ）
        self.on_need_pack_name = None
        # 自動で付けた名前（PrismOre, PrismOre2…）。名前がこれのまま作ろうとしたら、最初の1回だけ
        # 「この名前で作りますか？」と聞く（v2.5.1〜）。この名前で作ると答えたら None にする
        self._auto_name = None
        # 「今あるパックを直す」で開いたパックを作り直す前に、上書きするか別の名前で保存するか聞く
        # （v2.5.2〜）。開いたときに True、作ったら False（作り直しのたびには聞かない）
        self._ask_before_overwrite = False
        # 「別の名前で保存」を選んだ: 直しているパックでも名前の欄を出す
        self._renaming = False
        # 「今あるパックを直す」を選んだが、まだどのパックも開いていない（開くまでは新しいパックのまま）
        self._choosing_edit = False
        # かんたんモードで鉱石・光り方を選び直したが、まだくわしく設定の「対象ブロック」に書き込んでいない
        self._choices_dirty = False
        self._target_kind = "none"
        self.generate_btn = None
        # くわしく設定で編集した、かんたんモードでは表せない中身（鉱石・光り方の選び直しを止める）
        self._locked_reasons = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(16, 12, 16, 16)
        layout.setSpacing(12)
        scroll = QScrollArea()
        scroll.setWidget(content)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        lead = QLabel(tr("上から順に選んで、緑のボタンを押すだけで、鉱石が光って見えるリソースパックができます。"))
        lead.setWordWrap(True)
        lead.setStyleSheet("font-size: 14px; color: #444;")
        layout.addWidget(lead)

        layout.addWidget(self._build_minecraft_card())
        layout.addWidget(self._build_pack_card())
        layout.addWidget(self._build_ore_card())
        layout.addWidget(self._build_effect_card())

        self.generate_btn = QPushButton(tr("⛏ パックを作ってマイクラに入れる"))
        self.generate_btn.setObjectName("easyGenerateButton")
        self.generate_btn.setStyleSheet(GENERATE_STYLE)
        self.generate_btn.clicked.connect(self.on_generate_clicked)
        layout.addWidget(self.generate_btn)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("font-size: 13px; color: #2f77d8; font-weight: bold;")
        layout.addWidget(self.status_label)

        more = QLabel(
            tr("ブロックを細かく選ぶ・光り方の細かい調整・ハートや照準などのアイコンやアイテムの絵を描く、"
            "といったことは、右上の「くわしく設定」でできます。ここで選んだ内容は、くわしく設定にも引き継がれます。")
        )
        more.setWordWrap(True)
        more.setStyleSheet(HINT_STYLE)
        layout.addWidget(more)
        layout.addStretch(1)

        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._advance_previews)

        self.apply_defaults()
        self._rebuild_pictures()

    # ------------------------------------------------------------------
    # 画面の部品
    # ------------------------------------------------------------------
    def _card(self, step_text, hint_text=None):
        card = QFrame()
        card.setObjectName("easyCard")
        card.setStyleSheet(CARD_STYLE)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 14, 12)
        lay.setSpacing(8)
        title = QLabel(step_text)
        title.setStyleSheet(STEP_STYLE)
        lay.addWidget(title)
        if hint_text:
            hint = QLabel(hint_text)
            hint.setWordWrap(True)
            hint.setStyleSheet(HINT_STYLE)
            lay.addWidget(hint)
        return card, lay

    def _build_minecraft_card(self):
        card, lay = self._card(tr("1. 使うマイクラを選ぶ"), tr("このPCで見つかったマイクラから選んでください。"))
        row = QHBoxLayout()
        self.mc_combo = QComboBox()
        self.mc_combo.setMinimumHeight(30)
        self.mc_combo.setStyleSheet("font-size: 14px;")
        self.mc_combo.activated.connect(self.on_mc_chosen)
        row.addWidget(self.mc_combo, 1)
        self.rescan_btn = QPushButton(tr("探し直す"))
        self.rescan_btn.clicked.connect(self.on_rescan)
        row.addWidget(self.rescan_btn)
        lay.addLayout(row)
        self.mc_info_label = QLabel("")
        self.mc_info_label.setWordWrap(True)
        self.mc_info_label.setStyleSheet("font-size: 13px; color: #2e7d4f; background: transparent;")
        lay.addWidget(self.mc_info_label)
        return card

    def _build_ore_card(self):
        card, lay = self._card(tr("3. 光らせたい鉱石を選ぶ"), tr("深層岩の鉱石も、いっしょに光ります。"))
        # くわしく設定で編集した、かんたんモードでは表せない中身のときの案内（v2.1.15〜）
        self.lock_label = QLabel("")
        self.lock_label.setWordWrap(True)
        self.lock_label.setStyleSheet(
            "font-size: 13px; color: #8a4b00; background: #fff4e0; border: 1px solid #f0c27a;"
            " border-radius: 4px; padding: 6px 8px;")
        self.lock_label.setVisible(False)
        lay.addWidget(self.lock_label)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(6)
        self.ore_checks = []
        for i, (label, names, _on) in enumerate(ORE_GROUPS):
            cb = QCheckBox(label)
            # スタイルシートを付けるとチェック済みの印が白く消えてしまうので、フォントで大きくする
            font = cb.font()
            font.setPixelSize(14)
            cb.setFont(font)
            cb.setIconSize(QSize(ORE_ICON_PX, ORE_ICON_PX))
            cb.ore_names = names
            cb.clicked.connect(self._mark_choices_dirty)
            self.ore_checks.append(cb)
            grid.addWidget(cb, i // 5, i % 5)
        lay.addLayout(grid)
        btn_row = QHBoxLayout()
        all_btn = self.all_ores_btn = QPushButton(tr("全部選ぶ"))
        all_btn.clicked.connect(lambda: (self._set_all_ores(True), self._mark_choices_dirty()))
        none_btn = self.no_ores_btn = QPushButton(tr("全部はずす"))
        none_btn.clicked.connect(lambda: (self._set_all_ores(False), self._mark_choices_dirty()))
        btn_row.addWidget(all_btn)
        btn_row.addWidget(none_btn)
        btn_row.addStretch(1)
        lay.addLayout(btn_row)
        return card

    def _build_effect_card(self):
        card, lay = self._card(tr("4. 光り方を選ぶ"))
        row = QHBoxLayout()
        row.setSpacing(10)
        self.effect_group = QButtonGroup(self)
        self.effect_group.setExclusive(True)
        self.effect_group.buttonClicked.connect(lambda _b: self._mark_choices_dirty())
        self.effect_buttons = {}
        for key, name, desc in EFFECT_CHOICES:
            btn = QToolButton()
            btn.setCheckable(True)
            btn.setText(f"{name}\n{desc}")
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            btn.setIconSize(QSize(PREVIEW_PX, PREVIEW_PX))
            btn.setMinimumWidth(170)
            btn.setStyleSheet(EFFECT_BUTTON_STYLE)
            btn.effect_key = key
            self.effect_group.addButton(btn)
            self.effect_buttons[key] = btn
            row.addWidget(btn)
        # 「今の光り方のまま」。3つ以外の光り方のパックを開いたときだけ見せる
        keep = QToolButton()
        keep.setCheckable(True)
        keep.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        keep.setIconSize(QSize(PREVIEW_PX, PREVIEW_PX))
        keep.setMinimumWidth(170)
        keep.setStyleSheet(EFFECT_BUTTON_STYLE)
        keep.effect_key = KEEP_EFFECT
        keep.setVisible(False)
        self.effect_group.addButton(keep)
        self.effect_buttons[KEEP_EFFECT] = keep
        row.addWidget(keep)
        row.addStretch(1)
        lay.addLayout(row)

        # ほかの光り方の見本（選べない。くわしく設定へ案内する）
        other_title = QLabel(tr("ほかの光り方（「くわしく設定」で選べます）"))
        other_title.setStyleSheet(HINT_STYLE)
        lay.addWidget(other_title)
        other_row = QHBoxLayout()
        other_row.setSpacing(14)
        self.other_effect_labels = {}
        for key, name in OTHER_EFFECTS:
            pic = QLabel()
            pic.setFixedSize(OTHER_PREVIEW_PX, OTHER_PREVIEW_PX)
            pic.setToolTip(tr("「{0}」はくわしく設定のブロックエフェクトで選べます", name))
            text = QLabel(name)
            text.setStyleSheet("font-size: 13px; color: #555; background: transparent;")
            other_row.addWidget(pic)
            other_row.addWidget(text)
            self.other_effect_labels[key] = pic
        self.open_detail_effects_btn = QPushButton(tr("くわしく設定で選ぶ →"))
        self.open_detail_effects_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_detail_effects_btn.setStyleSheet(
            "QPushButton { border: none; background: transparent; color: #2f77d8;"
            " font-size: 13px; font-weight: bold; text-decoration: underline; padding: 2px 4px; }"
            "QPushButton:hover { color: #1c4a86; }")
        self.open_detail_effects_btn.clicked.connect(self.on_open_detail_effects)
        other_row.addSpacing(6)
        other_row.addWidget(self.open_detail_effects_btn)
        other_row.addStretch(1)
        lay.addLayout(other_row)
        return card

    def _build_pack_card(self):
        card, lay = self._card(tr("2. 新しく作る？ 今あるパックを直す？"))
        row = QHBoxLayout()
        row.setSpacing(24)
        self.new_radio = QRadioButton(tr("新しいパックを作る"))
        self.edit_radio = QRadioButton(tr("今あるパックを直す（鉱石を足す・光り方を変える）"))
        self.pack_mode_group = QButtonGroup(self)
        for rb in (self.new_radio, self.edit_radio):
            font = rb.font()
            font.setPixelSize(14)
            rb.setFont(font)
            self.pack_mode_group.addButton(rb)
            row.addWidget(rb)
        row.addStretch(1)
        self.new_radio.clicked.connect(lambda: self.choose_pack_mode(PACK_NEW))
        self.edit_radio.clicked.connect(lambda: self.choose_pack_mode(PACK_EDIT))
        top = QHBoxLayout()
        top.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(8)
        left.addLayout(row)
        top.addLayout(left, 1)
        lay.addLayout(top)

        # 新しく作るとき: パックの名前
        self.new_panel = QWidget()
        nl = QVBoxLayout(self.new_panel)
        nl.setContentsMargins(0, 0, 0, 0)
        nl.setSpacing(4)
        name_hint = QLabel(tr("パックの名前（マイクラの「リソースパック」画面に、この名前で出ます）"))
        name_hint.setStyleSheet(HINT_STYLE)
        nl.addWidget(name_hint)
        # くわしく設定の「出力設定」タブのパック名と同じ値（どちらで変えても、もう一方に写す）
        self.pack_name_edit = QLineEdit(self.block_tab.pack_name_edit.text())
        self.pack_name_edit.setMinimumHeight(30)
        self.pack_name_edit.setStyleSheet("font-size: 14px;")
        self.pack_name_edit.setPlaceholderText("PrismOre")
        self.pack_name_edit.textEdited.connect(self._on_name_edited)
        self.block_tab.pack_name_edit.textChanged.connect(self._on_detail_name_changed)
        nl.addWidget(self.pack_name_edit)
        self.name_state_label = QLabel("")
        self.name_state_label.setWordWrap(True)
        self.name_state_label.setStyleSheet("font-size: 13px; background: transparent;")
        nl.addWidget(self.name_state_label)
        left.addWidget(self.new_panel)

        # 今あるパックを直すとき: どのパックか
        self.edit_panel = QWidget()
        el = QVBoxLayout(self.edit_panel)
        el.setContentsMargins(0, 0, 0, 0)
        el.setSpacing(4)
        prow = QHBoxLayout()
        pl = QLabel(tr("直すパック:"))
        pl.setStyleSheet("font-size: 14px; background: transparent;")
        prow.addWidget(pl)
        self.pack_combo = QComboBox()
        self.pack_combo.setMinimumHeight(30)
        self.pack_combo.setStyleSheet("font-size: 14px;")
        self.pack_combo.activated.connect(self.on_pack_chosen)
        prow.addWidget(self.pack_combo, 1)
        # 「直す」で作り直す前の元のパックは、自動でバックアップしている（v2.1.15〜）。そこから戻す
        self.backup_btn = QPushButton(tr("バックアップから戻す…"))
        self.backup_btn.setToolTip(tr("「直す」で作り直す前のパックに戻します（パックごとに直近5個まで残っています）。"))
        self.backup_btn.clicked.connect(self.on_backup_clicked)
        prow.addWidget(self.backup_btn)
        el.addLayout(prow)
        left.addWidget(self.edit_panel)
        # ほかの場所のパックは、右の点線の枠（ラジオボタンの行とドロップダウンの行の2行分）に落とす。
        # 画面のほかの場所に落としても何もしない。
        self.drop_zone = PackDropZone(self.open_pack_path)
        self.drop_zone.setToolTip(
            tr("このツールで作ったパックの zip やフォルダを、ここにドラッグ＆ドロップすると開けます。") + chr(10) +
            tr("直したパックは 1. で選んだマイクラに入れます（元の場所のパックはそのまま残ります）。"))
        dz = QHBoxLayout(self.drop_zone)
        dz.setContentsMargins(14, 6, 10, 6)
        dz.setSpacing(8)
        drop_text = QLabel(tr("📦 ほかの場所のパックは、") + chr(10) + tr("　 ここにドラッグ＆ドロップ"))
        drop_text.setStyleSheet("font-size: 14px; color: #34495e; background: transparent; border: none;")
        dz.addWidget(drop_text, 1)
        self.browse_pack_btn = QPushButton(tr("選ぶ…"))
        self.browse_pack_btn.clicked.connect(self.on_browse_pack)
        dz.addWidget(self.browse_pack_btn)
        top.addWidget(self.drop_zone, 1)
        self.edit_state_label = QLabel("")
        self.edit_state_label.setWordWrap(True)
        self.edit_state_label.setStyleSheet("font-size: 13px; color: #2e7d4f; background: transparent;")
        lay.addWidget(self.edit_state_label)  # 説明は枠の下に、カードの横幅いっぱいで出す
        self._show_pack_mode(PACK_NEW)
        return card

    def _on_name_edited(self, text):
        self.block_tab.pack_name_edit.setText(text)

    def _on_detail_name_changed(self, text):
        if self.pack_name_edit.text() != text:
            self.pack_name_edit.setText(text)
        self.update_name_state()

    def generation_target(self):
        """作るとどうなるか（かんたん・くわしく設定 共通。v2.1.15〜）。(種類, zip のパス) を返す。
        - "new"  : その名前のパックは出力先にまだ無い → 新しいパックとして作る
        - "self" : 「直す」で開いた（作った）パックそのもの → 作り直す（その前に元のパックをバックアップ）
        - "taken": 同じ名前の別のパックがある → 作るときに、上書きしてよいか聞く
          （以前は作らずに名前を変えてもらっていた。v2.4.1〜 聞いてから、バックアップして上書き）
        - "noname": パックの名前が空 → 作らずに、名前を付けてもらう
          （以前は黙って「PrismOre」という名前で作っていた。v2.4.1〜）
        - "none" : 出力先がまだ決まっていない"""
        bt = self.block_tab
        if not bt.pack_name_edit.text().strip():
            return "noname", None
        out = bt.output_dir
        if not out:
            return "none", None
        name = bt.get_pack_name()
        zip_path = os.path.join(out, name + ".zip")
        existing = [p for p in (zip_path, os.path.join(out, name)) if os.path.exists(p)]
        if not existing:
            return "new", zip_path
        opened = self._opened_pack_path
        if self.pack_mode == PACK_EDIT and opened:
            o = os.path.normcase(os.path.abspath(opened))
            # zip とフォルダが両方あるときは、両方とも開いたパックでなければ別のパックを消してしまう
            if all(os.path.normcase(os.path.abspath(p)) == o for p in existing):
                return "self", zip_path
        return "taken", zip_path

    def _opened_name(self):
        p = (self._opened_pack_path or "").rstrip("\\/")
        base = os.path.basename(p)
        return base[:-4] if base.lower().endswith(".zip") else base

    def _extras_note(self):
        """かんたんモードには出ない中身（鉱石以外のブロック・アイコン・アイテムの絵）の案内。"""
        bt = self.block_tab
        parts = []
        others = [b for b in bt.target_blocks if b.get("filename") not in ALL_ORE_FILES]
        if others:
            parts.append(tr("鉱石以外のブロック{0}件", len(others)))
        n = bt.gui_icon_tab.get_filled_count()
        if n:
            parts.append(tr("アイコン{0}件", n))
        n = bt.item_tab.get_filled_count()
        if n:
            parts.append(tr("アイテムの絵{0}件", n))
        if not parts:
            return ""
        return (tr("\nこのパックには、") + tr("・").join(parts)
                + tr("も入っています（くわしく設定で見られます。作り直しても、そのまま入ります）。"))

    def taken_message(self):
        name = self.block_tab.get_pack_name()
        dest = self.block_tab.output_destination_name()
        where = f"「{dest}」" if dest else tr("出力先")
        return (tr("{0}には「{1}」という別のパックがもうあります。\n上書きしますか？ それとも別の名前で保存しますか？\n（上書きする前のパックは、自動でバックアップします）", where, name))

    def self_overwrite_message(self):
        return (tr("開いているパック「{0}」を、今の内容で上書きしますか？ それとも別の名前で保存しますか？\n"
                   "（上書きする前のパックは、自動でバックアップします。別の名前で保存すると、元のパックはそのまま残ります）",
                   self.block_tab.get_pack_name()))

    def ask_overwrite_or_rename(self, kind):
        """同じ名前のパックがあるとき・開いたパックを作り直すときに、上書きするか別の名前で保存するか聞く
        （v2.5.2〜。以前は「上書きしてよいか」のはい／いいえだけで、別の名前にするには
        自分で名前の欄を探す必要があった）。"overwrite"・"rename"・"cancel" を返す。
        「別の名前で保存」なら、名前の欄へ移る（くわしく設定は「出力設定」タブの「パック名」）。"""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(tr("上書きの確認"))
        box.setText(self.taken_message() if kind == "taken" else self.self_overwrite_message())
        overwrite_btn = box.addButton(tr("上書きする"), QMessageBox.ButtonRole.AcceptRole)
        rename_btn = box.addButton(tr("別の名前で保存"), QMessageBox.ButtonRole.ActionRole)
        cancel_btn = box.addButton(tr("やめる"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(overwrite_btn if kind == "self" else rename_btn)
        box.setEscapeButton(cancel_btn)
        box.exec()
        clicked = box.clickedButton()
        if clicked is overwrite_btn:
            return "overwrite"
        if clicked is rename_btn:
            self._renaming = True
            self.update_name_state()
            self.focus_pack_name()
            return "rename"
        return "cancel"

    def _existing_pack_paths(self):
        """出力先にある、今の名前のパック（zip とフォルダ）。"""
        bt = self.block_tab
        if not bt.output_dir:
            return []
        root = os.path.join(bt.output_dir, bt.get_pack_name())
        return [p for p in (root + ".zip", root) if os.path.exists(p)]

    def update_name_state(self):
        """作るとどうなるか（新しく作る・作り直す・同じ名前があって作れない）を、名前の下と
        「直す」の欄に出し、くわしく設定の上の表示も合わせる。"""
        kind, _zip = self.generation_target()
        self._target_kind = kind
        name = self.block_tab.get_pack_name()
        edit_look = self.pack_mode == PACK_EDIT or self._choosing_edit
        # 名前の欄: 新しく作るとき。ほかの場所のパックを直すときも、入れ先で名前がぶつかることがあるので出す
        edit_other = (self.pack_mode == PACK_EDIT and not self._choosing_edit
                      and kind != "self" and self._opened_pack_path is not None)
        self.new_panel.setVisible(not edit_look or edit_other or self._renaming)
        if kind == "noname":
            self.name_state_label.setStyleSheet("font-size: 13px; color: #c0392b; font-weight: bold; background: transparent;")
            self.name_state_label.setText(tr("⚠ パックの名前が空です。名前を付けてください。"))
        elif kind == "taken":
            self.name_state_label.setStyleSheet("font-size: 13px; color: #c0392b; font-weight: bold; background: transparent;")
            self.name_state_label.setText(
                tr("⚠ 「{0}」という別のパックが入れ先にもうあります。作るときに、上書きするか別の名前で保存するか聞きます。", name))
        elif kind == "new":
            self.name_state_label.setStyleSheet("font-size: 13px; color: #2e7d4f; background: transparent;")
            self.name_state_label.setText(tr("「{0}」という新しいパックとして作ります。", name))
        else:
            self.name_state_label.setText("")

        if self._choosing_edit:
            if self.pack_combo.count():
                text = (tr("直すパックを、上の一覧から選んでください（ほかの場所のパックは、右の点線の枠に"
                        "ドラッグ＆ドロップ）。選ぶまでは、新しいパックのままです。"))
            else:
                text = (tr("このマイクラには、まだこのツールで作ったパックがありません。ほかの場所のパックは、"
                        "右の点線の枠にドラッグ＆ドロップして開けます。開くまでは、新しいパックのままです。"))
        elif self.pack_mode == PACK_EDIT:
            opened = self._opened_pack_path
            if kind == "self" and self._renaming:
                text = (tr("「{0}」を開いています。上の名前の欄で新しい名前を付けて緑のボタンを押すと、別のパックとして保存します（元の「{0}」はそのままです）。", name))
            elif kind == "self":
                text = (tr("「{0}」を開いています。鉱石や光り方を変えて緑のボタンを押すと、このパックを作り直します（作り直す前の元のパックは、自動でバックアップします）。", name))
            elif self._renaming and kind in ("new", "taken"):
                text = (tr("「{0}」を開いています。緑のボタンを押すと、「{1}」という別のパックとして保存します（元の「{0}」はそのままです）。", self._opened_name(), name))
            elif opened and not os.path.exists(opened):
                text = (tr("開いていたパック「{0}」が見つかりません（消したか、名前を変えたようです）。緑のボタンを押すと、新しいパックとして作ります。", self._opened_name()))
            else:
                text = (tr("ほかの場所の「{0}」を開いています。緑のボタンを押すと、1. で選んだマイクラに新しいパックとして入れます（元の場所のパックはそのままです）。", self._opened_name()))
            text += self._extras_note()
        else:
            text = ""
        self.edit_state_label.setText(text)
        self.edit_state_label.setVisible(edit_look)
        if self.generate_btn is not None:
            # 名前が空・同じ名前のときも押せる（押したときに案内・確認を出す）
            self.generate_btn.setEnabled(not self._choosing_edit)
        if self.on_pack_state_changed:
            self.on_pack_state_changed()

    def _show_pack_mode(self, mode):
        """「新しく作る／直す」の状態を決め、ラジオボタンと下に出す欄を合わせる（中身は変えない）。"""
        self.pack_mode = mode
        self._choosing_edit = False
        self._show_radios()
        self.update_name_state()

    def _show_radios(self):
        edit_look = self.pack_mode == PACK_EDIT or self._choosing_edit
        self.new_radio.setChecked(not edit_look)
        self.edit_radio.setChecked(edit_look)
        self.edit_panel.setVisible(edit_look)

    def choose_pack_mode(self, mode):
        """ラジオボタンを押したとき。"""
        if mode == PACK_NEW:
            if self.pack_mode == PACK_NEW:
                if self._choosing_edit:
                    self._show_pack_mode(PACK_NEW)  # まだ何も開いていない: 表示を戻すだけ
                return
            self.start_new_pack()
            return
        if self.pack_mode == PACK_EDIT or self._choosing_edit:
            return
        # 実際にパックを開くまでは「新しいパック」のまま（勝手にどれかを開かない）。直すパックを選んでもらう
        self._choosing_edit = True
        self.refresh_pack_list()
        self._show_radios()
        self.update_name_state()

    def confirm_leave_current(self, doing):
        """今の内容から離れてよいか（新しく作る・パックを開く・マイクラを替える・設定を読み込む 共通。v2.1.15〜）。
        描きかけのアイコンと、まだパックにしていない内容があるときだけ聞く。離れてよければ True。"""
        if not self.block_tab.gui_icon_tab.confirm_discard_if_dirty(self):
            return False
        if not self.has_unsaved_content():
            return True
        ret = QMessageBox.question(
            self, tr("今の内容が消えます"),
            tr("まだパックにしていない内容があります。{0}と、この内容は消えます。\n（これまでに作ったパックは、マイクラの中にそのまま残ります。）\n\nよろしいですか？", doing),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return ret == QMessageBox.StandardButton.Yes

    def start_new_pack(self, ask=True):
        """今の設定を空にして、おすすめの初期状態から新しいパックを作り始める。"""
        bt = self.block_tab
        if ask and not self.confirm_leave_current(tr("新しいパックを作り始める")):
            self._show_pack_mode(self.pack_mode or PACK_NEW)
            return False
        bt.clear_all_content()
        self.sync_choices()  # おすすめの初期状態にし、選び直しの止めも外す
        self._opened_pack_path = None
        self._pack_content_signature = None
        self._choices_dirty = False
        self._ask_before_overwrite = False
        self._renaming = False
        self._auto_name = self.unique_pack_name()
        bt.pack_name_edit.setText(self._auto_name)
        self._show_pack_mode(PACK_NEW)
        self.status_label.setText(tr("新しいパックを作る準備ができました。鉱石と光り方を選んで、緑のボタンを押してください。"))
        return True

    def unique_pack_name(self, base="PrismOre"):
        """入れ先にまだ無い名前（PrismOre, PrismOre2, …）を返す。"""
        out = self._destination_dir()
        name, i = base, 2
        while out and (os.path.exists(os.path.join(out, name + ".zip"))
                       or os.path.isdir(os.path.join(out, name))):
            name, i = f"{base}{i}", i + 1
        return name

    def _destination_dir(self):
        """パックを入れる場所＝1. で選んだマイクラの resourcepacks（無ければ今の出力先）。"""
        bt = self.block_tab
        idx = bt.mc_target_combo.currentIndex()
        if 0 <= idx < len(bt._mc_targets):
            return bt._mc_targets[idx].resourcepacks_dir
        return bt.output_dir

    def _editing_in_place(self):
        """この画面で開いた（または作った）パックが、1. で選んだマイクラの中にあるもの
        （作ると同じパックを作り直す）なら True。上書きの確認を省くのはこのときだけ。"""
        dest = self._destination_dir()
        if not dest:
            return False
        if self._opened_pack_path is None:
            return False  # 前回の続き（パックの中身と同じとは限らない）
        parent = os.path.dirname(os.path.abspath(self._opened_pack_path))
        return os.path.normcase(parent) == os.path.normcase(os.path.abspath(dest))

    def _is_ore_pack(self, path):
        """このツールで作ったパック（中に oreHighlighterProject.json がある）か。"""
        if os.path.isdir(path):
            return self.block_tab._find_project_file(path) is not None
        try:
            with zipfile.ZipFile(path) as z:
                return any(n == PROJECT_FILE or (n.endswith("/" + PROJECT_FILE) and n.count("/") == 1)
                           for n in z.namelist())
        except Exception:
            return False

    def list_packs(self):
        """1. で選んだマイクラにある、このツールで作ったパックの一覧 [(名前, パス)]。"""
        dest = self._destination_dir()
        if not dest or not os.path.isdir(dest):
            return []
        packs = []
        for entry in sorted(os.listdir(dest), key=str.lower):
            path = os.path.join(dest, entry)
            if entry.lower().endswith(".zip") and os.path.isfile(path):
                name = entry[:-4]
            elif os.path.isdir(path):
                name = entry
            else:
                continue
            if self._is_ore_pack(path):
                packs.append((name, path))
        return packs

    def refresh_pack_list(self):
        packs = self.list_packs()
        name = self.block_tab.get_pack_name()
        self.pack_combo.blockSignals(True)
        self.pack_combo.clear()
        for n, pth in packs:
            self.pack_combo.addItem(n, pth)
        self.pack_combo.setPlaceholderText(
            tr("ほかの場所から開いたパック「{0}」", name) if self._opened_pack_path else tr("直すパックを選んでください"))
        self.pack_combo.setCurrentIndex(next((i for i, (n, _p) in enumerate(packs) if n == name), -1))
        self.pack_combo.blockSignals(False)
        return packs

    def on_pack_chosen(self, index):
        path = self.pack_combo.itemData(index)
        if path:
            self.open_pack_path(path)

    def on_browse_pack(self):
        start = self._destination_dir() or os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(self, tr("直すパック（zip）を選ぶ"), start, "Zip files (*.zip)")
        if path:
            self.open_pack_path(path)

    def open_pack_path(self, path):
        """パック（zip かフォルダ）を開いて、その中身の設定にする。作り直したパックは 1. のマイクラに入れる。
        まだパックにしていない内容があれば、開く前に確認する（くわしく設定と同じ。block_tab 側で聞く）。"""
        bt = self.block_tab
        dest = self._destination_dir()
        if not bt.textures_dir or not dest:
            QMessageBox.information(self, tr("パックを開く"), tr("先に「1. 使うマイクラを選ぶ」で、マイクラを選んでください。"))
            self.refresh_pack_list()
            return False
        if not bt.open_pack(path, output_dir=dest):
            self.refresh_pack_list()  # 選びかけた一覧を元に戻す
            return False
        if bt.on_pack_opened is None:
            self.note_pack_opened(path)
        self.status_label.setText(
            tr("「{0}」を開きました。鉱石や光り方を変えて、緑のボタンで作り直せます。", bt.get_pack_name()))
        return True

    def restore_backup(self, backup_path, pack_path):
        """「バックアップから戻す」。バックアップの中身を開き、直す相手は元のパックにする
        （作ると、元のパックがこの内容に戻る）。"""
        bt = self.block_tab
        if not bt.textures_dir:
            QMessageBox.information(self, tr("バックアップから戻す"), tr("先に使うマイクラを選んでください。"))
            return False
        out = os.path.dirname(pack_path)
        if not os.path.isdir(out):
            # 元のパックの場所ごと無い（マイクラを消した など）: 今選んでいるマイクラに入れる
            out = self._destination_dir()
            if not out:
                QMessageBox.information(self, tr("バックアップから戻す"), tr("先に使うマイクラを選んでください。"))
                return False
        if not bt.open_pack(backup_path, output_dir=out):
            return False
        base = os.path.basename(pack_path.rstrip("\\/"))
        bt.pack_name_edit.setText(base[:-4] if base.lower().endswith(".zip") else base)
        same_place = os.path.normcase(os.path.abspath(os.path.dirname(pack_path))) == os.path.normcase(os.path.abspath(out))
        self._opened_pack_path = pack_path if same_place else None
        self._ask_before_overwrite = same_place
        self._renaming = False
        self._pack_content_signature = None  # マイクラの中のパックとは、まだ違う内容
        if self._opened_pack_path is None:
            self._show_pack_mode(PACK_NEW)  # 元の場所が無いので、新しいパックとして作る
            msg = tr("「{0}」のバックアップを開きました。元の場所が無いので、新しいパックとして作ります。", bt.get_pack_name())
        else:
            self._show_pack_mode(PACK_EDIT)
            msg = tr("「{0}」のバックアップを開きました。作ると、元のパックがこの内容に戻ります。", bt.get_pack_name())
        self.status_label.setText(msg)
        bt.set_status(msg)
        return True

    def build_backup_menu(self, menu):
        """「バックアップから戻す」のメニューを menu に作る（かんたん・くわしく設定 共通）。"""
        backups = pack_history.list_backups()
        if not backups:
            act = menu.addAction(tr("（まだバックアップはありません。「直す」で作り直すと、作り直す前のパックが残ります）"))
            act.setEnabled(False)
            return
        for name, pack_path, when, path in backups:
            gone = "" if os.path.exists(pack_path) else tr("　（元のパックは消えています）")
            act = menu.addAction(f"{name}　{when.strftime('%m/%d %H:%M')}{gone}")
            act.setToolTip(pack_path)
            act.triggered.connect(lambda _c=False, b=path, p=pack_path: self.restore_backup(b, p))

    def on_backup_clicked(self):
        from PyQt6.QtWidgets import QMenu
        menu = QMenu(self)
        self.build_backup_menu(menu)
        menu.exec(self.backup_btn.mapToGlobal(self.backup_btn.rect().bottomLeft()))

    # ------------------------------------------------------------------
    # 状態の受け渡し（くわしく設定と共通のデータ）
    # ------------------------------------------------------------------
    def apply_defaults(self):
        for cb, (label, _names, _on) in zip(self.ore_checks, ORE_GROUPS):
            cb.setTristate(False)
            cb.setChecked(label in DEFAULT_CHECKED)
        self._show_keep(None)
        self.effect_buttons[EC.RAINBOW_OUTLINE].setChecked(True)

    def chosen_effect(self):
        btn = self.effect_group.checkedButton()
        return btn.effect_key if btn else EC.RAINBOW_OUTLINE

    def chosen_ore_names(self):
        return [n for cb in self.ore_checks if cb.isChecked() for n in cb.ore_names]

    def _set_all_ores(self, on):
        for cb in self.ore_checks:
            cb.setChecked(on)

    def sync_all(self):
        """くわしく設定の状態を、この画面に写す（かんたんモードを開いたときに呼ぶ）。"""
        self.sync_minecraft()
        self.sync_choices()

    def sync_minecraft(self):
        bt = self.block_tab
        self.mc_combo.blockSignals(True)
        self.mc_combo.clear()
        for t in bt._mc_targets:
            self.mc_combo.addItem(t.label)
        self.mc_combo.setPlaceholderText(
            tr("使うマイクラを選んでください") if bt._mc_targets
            else tr("マイクラが見つかりませんでした（くわしく設定の「読み込み」タブで手動で読み込めます）")
        )
        self.mc_combo.setCurrentIndex(bt.mc_target_combo.currentIndex())
        self.mc_combo.blockSignals(False)
        self.mc_info_label.setText(bt.mc_target_info_label.text())
        # 「新しく作る／直す」は、ボタンで選んだ状態をそのまま見せる（名前から推測して切り替えない。v2.1.15〜）
        self.refresh_pack_list()
        if (self.pack_mode == PACK_NEW and not self.has_content()
                and self.block_tab.get_pack_name() != self.unique_pack_name(self.block_tab.get_pack_name())):
            # まだ何も入れていない新しいパックの名前が、このマイクラのパックと同じなら、空いている名前にする
            was_auto = self.block_tab.get_pack_name() == self._auto_name
            new_name = self.unique_pack_name(self.block_tab.get_pack_name())
            bt.pack_name_edit.setText(new_name)
            if was_auto:
                self._auto_name = new_name
        self._show_pack_mode(self.pack_mode or PACK_NEW)
        self._rebuild_pictures()

    def _content_signature(self):
        """今の中身（ブロック・GUIアイコン・アイテム・パックアイコン）の目印。
        マイクラを替えると変わる絵の場所（path など）は除いて比べる。"""
        bt = self.block_tab

        def strip(value):
            if isinstance(value, dict):
                return {k: strip(v) for k, v in value.items() if k not in ("path", "items_dir")}
            if isinstance(value, list):
                return [strip(v) for v in value]
            return value

        data = {
            "blocks": strip(bt.target_blocks),
            "gui": bt.gui_icon_tab.serialize(),
            "items": strip(bt.item_tab.serialize()),
            "icon": bt.pack_icon_path,
        }
        return json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)

    def mark_content_as_pack(self):
        """今の中身は「パックになっている」として覚えておく（パックを開いたとき・作ったとき）。"""
        self._pack_content_signature = self._content_signature()

    def has_content(self):
        bt = self.block_tab
        return bool(bt.target_blocks or bt.gui_icon_tab.get_filled_count()
                    or bt.item_tab.get_filled_count())

    def has_unsaved_content(self):
        """まだパックにしていない（開いた・作ったパックから手を加えた）中身があるか。"""
        if self._choices_dirty:
            return True
        if not self.has_content():
            return False
        sig = self._content_signature()
        return sig != self._pack_content_signature

    def _mark_choices_dirty(self):
        self._choices_dirty = True

    def flush_choices(self):
        """かんたんモードで選び直した鉱石・光り方を、くわしく設定の「対象ブロック」に書き込む
        （作る前にくわしく設定へ切り替えても、選んだ内容が渡るように）。"""
        if self._choices_dirty:
            self.apply_to_block_tab(quiet=True)

    # ------------------------------------------------------------------
    # 「新しく作る／直す」の切り替わり（かんたん・くわしく設定 共通。v2.1.15〜）
    # ------------------------------------------------------------------
    def begin_session(self):
        """起動したときは、いつも空の新しいパックから始める。
        前回の設定から引き継ぐのは、使うマイクラ・出力先・表示モードなどの設定だけ。
        前のパックを直すときは「今あるパックを直す」で開く（パックは複数あって当たり前なので、
        どれを直すかは毎回選んでもらう）。"""
        self.start_new_pack(ask=False)
        self.status_label.setText("")
        self._ready = True

    def note_pack_opened(self, path):
        """パックを開いた（かんたん・くわしく設定のどちらからでも）。以後はそのパックを直す。"""
        self._opened_pack_path = path
        self._auto_name = None  # 名前は開いたパックのもの
        self._ask_before_overwrite = True
        self._renaming = False
        self.sync_choices()
        self.mark_content_as_pack()
        self.refresh_pack_list()
        self._show_pack_mode(PACK_EDIT)

    def note_pack_generated(self):
        """パックを作った（かんたん・くわしく設定のどちらからでも）。以後はできたパックを直す。"""
        bt = self.block_tab
        out = bt.output_dir
        self._opened_pack_path = os.path.join(out, bt.get_pack_name() + ".zip") if out else None
        self._choices_dirty = False
        self._auto_name = None  # 同じパックを作り直すときは、もう聞かない
        self._ask_before_overwrite = False
        self._renaming = False
        self.mark_content_as_pack()
        self.refresh_pack_list()
        self._show_pack_mode(PACK_EDIT)

    def focus_pack_name(self):
        """名前を付けてもらう欄へ移り、すぐ打てるように選んだ状態にする。
        くわしく設定では main が「出力設定」タブの「パック名」へ移す（on_need_pack_name）。"""
        if self.on_need_pack_name and self.on_need_pack_name():
            return
        self.pack_name_edit.setFocus()
        self.pack_name_edit.selectAll()

    def confirm_auto_name(self):
        """自動で付けた名前のまま作ろうとしたとき、最初の1回だけ聞く。作ってよければ True。
        ボタンは Qt の Yes／No（英語）だと分かりにくいので、日本語の文のボタンにする。"""
        name = self.block_tab.get_pack_name()
        if not self._auto_name or name != self._auto_name:
            return True
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(tr("パックの名前"))
        box.setText(tr("「{0}」という名前でパックを作ります。\n名前を変えますか？", name))
        use_btn = box.addButton(tr("この名前で作る"), QMessageBox.ButtonRole.AcceptRole)
        rename_btn = box.addButton(tr("名前を変える"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(use_btn)
        box.setEscapeButton(rename_btn)
        box.exec()
        # ✕ や Esc で閉じたときも「名前を変える」になる（setEscapeButton）。
        # 「名前を変える」以外（＝「この名前で作る」）なら作る
        if box.clickedButton() is rename_btn:
            self.focus_pack_name()
            return False
        self._auto_name = None
        return True

    def after_minecraft_changed(self):
        """使うマイクラを替えた（かんたん・くわしく設定のどちらからでも）。
        直していたパックはそのマイクラには無いので、新しいパックとして始める。
        パックにしていない内容があるときだけ、消してよいか聞く。"""
        if not self._ready:
            return
        if self.pack_mode == PACK_EDIT and self._editing_in_place():
            return  # 公式ランチャーのバージョン違いなど、パックの置き場所が同じなら直し続ける
        if not (self.pack_mode == PACK_EDIT or self.has_content()):
            self.update_name_state()
            return
        if not self.confirm_leave_current(tr("マイクラを替えて新しいパックにする")):
            # 消さないと答えた: 今の内容のまま、このマイクラに新しいパックとして作る
            self._opened_pack_path = None
            self._pack_content_signature = None
            self._show_pack_mode(PACK_NEW)
            return
        self.start_new_pack(ask=False)
        self.status_label.setText(
            tr("マイクラを替えたので、新しいパックとして始めます。"
            "このマイクラのパックを直すときは「今あるパックを直す」から選んでください。"))

    def run_generate(self):
        """パックを作る（かんたん・くわしく設定 共通。v2.1.15〜）。作れたら True。
        - 名前が空: 作らずに、名前の欄へ移って名前を付けてもらう
        - 自動で付けた名前のまま: 最初の1回だけ、この名前で作るか聞く（変えるなら名前の欄へ移る）
        - 新しく作る: 同じ名前のパックがもうあれば、上書きするか別の名前で保存するか聞く。上書きなら
          そのパックを自動でバックアップしてから上書きする。別の名前なら、名前の欄へ移る
        - 直す: 開いたパックそのものを作り直す。開いてから最初に作るときは、上書きするか別の名前で
          保存するか聞く。上書きする前に元のパックを自動でバックアップする"""
        bt = self.block_tab
        if self._choosing_edit:
            QMessageBox.information(
                self, tr("パックを作る"),
                tr("直すパックを、まだ選んでいません。「2.」の一覧から選んでください。\n"
                "新しく作るときは「新しいパックを作る」を選んでください。"))
            return False
        kind, _zip = self.generation_target()
        if kind == "noname":
            QMessageBox.warning(
                self, tr("パックの名前がありません"),
                tr("リソースパックの名前が空です。名前を付けてから、もう一度押してください。\n"
                "（かんたんモードは「2.」の名前の欄、くわしく設定は「出力設定」タブの「パック名」で付けられます）"))
            self.focus_pack_name()  # 閉じたら、すぐ名前を打てるように名前の欄へ移る
            return False
        if kind == "new" and not self.confirm_auto_name():
            return False
        to_backup = []
        if kind == "taken":
            if self.ask_overwrite_or_rename("taken") != "overwrite":
                return False
            to_backup = self._existing_pack_paths()
        elif kind == "self":
            if self._ask_before_overwrite and self.ask_overwrite_or_rename("self") != "overwrite":
                return False
            to_backup = [self._opened_pack_path]
        backups = [pack_history.make_backup(p) for p in to_backup]
        if any(b is None for b in backups):
            ret = QMessageBox.question(
                self, tr("バックアップできませんでした"),
                tr("作り直す前の元のパックを、バックアップに写せませんでした。\n"
                "このまま作り直しますか？（元のパックは、今の内容で上書きされます）"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ret != QMessageBox.StandardButton.Yes:
                for b in backups:
                    pack_history.discard_backup(b)
                return False
        backups = [b for b in backups if b]
        done = bt.on_generate(confirm_overwrite=False)
        if not done:
            for b in backups:
                pack_history.discard_backup(b)  # 作り直せなかったので数に入れない（元のパックはそのまま）
            return False
        for b in backups:
            pack_history.commit_backup(b)
        backup = bool(backups)
        if backup and kind == "taken":
            bt.set_status(bt.status_label.text() + tr("　（上書きする前のパックはバックアップしました）"))
        elif backup:
            bt.set_status(bt.status_label.text() + tr("　（作り直す前のパックはバックアップしました）"))
        self.note_pack_generated()
        return True

    def easy_unrepresentable_reasons(self):
        """今の中身のうち、かんたんモードの「3. 鉱石」「4. 光り方」では表せないもの（理由の一覧）。
        空なら、かんたんモードで選び直しても、くわしく設定の編集を消さない。"""
        bt = self.block_tab
        ores = {b["filename"]: b for b in bt.target_blocks if b.get("filename") in ALL_ORE_FILES}
        reasons = []
        if not ores:
            if self.has_content():
                reasons.append(tr("鉱石が入っていない"))
            return reasons
        # そのバージョンに絵が無い鉱石（古いマイクラの深層岩など）は、かんたんモードでも入らないので数えない
        try:
            available = set(os.listdir(bt.textures_dir)) if bt.textures_dir else None
        except OSError:
            available = None
        half = []
        for label, names, _on in ORE_GROUPS:
            files = [f"{n}.png" for n in names]
            if available is not None:
                files = [f for f in files if f in available or f in ores]
            if 0 < sum(f in ores for f in files) < len(files):
                half.append(label)
        self._half_labels = half
        if half:
            reasons.append(tr("「{0}」の片方だけが入っている", tr("」「").join(half)))
        effects = {b.get("effect") for b in ores.values()}
        if len(effects) > 1:
            reasons.append(tr("鉱石ごとに光り方がちがう"))
        elif next(iter(effects)) not in CHOICE_KEYS:
            reasons.append(tr("光り方が「{0}」", EC.display_name(next(iter(effects)))))
        if any(self._tuned(b) for b in ores.values()):
            reasons.append(tr("光り方の細かい設定（速さ・色など）を変えている"))
        return reasons

    def _locked_half_labels(self):
        """片方だけ入っている鉱石のグループ名（かんたんモードの鉱石の名前）。"""
        self._half_labels = []
        self.easy_unrepresentable_reasons()
        return list(self._half_labels)

    @staticmethod
    def _tuned(block):
        def norm(v):
            return json.loads(json.dumps(v, default=str))
        return any(norm(block.get(k, v)) != norm(v)
                   for k, v in DEFAULT_BLOCK_SETTINGS.items() if k not in ("effect", "filename", "path"))

    def _apply_choice_lock(self):
        """かんたんモードで表せない中身なら、鉱石・光り方を選び直せないようにして理由を出す。
        緑のボタンは押せる（中身をそのまま作る＝くわしく設定の「リソースパックを生成」と同じ結果）。"""
        reasons = self.easy_unrepresentable_reasons()
        self._locked_reasons = reasons
        locked = bool(reasons)
        for w in list(self.ore_checks) + list(self.effect_buttons.values()) + [self.all_ores_btn, self.no_ores_btn]:
            w.setEnabled(not locked)
        self.lock_label.setVisible(locked)
        if locked:
            self.lock_label.setText(
                tr("🔒 くわしく設定で編集した内容です（") + tr("・").join(reasons) + tr("）。\n"
                "鉱石や光り方を変えるときは、くわしく設定で変えてください。"
                "緑のボタンを押すと、この内容のまま作ります。"))

    def is_choice_locked(self):
        return bool(self._locked_reasons)

    def sync_choices(self):
        """対象ブロックに入っている鉱石と光り方を、チェックと選択に写す。
        まだ鉱石が1つも入っていなければ、おすすめの初期状態にする（中身が空のときだけ）。
        かんたんモードで表せない中身なら、選び直しを止める（_apply_choice_lock）。"""
        self._choices_dirty = False
        ore_entries = [b for b in self.block_tab.target_blocks if b.get("filename") in ALL_ORE_FILES]
        if not ore_entries:
            if self.has_content():
                # アイテムやアイコンだけのパック: おすすめの鉱石にチェックを入れて見せない（作ると足されてしまう）
                for cb in self.ore_checks:
                    cb.setTristate(False)
                    cb.setChecked(False)
                self._show_keep(None)
            else:
                self.apply_defaults()
            self._apply_choice_lock()
            return
        present = {b["filename"][:-4] for b in ore_entries}
        half_labels = self._locked_half_labels()
        for cb in self.ore_checks:
            n_in = sum(n in present for n in cb.ore_names)
            if n_in and cb.text() in half_labels:
                cb.setTristate(True)
                cb.setCheckState(Qt.CheckState.PartiallyChecked)  # 片方だけ（■）
            else:
                cb.setTristate(False)
                cb.setChecked(n_in > 0)
        effects = {b.get("effect") for b in ore_entries}
        if len(effects) == 1 and next(iter(effects)) in CHOICE_KEYS:
            self._show_keep(None)
            self.effect_buttons[next(iter(effects))].setChecked(True)
        else:
            # 3つ以外の光り方、または鉱石ごとに違う光り方。今の光り方を見せる（選び直しは止める）
            self._show_keep(ore_entries)
            self.effect_buttons[KEEP_EFFECT].setChecked(True)
        self._apply_choice_lock()

    def _show_keep(self, ore_entries):
        """「今の光り方のまま」を見せる（ore_entries が None なら隠す）。"""
        keep = self.effect_buttons[KEEP_EFFECT]
        if not ore_entries:
            self._keep_template = None
            if keep.isChecked():
                self.effect_buttons[EC.RAINBOW_OUTLINE].setChecked(True)
            keep.setVisible(False)
            return
        counts = Counter(b.get("effect") for b in ore_entries)
        top = counts.most_common(1)[0][0]
        # 新しく足した鉱石には、いちばん多い光り方（とその細かい設定）を写す
        self._keep_template = next(b for b in ore_entries if b.get("effect") == top)
        if len(counts) == 1:
            label = tr("（{0}）", EC.display_name(top))
        else:
            label = tr("（鉱石ごとにちがう）")
        keep.setText(tr("今の光り方のまま\n{0}", label))
        keep.setVisible(True)
        self._keep_frames_key = top
        self._make_frames_for(top)

    def apply_to_block_tab(self, quiet=False):
        """チェックした鉱石と光り方を、くわしく設定の「対象ブロック」に書き込む。
        鉱石以外の対象ブロックはそのまま残す。書き込めたら True。
        quiet=True なら、書き込めないときも案内を出さずに False を返す。"""
        bt = self.block_tab
        if not bt.textures_dir or not os.path.isdir(bt.textures_dir):
            if not quiet:
                QMessageBox.information(self, tr("かんたんモード"), tr("先に「1. 使うマイクラを選ぶ」で、マイクラを選んでください。"))
            return False
        names = self.chosen_ore_names()
        if not names:
            if not quiet:
                QMessageBox.information(self, tr("かんたんモード"), tr("「3. 光らせたい鉱石を選ぶ」で、1つ以上チェックを入れてください。"))
            return False
        try:
            available = set(os.listdir(bt.textures_dir))
        except OSError:
            available = set()
        effect = self.chosen_effect()
        old = {b["filename"]: b for b in bt.target_blocks}
        new_ores = []
        for n in names:
            fn = f"{n}.png"
            if fn not in available:
                continue  # そのバージョンに無い絵は飛ばす
            path = os.path.join(bt.textures_dir, fn)
            if effect == KEEP_EFFECT:
                # 今の光り方のまま: 入っている鉱石は何も変えない。新しく足した鉱石には、いちばん多い光り方を写す
                if fn in old:
                    entry = dict(old[fn])
                else:
                    entry = dict(self._keep_template or DEFAULT_BLOCK_SETTINGS, filename=fn, path=path)
            else:
                entry = dict(old[fn]) if fn in old else dict(DEFAULT_BLOCK_SETTINGS, filename=fn, path=path)
                entry["effect"] = effect
            new_ores.append(entry)
        if not new_ores:
            if not quiet:
                QMessageBox.information(self, tr("かんたんモード"), tr("選んだ鉱石の絵が、このマイクラの中に見つかりませんでした。"))
            return False
        others = [b for b in bt.target_blocks if b.get("filename") not in ALL_ORE_FILES]
        bt.target_blocks = new_ores + others
        bt._refresh_target_list()
        bt.notify_summary_changed()
        self._choices_dirty = False
        return True

    # ------------------------------------------------------------------
    # 操作
    # ------------------------------------------------------------------
    def on_mc_chosen(self, index):
        self.block_tab.on_mc_target_chosen(index)
        self.sync_minecraft()

    def on_rescan(self):
        self.block_tab.refresh_minecraft_targets(announce=True)
        self.sync_minecraft()
        n = len(self.block_tab._mc_targets)
        self.status_label.setText(tr("このPCで{0}件のマイクラが見つかりました。", n) if n else
                                  tr("マイクラが見つかりませんでした。"))

    def on_open_detail_effects(self):
        """「くわしく設定で選ぶ →」。選んだ鉱石をくわしく設定に書き込んでから、ブロックエフェクトのタブを開く
        （開いた先で、その鉱石の光り方をすぐ変えられるように）。マイクラを選ぶ前なら、書き込まずに開くだけ。
        くわしく設定で編集した中身（かんたんモードで表せない）なら、書き込まずに開くだけ。"""
        if not self.is_choice_locked():
            self.apply_to_block_tab(quiet=True)
        if self._on_open_detail_effects:
            self._on_open_detail_effects()

    def on_generate_clicked(self):
        if self._choosing_edit:
            self.run_generate()  # 「直すパックを選んでください」と案内する
            return
        if self.is_choice_locked():
            # くわしく設定で編集した中身: 選び直しは止めているので、中身をそのまま作る
            self.status_label.setText(tr("パックを作っています…"))
        else:
            if not self.apply_to_block_tab():
                return
            n = len(self.chosen_ore_names())
            self.status_label.setText(tr("鉱石{0}種類のパックを作っています…", n))
        done = self.run_generate()
        self.status_label.setText(self.block_tab.status_label.text())
        if done:
            # 保存場所（ユーザー名を含むフォルダ）は出さず、どのマイクラに入れたかだけを伝える
            dest_name = self.block_tab.output_destination_name()
            where = f"「{dest_name}」" if dest_name else tr("出力先フォルダ")
            self.status_label.setText(
                tr("✔ 「{0}」を作り、{1}に入れました。マイクラの「設定 → リソースパック」で有効にしてください。", self.block_tab.get_pack_name(), where))

    # ------------------------------------------------------------------
    # 絵（鉱石の小さな絵・光り方の見本）
    # ------------------------------------------------------------------
    def _texture(self, name):
        d = self.block_tab.textures_dir
        if not d:
            return None
        p = os.path.join(d, f"{name}.png")
        try:
            img = Image.open(p).convert("RGBA")
        except Exception:
            return None
        return img.crop((0, 0, img.width, img.width)) if img.height > img.width else img

    def _rebuild_pictures(self):
        d = self.block_tab.textures_dir
        if d == self._textures_dir_for_icons:
            return
        self._textures_dir_for_icons = d
        for cb in self.ore_checks:
            img = self._texture(cb.ore_names[0])
            cb.setIcon(QIcon(_pil_to_pixmap(img, ORE_ICON_PX)) if img is not None else QIcon())
        base = self._texture("diamond_ore")
        if base is None:
            base = _placeholder_ore()
        self._preview_base = base
        self._frames = {}
        for key in list(CHOICE_KEYS) + [k for k, _n in OTHER_EFFECTS]:
            self._make_frames_for(key)
        if getattr(self, "_keep_frames_key", None):
            self._make_frames_for(self._keep_frames_key)
        self._tick = 0
        self._advance_previews()

    def _make_frames_for(self, key):
        """光り方 key の見本のフレーム（QPixmap、ゲームと同じ速さに並べたもの）を作っておく。"""
        if key in self._frames:
            return
        base = getattr(self, "_preview_base", None) or _placeholder_ore()
        try:
            frames = EC.generate_frames(base, dict(DEFAULT_BLOCK_SETTINGS, effect=key))
        except Exception:
            frames = [base]
        frames = frames or [base]
        # 1コマの長さ（tick）に合わせて同じ絵を並べ、見本の速さをゲームと同じにする
        hold = max(1, int(DEFAULT_BLOCK_SETTINGS.get("frametime", 2)) // 2)
        self._frames[key] = [img for img in frames for _ in range(hold)]

    def _advance_previews(self):
        def pixmap(key, size):
            frames = self._frames.get(key)
            if not frames:
                return None
            return _pil_to_pixmap(frames[self._tick % len(frames)], size)
        for key, btn in self.effect_buttons.items():
            if key == KEEP_EFFECT:
                if btn.isHidden():
                    continue
                key = getattr(self, "_keep_frames_key", None)
            pm = pixmap(key, PREVIEW_PX)
            if pm is not None:
                btn.setIcon(QIcon(pm))
        for key, label in self.other_effect_labels.items():
            pm = pixmap(key, OTHER_PREVIEW_PX)
            if pm is not None:
                label.setPixmap(pm)
        self._tick += 1

    def showEvent(self, event):
        super().showEvent(event)
        self._timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._timer.stop()
