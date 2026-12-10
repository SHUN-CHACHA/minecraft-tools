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
from effect_catalog import DEFAULT_BLOCK_SETTINGS

# 鉱石の選択肢（表示名, その鉱石のテクスチャ名, 最初からチェックを入れるか）。
# 深層岩版などはまとめて1つのチェックにする。
ORE_GROUPS = [
    ("ダイヤモンド", ["diamond_ore", "deepslate_diamond_ore"], True),
    ("古代の残骸", ["ancient_debris_side", "ancient_debris_top"], True),
    ("エメラルド", ["emerald_ore", "deepslate_emerald_ore"], True),
    ("金", ["gold_ore", "deepslate_gold_ore"], True),
    ("鉄", ["iron_ore", "deepslate_iron_ore"], True),
    ("レッドストーン", ["redstone_ore", "deepslate_redstone_ore"], False),
    ("ラピスラズリ", ["lapis_ore", "deepslate_lapis_ore"], False),
    ("銅", ["copper_ore", "deepslate_copper_ore"], False),
    ("石炭", ["coal_ore", "deepslate_coal_ore"], False),
    ("ネザー金・クォーツ", ["nether_gold_ore", "nether_quartz_ore"], False),
]
ALL_ORE_FILES = {f"{n}.png" for _label, names, _on in ORE_GROUPS for n in names}

# 光り方の選択肢（エフェクト, 表示名, ひとこと説明）
EFFECT_CHOICES = [
    (EC.RAINBOW_OUTLINE, "虹色＋枠線", "おすすめ。いちばん見つけやすい"),
    (EC.OUTLINE_RAINBOW, "枠線だけ", "元の見た目に、色の変わる枠"),
    (EC.BLINK, "点滅", "暗くなったり明るくなったり"),
]
CHOICE_KEYS = {key for key, _name, _desc in EFFECT_CHOICES}

