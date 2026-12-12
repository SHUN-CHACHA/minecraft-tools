"""
文字の大きさ（標準・大きめ・特大）の切り替え（v2.1.15〜）。

【なぜこのモジュールがあるか】
画面の文字は、アプリ全体の基本の文字（app.setFont）と、部品ごとのスタイルシートの
「font-size: 13px」のような指定、一部の部品の setFont（かんたんモードのチェックなど）で決まっている。
選んだ大きさに合わせて、これらを同じ倍率でまとめて大きくする。

- 起動中に切り替えても、すぐ全部の画面に効く。
- あとから出る画面や、あとから付け直されるスタイルシート（状態に応じて色を変える表示など）にも効くよう、
  アプリ全体のイベントを見て、部品が整えられるとき（Polish）とスタイルが変わったとき（StyleChange）に
  その部品の文字の大きさを合わせる。元の指定は部品に覚えておき、倍率はいつも元の指定から計算する。

Copyright (c) 2026 旬茶
Licensed under the MIT License.
"""

from i18n import tr
import re

from PyQt6.QtCore import QEvent, QObject, Qt, QTimer
from PyQt6.QtWidgets import QApplication, QListWidget, QToolTip, QWidget

# (設定に保存する値, 画面に出す名前, 倍率)。標準は 10pt（約13px）
CHOICES = [
    ("normal", tr("標準"), 1.0),
    ("large", tr("大きめ"), 1.15),
    ("xlarge", tr("特大"), 1.3),
]
SCALES = {key: scale for key, _label, scale in CHOICES}
DEFAULT = "normal"
BASE_POINT_SIZE = 10.0

CLASS_FONTS = ("QAbstractItemView", "QMenu", "QMessageBox", "QTabBar", "QHeaderView", "QComboBox", "QLineEdit")

_FONT_SIZE = re.compile(r"font-size:\s*(\d+(?:\.\d+)?)px")
_ORIG_SS = "_ore_orig_stylesheet"
_SCALED_SS = "_ore_scaled_stylesheet"
_ORIG_FONT = "_ore_orig_font"
_ROW_FONT = "_ore_row_font"  # 一覧の行の文字（refresh_list_rows が一覧に合わせて付ける）

_scaler = None


def get_scaler(app=None):
    """アプリに1つだけの FontScaler。"""
    global _scaler
    app = app or QApplication.instance()
    if _scaler is None or _scaler.app is not app:
        _scaler = FontScaler(app)
    return _scaler


def refresh_list_rows(list_widget):
    """一覧の行に部品を入れている（setItemWidget）とき、行の高さを今の文字の大きさに合わせ直す。
    行の高さは行を作った時点の大きさで決まるので、文字を大きくすると下が欠けてしまうため。"""
    for i in range(list_widget.count()):
        item = list_widget.item(i)
        w = list_widget.itemWidget(item)
        if w is None:
            continue
        # 行の部品（とその中の文字）は一覧の文字に合わせる。一覧に入れた部品には、
        # 一覧や親の文字の変更が届かないため、直接付ける（スタイルシートで大きさを決めている文字は除く）
        font = list_widget.font()
        for c in [w] + w.findChildren(QWidget):
            if "font-size" in (c.styleSheet() or ""):
                continue
            c.setProperty(_ROW_FONT, True)
            if c.font() != font:
                c.setFont(font)
        for c in [w] + w.findChildren(QWidget):
            c.ensurePolished()  # まだ整えていない部品にも、ここで文字の大きさを合わせる
            if _scaler is not None:
                _scaler._apply(c)
        w.adjustSize()
        item.setSizeHint(w.sizeHint())


def normalize(key):
    return key if key in SCALES else DEFAULT


