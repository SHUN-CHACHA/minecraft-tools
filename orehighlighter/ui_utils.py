"""
GUI全体で共通して使う、小さな見た目調整のユーティリティ。

背景:
  各タブの中身をQScrollAreaに収めて「タブ自体の最小サイズ」を
  切り離すようにしたところ、スプリッタやウィンドウを縮めた際に、
  ボタンやコンボボックスの横幅までレイアウトに押し縮められてしまい、
  文字が中央に来なくなったり、テキストの右端が欠けて見える不具合が
  起きた。

  原因: QPushButton / QComboBox は既定では「文字がぎりぎり収まる幅」を
  レイアウト上の最小幅として保証してくれない（sizeHint()は文字幅込みだが、
  レイアウトが実際に使う最小幅はそれとは独立に0近くまで縮められる）。

  対策: 各パネルを組み立てた直後に fix_button_widths() を呼び、その
  パネル内の全ボタン・コンボボックスに「これ以上は縮めない」という
  最小幅を明示的に設定する。パネル自体がそれでも入りきらない幅まで
  縮められた場合は、（ボタンの文字が欠けるのではなく）QScrollAreaの
  横スクロールバーで中身を見られるようにする。

  あわせて、SCROLLBAR_QSS をアプリ全体に適用し、スクロールバー自体も
  太く・つまみを大きくして、「一番下や右端にまだ内容がある」ことに
  気づきやすくしている（全タブ共通）。
"""

from i18n import tr
from PyQt6.QtWidgets import (
    QPushButton, QComboBox, QToolTip, QGroupBox, QLabel,
    QVBoxLayout, QFormLayout, QGridLayout, QAbstractItemView,
)
from PyQt6.QtCore import QPoint, QObject, QEvent, QTimer


# ---------------------------------------------------------------
# 枠（QGroupBox）の見出しを大きな太字にする（v2.1.10〜）
# ---------------------------------------------------------------
# QGroupBox のタイトルは枠の線の上に小さく出るだけで分かりにくかったため、
# 枠の中の一番上に、大きめの太字のラベルとして見出しを出す。
# QGroupBox のフォントを大きくすると中のボタン等にも引き継がれてしまうので、
# フォントは変えず、タイトルを空にしてラベルを差し込む方式にしている。
HEADING_STYLE = "font-size: 15px; font-weight: bold; color: #333; background: transparent;"


class HeadingLabel(QLabel):
    """枠の見出し。長い見出しで列が横に広がらないよう、望ましい幅に上限を付けて折り返す。"""

    def __init__(self, text, max_width=320):
        super().__init__(text)
        self.setWordWrap(True)
        self.setStyleSheet(HEADING_STYLE)
        self._max_width = max_width

    def sizeHint(self):
        hint = super().sizeHint()
        if hint.width() > self._max_width:
            hint.setWidth(self._max_width)
            hint.setHeight(self.heightForWidth(self._max_width))
        return hint

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        if hint.width() > self._max_width:
            hint.setWidth(self._max_width)
        return hint


def hint_label(text):
    """見出しの下に添える、小さな灰色の注記。"""
    label = QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet("font-size: 13px; color: #666;")
    return label


def scroll_lists_by_pixel(root, step_px=20):
    """root の中の一覧（QListWidget など）を、1行ずつではなくピクセル単位でスクロールさせる。

    v2.1.10〜: 一覧は既定で「1行ずつ」スクロールするが、見出し行と普通の行のように
    行の高さが混ざっていると、スクロールバーを一番下まで下ろしても最後の行が
    途中で切れて見えなくなっていた（GUIアイコン編集の状態一覧の「照準」など）。
    ピクセル単位にすると、一番下まで下ろせば最後の行まで必ず全部見える。
    戻り値は変えた一覧の数。"""
    changed = 0
    for view in root.findChildren(QAbstractItemView):
        view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        view.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        view.verticalScrollBar().setSingleStep(step_px)
        # Qt は、横スクロールバーが出る前に縦にスクロールできる量を決めてしまい、
        # あとから横スクロールバー（太さ20px）が出ても、その分を足し直さない。
        # そのままだと一番下まで下ろしても最後の1行が横スクロールバーの裏に隠れるので、
        # 横スクロールバーが出たり消えたりしたら、一覧の配置を計算し直す。
        watcher = _HorizontalBarWatcher(view)
        view.horizontalScrollBar().installEventFilter(watcher)
        view._hbar_watcher = watcher  # 消されないよう持っておく
        changed += 1
    return changed


class _HorizontalBarWatcher(QObject):
    def __init__(self, view):
        super().__init__(view)
        self._view = view

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.Show, QEvent.Type.Hide):
            QTimer.singleShot(0, self._view.doItemsLayout)
        return False


def group_heading(group):
    """枠の見出しの文字（見出しラベルに移した後でも、元のタイトルでも取れる）。"""
    return group.property("heading") or group.title()


def apply_section_headings(root):
    """root の中の、タイトル付きの QGroupBox すべての見出しを、大きな太字のラベルにする。
    タブを組み立て終えた後に1回呼ぶ。すでに見出しラベルになっている枠（タイトルが空）は飛ばす。
    戻り値は変えた枠の数。"""
    changed = 0
    for group in root.findChildren(QGroupBox):
        title = group.title()
        layout = group.layout()
        if not title or layout is None or group.isCheckable():
            continue
        label = HeadingLabel(title)
        if isinstance(layout, QVBoxLayout):
            layout.insertWidget(0, label)
        elif isinstance(layout, QFormLayout):
            layout.insertRow(0, label)
        elif isinstance(layout, QGridLayout):
            _insert_grid_heading(layout, label)
        else:
            continue  # 横並びなど、見出しを上に置けない作り（今は無い）
        group.setProperty("heading", title)
        group.heading_label = label
        group.setTitle("")
        changed += 1
    return changed


