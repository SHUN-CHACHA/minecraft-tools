# -*- coding: utf-8 -*-
"""test_list_scroll_bottom から別プロセスで呼ぶ確認用スクリプト（単体では使わない）。

offscreen では文字幅の計算が本番と違い、「横スクロールバーが出ると最後の行が隠れる」
不具合が再現しないため、本番と同じ windows の描画方式（画面には出さない）で測る。
結果は最後の行に JSON で出す。"""
import json
import os
import sys
import time

os.environ["QT_QPA_PLATFORM"] = "windows"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtCore import Qt  # noqa: E402
from helpers import get_app, make_window  # noqa: E402
import main as M  # noqa: E402

app = get_app()
app.setStyleSheet(M.BUTTON_STYLESHEET)  # 本番と同じく、ウィンドウを作る前に設定
win = make_window()
win.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
win.show()
win.tabs.setCurrentWidget(win.gui_icon_tab)
lw = win.gui_icon_tab.variant_list
results = []
for height in (650, 700, 790, 850, 950):
    win.resize(1300, height)
    for _ in range(15):
        app.processEvents()
        time.sleep(0.01)
    sb = lw.verticalScrollBar()
    sb.setValue(sb.maximum())
    app.processEvents()
    last = lw.visualItemRect(lw.item(lw.count() - 1))
    results.append({"height": height, "last_bottom": last.bottom(),
                    "viewport": lw.viewport().height(), "scroll_max": sb.maximum()})
win.close()
print(json.dumps({"platform": app.platformName(), "results": results}))