# かんたんモードでは選べないが、見本だけ見せる光り方（v2.1.12〜）。
# 似た見た目のものが並ぶと迷うので選択肢は3つのままにし、残りは「くわしく設定」で選んでもらう。
OTHER_EFFECTS = [
    (EC.RAINBOW, "レインボー"),
    (EC.RAINBOW_GRADIENT, "斜めグラデ"),
    (EC.OUTLINE, "枠線（好きな色）"),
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
HINT_STYLE = "font-size: 12px; color: #666; background: transparent;"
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

        lead = QLabel("上から順に選んで、緑のボタンを押すだけで、鉱石が光って見えるリソースパックができます。")
        lead.setWordWrap(True)
        lead.setStyleSheet("font-size: 14px; color: #444;")
        layout.addWidget(lead)

        layout.addWidget(self._build_minecraft_card())
        layout.addWidget(self._build_pack_card())
        layout.addWidget(self._build_ore_card())
        layout.addWidget(self._build_effect_card())

        self.generate_btn = QPushButton("⛏ パックを作ってマイクラに入れる")
        self.generate_btn.setObjectName("easyGenerateButton")
        self.generate_btn.setStyleSheet(GENERATE_STYLE)
        self.generate_btn.clicked.connect(self.on_generate_clicked)
        layout.addWidget(self.generate_btn)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("font-size: 13px; color: #2f77d8; font-weight: bold;")
        layout.addWidget(self.status_label)

        more = QLabel(
            "ブロックを細かく選ぶ・光り方の細かい調整・ハートや照準などのアイコンやアイテムの絵を描く、"
            "といったことは、右上の「くわしく設定」でできます。ここで選んだ内容は、くわしく設定にも引き継がれます。"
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
        card, lay = self._card("1. 使うマイクラを選ぶ", "このPCで見つかったマイクラから選んでください。")
        row = QHBoxLayout()
        self.mc_combo = QComboBox()
        self.mc_combo.setMinimumHeight(30)
        self.mc_combo.setStyleSheet("font-size: 14px;")
        self.mc_combo.activated.connect(self.on_mc_chosen)
        row.addWidget(self.mc_combo, 1)
        self.rescan_btn = QPushButton("探し直す")
        self.rescan_btn.clicked.connect(self.on_rescan)
        row.addWidget(self.rescan_btn)
        lay.addLayout(row)
        self.mc_info_label = QLabel("")
        self.mc_info_label.setWordWrap(True)
        self.mc_info_label.setStyleSheet("font-size: 12px; color: #2e7d4f; background: transparent;")
        lay.addWidget(self.mc_info_label)
        return card

    def _build_ore_card(self):
        card, lay = self._card("3. 光らせたい鉱石を選ぶ", "深層岩の鉱石も、いっしょに光ります。")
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
            self.ore_checks.append(cb)
            grid.addWidget(cb, i // 5, i % 5)
        lay.addLayout(grid)
        btn_row = QHBoxLayout()
        all_btn = QPushButton("全部選ぶ")
        all_btn.clicked.connect(lambda: self._set_all_ores(True))
        none_btn = QPushButton("全部はずす")
        none_btn.clicked.connect(lambda: self._set_all_ores(False))
        btn_row.addWidget(all_btn)
        btn_row.addWidget(none_btn)
        btn_row.addStretch(1)
        lay.addLayout(btn_row)
        return card

    def _build_effect_card(self):
        card, lay = self._card("4. 光り方を選ぶ")
        row = QHBoxLayout()
        row.setSpacing(10)
        self.effect_group = QButtonGroup(self)
        self.effect_group.setExclusive(True)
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
        other_title = QLabel("ほかの光り方（「くわしく設定」で選べます）")
        other_title.setStyleSheet(HINT_STYLE)
        lay.addWidget(other_title)
        other_row = QHBoxLayout()
        other_row.setSpacing(14)
        self.other_effect_labels = {}
        for key, name in OTHER_EFFECTS:
            pic = QLabel()
            pic.setFixedSize(OTHER_PREVIEW_PX, OTHER_PREVIEW_PX)
            pic.setToolTip(f"「{name}」はくわしく設定のブロックエフェクトで選べます")
            text = QLabel(name)
            text.setStyleSheet("font-size: 12px; color: #555; background: transparent;")
            other_row.addWidget(pic)
            other_row.addWidget(text)
            self.other_effect_labels[key] = pic
        self.open_detail_effects_btn = QPushButton("くわしく設定で選ぶ →")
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
        card, lay = self._card("2. 新しく作る？ 今あるパックを直す？")
        row = QHBoxLayout()
        row.setSpacing(24)
        self.new_radio = QRadioButton("新しいパックを作る")
        self.edit_radio = QRadioButton("今あるパックを直す（鉱石を足す・光り方を変える）")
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
        name_hint = QLabel("パックの名前（マイクラの「リソースパック」画面に、この名前で出ます）")
        name_hint.setStyleSheet(HINT_STYLE)
        nl.addWidget(name_hint)
        # くわしく設定の「出力設定」タブのパック名と同じ値（どちらで変えても、もう一方に写す）
        self.pack_name_edit = QLineEdit(self.block_tab.pack_name_edit.text())
        self.pack_name_edit.setMinimumHeight(30)
        self.pack_name_edit.setStyleSheet("font-size: 14px;")
        self.pack_name_edit.setPlaceholderText("OreHighlighter")
        self.pack_name_edit.textEdited.connect(self._on_name_edited)
        self.block_tab.pack_name_edit.textChanged.connect(self._on_detail_name_changed)
        nl.addWidget(self.pack_name_edit)
        self.name_state_label = QLabel("")
        self.name_state_label.setWordWrap(True)
        self.name_state_label.setStyleSheet("font-size: 12px; background: transparent;")
        nl.addWidget(self.name_state_label)
        left.addWidget(self.new_panel)

        # 今あるパックを直すとき: どのパックか
        self.edit_panel = QWidget()
        el = QVBoxLayout(self.edit_panel)
        el.setContentsMargins(0, 0, 0, 0)
        el.setSpacing(4)
        prow = QHBoxLayout()
        pl = QLabel("直すパック:")
        pl.setStyleSheet("font-size: 14px; background: transparent;")
        prow.addWidget(pl)
        self.pack_combo = QComboBox()
        self.pack_combo.setMinimumHeight(30)
        self.pack_combo.setStyleSheet("font-size: 14px;")
        self.pack_combo.activated.connect(self.on_pack_chosen)
        prow.addWidget(self.pack_combo, 1)
        el.addLayout(prow)
        left.addWidget(self.edit_panel)
        # ほかの場所のパックは、右の点線の枠（ラジオボタンの行とドロップダウンの行の2行分）に落とす。
        # 画面のほかの場所に落としても何もしない。
        self.drop_zone = PackDropZone(self.open_pack_path)
        self.drop_zone.setToolTip(
            "このツールで作ったパックの zip やフォルダを、ここにドラッグ＆ドロップすると開けます。" + chr(10) +
            "直したパックは 1. で選んだマイクラに入れます（元の場所のパックはそのまま残ります）。")
        dz = QHBoxLayout(self.drop_zone)
        dz.setContentsMargins(14, 6, 10, 6)
        dz.setSpacing(8)
        drop_text = QLabel("📦 ほかの場所のパックは、" + chr(10) + "　 ここにドラッグ＆ドロップ")
        drop_text.setStyleSheet("font-size: 14px; color: #34495e; background: transparent; border: none;")
        dz.addWidget(drop_text, 1)
        self.browse_pack_btn = QPushButton("選ぶ…")
        self.browse_pack_btn.clicked.connect(self.on_browse_pack)
        dz.addWidget(self.browse_pack_btn)
        top.addWidget(self.drop_zone, 1)
        self.edit_state_label = QLabel("")
        self.edit_state_label.setWordWrap(True)
        self.edit_state_label.setStyleSheet("font-size: 12px; color: #2e7d4f; background: transparent;")
        lay.addWidget(self.edit_state_label)  # 説明は枠の下に、カードの横幅いっぱいで出す
        self._show_pack_mode(PACK_NEW)
        return card

    def _on_name_edited(self, text):
        self.block_tab.pack_name_edit.setText(text)

    def _on_detail_name_changed(self, text):
        if self.pack_name_edit.text() != text:
            self.pack_name_edit.setText(text)
        self.update_name_state()

    def update_name_state(self):
        """その名前のパックが入れ先にもうあるか（作ると上書きになるか）を、名前の下に出す。"""
        name = self.block_tab.get_pack_name()
        out = self.block_tab.output_dir
        if self.pack_mode == PACK_EDIT:
            if self._opened_pack_path is None:
                self.edit_state_label.setText(
                    f"前回の続き（「{name}」）です。緑のボタンを押すと、このパックを今の内容で作り直します"
                    "（作る前に確認します）。パックの中身から始めたいときは、上の一覧で選び直してください。")
            elif self._editing_in_place():
                self.edit_state_label.setText(
                    f"「{name}」を開いています。鉱石や光り方を変えて緑のボタンを押すと、このパックを作り直します。")
            else:
                self.edit_state_label.setText(
                    f"ほかの場所の「{name}」を開いています。緑のボタンを押すと、1. で選んだマイクラに入れます"
                    "（元の場所のパックはそのままです）。")
            return
        if not out:
            self.name_state_label.setText("")
            return
        exists = (os.path.exists(os.path.join(out, name + ".zip"))
                  or os.path.isdir(os.path.join(out, name)))
        if exists:
            self.name_state_label.setStyleSheet("font-size: 12px; color: #b35c00; background: transparent;")
            self.name_state_label.setText(
                f"「{name}」はもうあります。作ると、新しい内容で上書きします（作る前に確認します）。")
        else:
            self.name_state_label.setStyleSheet("font-size: 12px; color: #2e7d4f; background: transparent;")
            self.name_state_label.setText(f"「{name}」という新しいパックとして作ります。")

    def _show_pack_mode(self, mode):
        """ラジオボタンと、下に出す欄だけを切り替える（中身は変えない）。"""
        self.pack_mode = mode
        self.new_radio.setChecked(mode == PACK_NEW)
        self.edit_radio.setChecked(mode == PACK_EDIT)
        self.new_panel.setVisible(mode == PACK_NEW)
        self.edit_panel.setVisible(mode == PACK_EDIT)
        self.edit_state_label.setVisible(mode == PACK_EDIT)
        self.update_name_state()

    def choose_pack_mode(self, mode):
        """ラジオボタンを押したとき。"""
        if mode == PACK_NEW:
            if self.pack_mode != PACK_NEW:
                self.start_new_pack()
            return
        if self.pack_mode == PACK_EDIT:
            return
        packs = self.refresh_pack_list()
        if not packs:
            self._show_pack_mode(PACK_EDIT)
            self.edit_state_label.setText(
                "このマイクラには、まだこのツールで作ったパックがありません。"
                "ほかの場所のパックは、右の点線の枠にドラッグ＆ドロップして開けます。")
            return
        name = self.block_tab.get_pack_name()
        path = next((pth for n, pth in packs if n == name), packs[0][1])
        if not self.open_pack_path(path):
            self._show_pack_mode(self.pack_mode or PACK_NEW)

    def start_new_pack(self, ask=True):
        """今の設定を空にして、おすすめの初期状態から新しいパックを作り始める。"""
        bt = self.block_tab
        has_content = bool(bt.target_blocks or bt.gui_icon_tab.get_filled_count()
                           or bt.item_tab.get_filled_count())
        if ask and has_content:
            ret = QMessageBox.question(
                self, "新しいパックを作る",
                "今の設定（鉱石・光り方・アイコンやアイテムの絵）を空にして、新しいパックを作り始めます。\n"
                "これまでに作ったパックはマイクラの中にそのまま残っているので、"
                "後で「今あるパックを直す」から開けます。\n\nよろしいですか？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ret != QMessageBox.StandardButton.Yes:
                self._show_pack_mode(self.pack_mode or PACK_EDIT)
                return False
        bt.clear_all_content()
        self.apply_defaults()
        self._opened_pack_path = None
        bt.pack_name_edit.setText(self.unique_pack_name())
        self._show_pack_mode(PACK_NEW)
        self.status_label.setText("新しいパックを作る準備ができました。鉱石と光り方を選んで、緑のボタンを押してください。")
        return True

    def unique_pack_name(self, base="OreHighlighter"):
        """入れ先にまだ無い名前（OreHighlighter, OreHighlighter2, …）を返す。"""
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
            f"ほかの場所から開いたパック「{name}」" if self._opened_pack_path else "直すパックを選んでください")
        self.pack_combo.setCurrentIndex(next((i for i, (n, _p) in enumerate(packs) if n == name), -1))
        self.pack_combo.blockSignals(False)
        return packs

    def on_pack_chosen(self, index):
        path = self.pack_combo.itemData(index)
        if path:
            self.open_pack_path(path)

    def on_browse_pack(self):
        start = self._destination_dir() or os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(self, "直すパック（zip）を選ぶ", start, "Zip files (*.zip)")
        if path:
            self.open_pack_path(path)

    def open_pack_path(self, path):
        """パック（zip かフォルダ）を開いて、その中身の設定にする。作り直したパックは 1. のマイクラに入れる。"""
        bt = self.block_tab
        dest = self._destination_dir()
        if not bt.textures_dir or not dest:
            QMessageBox.information(self, "パックを開く", "先に「1. 使うマイクラを選ぶ」で、マイクラを選んでください。")
            return False
        if not bt.open_pack(path, output_dir=dest):
            return False
        self._opened_pack_path = path
        self.sync_choices()
        self.refresh_pack_list()
        self._show_pack_mode(PACK_EDIT)
        self.status_label.setText(
            f"「{bt.get_pack_name()}」を開きました。鉱石や光り方を変えて、緑のボタンで作り直せます。")
        return True

    # ------------------------------------------------------------------
    # 状態の受け渡し（くわしく設定と共通のデータ）
    # ------------------------------------------------------------------
    def apply_defaults(self):
        for cb, (_label, _names, on) in zip(self.ore_checks, ORE_GROUPS):
            cb.setChecked(on)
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
            "使うマイクラを選んでください" if bt._mc_targets
            else "マイクラが見つかりませんでした（くわしく設定の「読み込み」タブで手動で読み込めます）"
        )
        self.mc_combo.setCurrentIndex(bt.mc_target_combo.currentIndex())
        self.mc_combo.blockSignals(False)
        self.mc_info_label.setText(bt.mc_target_info_label.text())
        # 今の名前のパックがこのマイクラにあれば「直す」、無ければ「新しく作る」として見せる（中身は変えない）
        packs = self.refresh_pack_list()
        name = bt.get_pack_name()
        opened_here = (self._opened_pack_path is not None
                       and os.path.splitext(os.path.basename(self._opened_pack_path))[0] == name)
        self._show_pack_mode(PACK_EDIT if opened_here or any(n == name for n, _p in packs) else PACK_NEW)
        self._rebuild_pictures()

    def sync_choices(self):
        """対象ブロックに入っている鉱石と光り方を、チェックと選択に写す。
        まだ鉱石が1つも入っていなければ、おすすめの初期状態にする。"""
        ore_entries = [b for b in self.block_tab.target_blocks if b.get("filename") in ALL_ORE_FILES]
        if not ore_entries:
            self.apply_defaults()
            return
        present = {b["filename"][:-4] for b in ore_entries}
        for cb in self.ore_checks:
            cb.setChecked(any(n in present for n in cb.ore_names))
        effects = {b.get("effect") for b in ore_entries}
        if len(effects) == 1 and next(iter(effects)) in CHOICE_KEYS:
            self._show_keep(None)
            self.effect_buttons[next(iter(effects))].setChecked(True)
        else:
            # 3つ以外の光り方、または鉱石ごとに違う光り方。勝手に変えないよう「今の光り方のまま」を選んでおく
            self._show_keep(ore_entries)
            self.effect_buttons[KEEP_EFFECT].setChecked(True)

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
            label = f"（{EC.display_name(top)}）"
        else:
            label = "（鉱石ごとにちがう）"
        keep.setText(f"今の光り方のまま\n{label}")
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
                QMessageBox.information(self, "かんたんモード", "先に「1. 使うマイクラを選ぶ」で、マイクラを選んでください。")
            return False
        names = self.chosen_ore_names()
        if not names:
            if not quiet:
                QMessageBox.information(self, "かんたんモード", "「3. 光らせたい鉱石を選ぶ」で、1つ以上チェックを入れてください。")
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
                QMessageBox.information(self, "かんたんモード", "選んだ鉱石の絵が、このマイクラの中に見つかりませんでした。")
            return False
        others = [b for b in bt.target_blocks if b.get("filename") not in ALL_ORE_FILES]
        bt.target_blocks = new_ores + others
        bt._refresh_target_list()
        bt.notify_summary_changed()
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
        self.status_label.setText(f"このPCで{n}件のマイクラが見つかりました。" if n else
                                  "マイクラが見つかりませんでした。")

    def on_open_detail_effects(self):
        """「くわしく設定で選ぶ →」。選んだ鉱石をくわしく設定に書き込んでから、ブロックエフェクトのタブを開く
        （開いた先で、その鉱石の光り方をすぐ変えられるように）。マイクラを選ぶ前なら、書き込まずに開くだけ。"""
        self.apply_to_block_tab(quiet=True)
        if self._on_open_detail_effects:
            self._on_open_detail_effects()

    def on_generate_clicked(self):
        if not self.apply_to_block_tab():
            return
        n = len(self.chosen_ore_names())
        self.status_label.setText(f"鉱石{n}種類のパックを作っています…")
        # 「今あるパックを直す」で 1. のマイクラの中のパックを開いているときは、作り直すのが目的なので
        # 上書きの確認は出さない（新しく作るときに同じ名前があれば、今までどおり確認する）
        in_place = self.pack_mode == PACK_EDIT and self._editing_in_place()
        done = self.block_tab.on_generate(confirm_overwrite=not in_place)
        self.status_label.setText(self.block_tab.status_label.text())
        if done:
            # 保存場所（ユーザー名を含むフォルダ）は出さず、どのマイクラに入れたかだけを伝える
            dest_name = self.block_tab.output_destination_name()
            where = f"「{dest_name}」" if dest_name else "出力先フォルダ"
            self.status_label.setText(
                f"✔ 「{self.block_tab.get_pack_name()}」を作り、{where}に入れました。"
                "マイクラの「設定 → リソースパック」で有効にしてください。")
            dest = self._destination_dir()
            self._opened_pack_path = os.path.join(dest, self.block_tab.get_pack_name() + ".zip") if dest else None
            self.refresh_pack_list()
            self._show_pack_mode(PACK_EDIT)  # できたパックは、次からは「直す」対象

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
