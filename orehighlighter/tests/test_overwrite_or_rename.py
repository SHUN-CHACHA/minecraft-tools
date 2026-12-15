"""
上書きするか、別の名前で保存するかを聞くテスト（v2.5.2〜）。

- 「今あるパックを直す」で開いたパックを作るとき（開いてから最初の1回）と、
  同じ名前の別のパックがあるときに、「上書きする／別の名前で保存／やめる」を聞く
- 「別の名前で保存」なら作らずに名前の欄へ移る（くわしく設定は「出力設定」タブの「パック名」）。
  名前を変えて作ると、元のパックはそのまま残る
- 作ったあとの作り直しでは、もう聞かない
"""

import os
import unittest

from helpers import answer_overwrite, make_ready_window, silence_dialogs

import main as M


class TestOverwriteOrRename(unittest.TestCase):
    def setUp(self):
        silence_dialogs()
        self.window, self.bt, self.tmp, self.block_dir, self.out = make_ready_window("TestPack")
        self.easy = self.window.easy_page
        self.window.set_ui_mode(M.UI_MODE_DETAIL)
        self.zip_path = os.path.join(self.out, "TestPack.zip")
        self.window.on_generate()  # 最初のパックを作る（新しいパックなので聞かない）
        self.assertTrue(os.path.isfile(self.zip_path))

    def tearDown(self):
        silence_dialogs()

    def _open_pack(self):
        self.easy.start_new_pack(ask=False)
        self.assertTrue(self.easy.open_pack_path(self.zip_path))
        self.assertEqual(self.easy.generation_target()[0], "self")
        self.window.tabs.setCurrentIndex(0)

    def _read(self, path):
        with open(path, "rb") as f:
            return f.read()

    def test_new_pack_is_not_asked_and_regenerating_is_not_asked(self):
        asked = answer_overwrite("やめる")
        self.window.on_generate()  # 作ったばかりのパックの作り直し
        self.assertEqual(asked, [])

    def test_opened_pack_asks_once_and_overwrite_overwrites(self):
        self._open_pack()
        asked = answer_overwrite("上書きする")
        self.assertTrue(self.easy.run_generate())
        self.assertEqual(len(asked), 1)
        self.assertIn("開いているパック「TestPack」を、今の内容で上書きしますか？", asked[0])
        self.assertTrue(self.easy.run_generate())
        self.assertEqual(len(asked), 1, "作ったあとの作り直しでは、もう聞かない")

    def test_opened_pack_cancel_makes_nothing(self):
        self._open_pack()
        before = self._read(self.zip_path)
        mtime = os.path.getmtime(self.zip_path)
        answer_overwrite("やめる")
        self.assertFalse(self.easy.run_generate())
        self.assertEqual(os.path.getmtime(self.zip_path), mtime)
        self.assertEqual(self._read(self.zip_path), before)

    def test_opened_pack_save_as_goes_to_name_field_and_keeps_original(self):
        self._open_pack()
        before = self._read(self.zip_path)
        asked = answer_overwrite("別の名前で保存")
        self.assertFalse(self.easy.run_generate())
        self.assertEqual(len(asked), 1)
        self.assertIs(self.window.tabs.currentWidget(), self.bt.output_settings_tab,
                      "「出力設定」タブに切り替わる")
        self.assertTrue(self.easy.new_panel.isVisibleTo(self.easy), "かんたんモードの名前の欄も出す")
        self.assertIn("別のパックとして保存します", self.easy.edit_state_label.text())
        self.assertIn("新しい名前を付けて作ると、別のパックとして保存します", self.window.pack_state_label.text())

        self.bt.pack_name_edit.setText("TestPack別名")
        self.assertEqual(self.easy.generation_target()[0], "new")
        self.assertIn("「TestPack別名」という別のパックとして保存します", self.easy.edit_state_label.text())
        self.assertTrue(self.easy.run_generate())
        self.assertEqual(len(asked), 1, "新しい名前なら、もう聞かない")
        self.assertTrue(os.path.isfile(os.path.join(self.out, "TestPack別名.zip")))
        self.assertEqual(self._read(self.zip_path), before, "元のパックはそのまま")

    def test_easy_mode_save_as_shows_the_name_field(self):
        self.window.set_ui_mode(M.UI_MODE_EASY)
        self._open_pack()
        self.assertFalse(self.easy.new_panel.isVisibleTo(self.easy), "直しているときは名前の欄を出さない")
        answer_overwrite("別の名前で保存")
        self.easy.on_generate_clicked()
        self.assertTrue(self.easy.new_panel.isVisibleTo(self.easy))
        self.assertIs(self.window.ui_mode, M.UI_MODE_EASY)

    def test_same_name_pack_save_as_goes_to_name_field(self):
        names = [b["filename"] for b in self.bt.target_blocks]
        self.easy.start_new_pack(ask=False)
        self.bt.pack_name_edit.setText("TestPack")
        self.bt._add_targets(names)
        self.assertEqual(self.easy.generation_target()[0], "taken")
        self.window.tabs.setCurrentIndex(0)
        before = self._read(self.zip_path)
        asked = answer_overwrite("別の名前で保存")
        self.assertFalse(self.easy.run_generate())
        self.assertIn("上書きしますか？ それとも別の名前で保存しますか？", asked[0])
        self.assertIs(self.window.tabs.currentWidget(), self.bt.output_settings_tab)
        self.assertEqual(self._read(self.zip_path), before)


if __name__ == "__main__":
    unittest.main()
