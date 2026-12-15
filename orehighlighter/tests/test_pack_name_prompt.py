"""
パックの名前を付けずに（または自動で付いた名前のまま）「リソースパックを生成」を押したときのテスト。

- 名前が空: 案内を閉じたら、名前の欄へ移る（くわしく設定は「出力設定」タブの「パック名」、
  かんたんモードは「2.」の名前の欄）
- 自動で付いた名前（PrismOre, PrismOre2…）のまま: 最初の1回だけ「この名前で作りますか？」と聞く。
  「名前を変える」（✕・Esc も同じ）なら作らずに名前の欄へ移る。「この名前で作る」なら作り、
  そのパックを作り直すときは、もう聞かない
- 自分で名前を付けたときや、開いたパックを直すときは聞かない
"""

import os
import unittest

from helpers import make_ready_window, silence_dialogs
from PyQt6.QtWidgets import QMessageBox

import main as M


class TestPackNamePrompt(unittest.TestCase):
    def setUp(self):
        silence_dialogs()
        self.window, self.bt, self.tmp, self.block_dir, self.out = make_ready_window("TestPack")
        self.easy = self.window.easy_page
        self.window.set_ui_mode(M.UI_MODE_DETAIL)
        self.asked = []
        self._orig_exec = QMessageBox.exec

    def tearDown(self):
        QMessageBox.exec = self._orig_exec
        silence_dialogs()

    def _answer_name_question(self, button_text):
        """「パックの名前」の質問に、指定した文のボタンを押して答える（ほかの画面は OK）。"""
        asked = self.asked

        def fake_exec(box):
            if box.windowTitle() == "パックの名前":
                asked.append(box.text())
                for b in box.buttons():
                    if b.text() == button_text:
                        b.click()
                        return 0
            return QMessageBox.StandardButton.Ok

        QMessageBox.exec = fake_exec

    def _start_auto_named_pack(self):
        names = [b["filename"] for b in self.bt.target_blocks]
        self.easy.start_new_pack(ask=False)
        self.bt._add_targets(names)
        self.window.tabs.setCurrentIndex(0)
        return self.bt.get_pack_name()

    def _zips(self):
        return sorted(n for n in os.listdir(self.out) if n.endswith(".zip"))

    def test_empty_name_moves_to_the_pack_name_field_in_detail_mode(self):
        self.window.tabs.setCurrentIndex(0)
        self.bt.pack_name_edit.setText("")
        self.window.on_generate()
        self.assertIs(self.window.tabs.currentWidget(), self.bt.output_settings_tab,
                      "「出力設定」タブに切り替わる")
        self.assertEqual(self._zips(), [])

    def test_empty_name_in_easy_mode_stays_on_the_easy_page(self):
        self.window.set_ui_mode(M.UI_MODE_EASY)
        self.bt.pack_name_edit.setText("")
        self.assertFalse(self.window._focus_detail_pack_name(), "かんたんモードではタブを切り替えない")
        self.easy.on_generate_clicked()
        self.assertEqual(self._zips(), [])

    def test_auto_name_asks_once_and_rename_goes_to_the_name_field(self):
        name = self._start_auto_named_pack()
        self.assertEqual(self.easy._auto_name, name)
        self._answer_name_question("名前を変える")
        self.window.on_generate()
        self.assertEqual(len(self.asked), 1)
        self.assertIn(f"「{name}」という名前でパックを作ります", self.asked[0])
        self.assertEqual(self._zips(), [], "名前を変えると答えたら作らない")
        self.assertIs(self.window.tabs.currentWidget(), self.bt.output_settings_tab)

    def test_auto_name_use_it_makes_the_pack_and_does_not_ask_again(self):
        name = self._start_auto_named_pack()
        self._answer_name_question("この名前で作る")
        self.window.on_generate()
        self.assertEqual(self._zips(), [name + ".zip"])
        self.assertEqual(len(self.asked), 1)
        self.window.on_generate()  # 同じパックを作り直す
        self.assertEqual(len(self.asked), 1, "作り直すときは、もう聞かない")

    def test_own_name_is_not_asked(self):
        self._start_auto_named_pack()
        self.bt.pack_name_edit.setText("自分で付けた名前")
        self._answer_name_question("名前を変える")
        self.window.on_generate()
        self.assertEqual(self.asked, [])
        self.assertEqual(self._zips(), ["自分で付けた名前.zip"])

    def test_easy_mode_asks_too(self):
        self.window.set_ui_mode(M.UI_MODE_EASY)
        self._start_auto_named_pack()
        self._answer_name_question("名前を変える")
        self.easy.on_generate_clicked()
        self.assertEqual(len(self.asked), 1)
        self.assertEqual(self._zips(), [])


if __name__ == "__main__":
    unittest.main()