class FontScaler(QObject):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.key = DEFAULT
        self.scale = 1.0
        self._busy = False
        self._app_ss_orig = None
        self._scaled_once = False
        app.installEventFilter(self)

    # ------------------------------------------------------------------
    def set_choice(self, key):
        """文字の大きさを切り替える（"normal" / "large" / "xlarge"）。"""
        key = normalize(key)
        # setFont で決めている部品の「元の大きさ」は、倍率を変える前に（今の倍率で割って）覚えておく
        for w in self.app.allWidgets():
            self._remember_font(w)
        self.key = key
        self.scale = SCALES[key]
        if self.scale != 1.0:
            self._scaled_once = True
        font = self.app.font()
        font.setPointSizeF(BASE_POINT_SIZE * self.scale)
        self.app.setFont(font)
        # 一覧・メニュー・確認の画面などは、部品の種類ごとに文字が決められていることがある
        # （アプリ全体の文字を変えても届かない）ので、同じ大きさにそろえる
        for cls in CLASS_FONTS:
            self.app.setFont(font, cls)
        QToolTip.setFont(font)
        if self._app_ss_orig is None:
            self._app_ss_orig = self.app.styleSheet()
        self._busy = True
        try:
            self.app.setStyleSheet(self.scale_stylesheet(self._app_ss_orig))
        finally:
            self._busy = False
        for w in self.app.allWidgets():
            self._apply(w)
        self._refresh_all_lists()
        # 文字の変更が部品に届くのは、イベントが回ってからのこともあるので、もう一度合わせ直す
        QTimer.singleShot(0, self._refresh_all_lists)

    def _refresh_all_lists(self):
        for w in self.app.allWidgets():
            if isinstance(w, QListWidget):
                try:
                    refresh_list_rows(w)
                except RuntimeError:
                    pass

    def scale_stylesheet(self, ss):
        if not ss or self.scale == 1.0:
            return ss
        return _FONT_SIZE.sub(lambda m: f"font-size: {round(float(m.group(1)) * self.scale)}px", ss)

    def px(self, n):
        """コードで決めている文字の大きさ（px）を、今の倍率にする。"""
        return round(n * self.scale)

    # ------------------------------------------------------------------
    def eventFilter(self, obj, event):
        if (not self._busy and self._scaled_once and isinstance(obj, QWidget)
                and event.type() in (QEvent.Type.Polish, QEvent.Type.StyleChange)):
            if event.type() == QEvent.Type.Polish:
                self._remember_font(obj)
            self._apply(obj)
        return False

    def _apply(self, w):
        try:
            self._apply_stylesheet(w)
            self._apply_explicit_font(w)
        except RuntimeError:
            pass  # 消えかけの部品

    def _apply_stylesheet(self, w):
        ss = w.styleSheet()
        last = w.property(_SCALED_SS)
        if ss != (last or ""):
            # コードがスタイルシートを付け直した（または初めて見る）: それを元の指定として覚える
            w.setProperty(_ORIG_SS, ss)
        orig = w.property(_ORIG_SS)
        if not orig or "font-size" not in orig:
            w.setProperty(_SCALED_SS, ss)
            return
        scaled = self.scale_stylesheet(orig)
        w.setProperty(_SCALED_SS, scaled)
        if scaled != ss:
            self._busy = True
            try:
                w.setStyleSheet(scaled)
            finally:
                self._busy = False

    def _remember_font(self, w):
        try:
            if (not w.testAttribute(Qt.WidgetAttribute.WA_SetFont) or w.property(_ORIG_FONT) is not None
                    or w.property(_ROW_FONT)):
                return
            font = w.font()
            if font.pixelSize() > 0:
                # px で決めた大きさは、コードが書いた元の値（倍率を掛ける前）
                w.setProperty(_ORIG_FONT, f"px:{font.pixelSize()}")
            elif font.pointSizeF() > 0:
                w.setProperty(_ORIG_FONT, f"pt:{font.pointSizeF() / self.scale:.2f}")
        except RuntimeError:
            pass

    def _apply_explicit_font(self, w):
        """setFont で大きさを決めている部品（アプリ全体の文字に連動しない）も、同じ倍率にする。"""
        orig = w.property(_ORIG_FONT)
        if orig is None:
            return
        font = w.font()
        kind, value = orig.split(":")
        value = float(value)
        if kind == "px":
            size = max(1, round(value * self.scale))
            if font.pixelSize() != size:
                font.setPixelSize(size)
                w.setFont(font)
        else:
            size = value * self.scale
            if abs(font.pointSizeF() - size) > 0.01:
                font.setPointSizeF(size)
                w.setFont(font)