def _insert_grid_heading(grid, label):
    """QGridLayout の中身を1行ずつ下げて、一番上の行に見出しを入れる。"""
    items = []
    while grid.count():
        idx = grid.count() - 1
        row, col, rspan, cspan = grid.getItemPosition(idx)
        items.append((grid.takeAt(idx), row, col, rspan, cspan))
    cols = max([c + cs for _i, _r, c, _rs, cs in items] or [1])
    grid.addWidget(label, 0, 0, 1, cols)
    for item, row, col, rspan, cspan in items:
        grid.addItem(item, row + 1, col, rspan, cspan)


def fix_button_widths(widget, extra_px=8):
    """
    widget配下の全QPushButton/QComboBoxに、内容（文字）が欠けたり
    中央からずれたりしない最小幅を保証する。

    パネルを一通り組み立て終えた直後（_build_ui()の最後など）に
    1回呼べば、そのパネル内の全ボタン・コンボボックスに再帰的に効く。

    【注意】十字キーの移動ボタンや色スウォッチのように、setFixedSize()で
    意図的に小さい正方形にしているボタンまで広げてしまうと、その分だけ
    パネル全体の最小幅が無駄に大きくなる。すでに幅が固定されている
    （setFixedSize済み＝最小幅と最大幅が一致している）ボタンは対象から
    除外し、意図したサイズのままにする。
    """
    QWIDGETSIZE_MAX = 16777215  # Qtの「制約なし」を表す既定の最大サイズ
    for btn in widget.findChildren(QPushButton):
        if btn.minimumWidth() == btn.maximumWidth() and btn.maximumWidth() < QWIDGETSIZE_MAX:
            continue  # setFixedSize済み（意図的な固定サイズ）は触らない
        hint = btn.sizeHint().width()
        if hint > 0:
            btn.setMinimumWidth(hint + extra_px)
    for combo in widget.findChildren(QComboBox):
        hint = combo.sizeHint().width()
        if hint > 0:
            combo.setMinimumWidth(hint)


# 縦・横ともに太く、つまみ（ノブ）も大きく見やすいスクロールバー。
# 「一番下にまだボタンがあるのに気づきにくい」という指摘への対応。
# QApplication.setStyleSheet() に連結して使うことで、全タブ・全ダイアログの
# QScrollArea / QListWidget / QTextEdit 等に共通で効く。
SCROLLBAR_QSS = """
QScrollBar:vertical {
    width: 20px;
    background: #e8e8e8;
    margin: 0px;
}
QScrollBar::handle:vertical {
    background: #949ba3;
    min-height: 40px;
    border-radius: 7px;
    margin: 2px;
}
QScrollBar::handle:vertical:hover {
    background: #6f7680;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
    border: none;
    background: none;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
}

QScrollBar:horizontal {
    height: 20px;
    background: #e8e8e8;
    margin: 0px;
}
QScrollBar::handle:horizontal {
    background: #949ba3;
    min-width: 40px;
    border-radius: 7px;
    margin: 2px;
}
QScrollBar::handle:horizontal:hover {
    background: #6f7680;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
    border: none;
    background: none;
}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: none;
}
"""


class NoticeButton(QPushButton):
    """マウスを載せている間だけ、注意事項をフローティング枠に表示するボタン。

    長い注意文を画面に常時置いておくと、その分だけ操作に使う領域が狭くなり、
    毎回読むわけでもないのに目立ち続けてしまう。かといって消してしまうと
    「正方形しか受け付けない」等の制約に気づけない。そこで、普段は小さな
    ボタンだけを置き、マウスオーバー（またはクリック）で内容を出す形にした。

    表示にはQtのツールチップの仕組みをそのまま使う（＝OS標準の
    フローティング枠なので、ウィンドウの端でも自動で位置が調整される）。
    既定のツールチップは表示までに間があるので、enterEvent で即座に出す。
    """

    def __init__(self, text=tr("⚠ 注意事項"), notices=(), parent=None):
        super().__init__(text, parent)
        self._notices = list(notices)
        # 注意書きだと一目で分かるよう、黄色地＋黒の外枠＋黒文字にする。
        # （淡い色の文字だけだと、他のボタンに埋もれて気づかれない）
        self.setStyleSheet(
            "QPushButton {"
            "  background-color: #ffd633;"
            "  color: #000000;"
            "  font-weight: bold;"
            "  border: 2px solid #000000;"
            "  border-radius: 4px;"
            "  padding: 4px 10px;"
            "}"
            "QPushButton:hover { background-color: #ffe066; }"
            "QPushButton:pressed { background-color: #f0c200; }"
        )
        # マウスオーバーを待たずに知りたい人のために、クリックでも同じものを出す
        self.clicked.connect(self._show_notices)
        # 標準のツールチップも設定しておく（キーボード操作や、
        # enterEvent が来ない環境でのフォールバック）
        self.setToolTip(self._html())

    def set_notices(self, notices):
        self._notices = list(notices)
        self.setToolTip(self._html())

    def _html(self):
        items = "".join(f"<li style='margin-bottom:6px;'>{n}</li>" for n in self._notices)
        return f"<div style='max-width:420px;'><ul style='margin-left:-20px;'>{items}</ul></div>"

    def _show_notices(self):
        # ボタンの真下に出す（枠が画面外に出る場合はQt側が自動で寄せてくれる）
        QToolTip.showText(self.mapToGlobal(QPoint(0, self.height())), self._html(), self)

    def enterEvent(self, event):
        self._show_notices()
        super().enterEvent(event)

    def leaveEvent(self, event):
        QToolTip.hideText()
        super().leaveEvent(event)
