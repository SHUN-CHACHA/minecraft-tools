"""
起動時のバージョン更新確認機能のテスト。

対象:
  - main.py の is_newer_version() / _parse_version_tuple()（純粋関数）
  - OreHighlighterWindow._show_update_banner() / _dismiss_update_banner()
  - OreHighlighterWindow._on_update_check_finished()（実際のネットワークは使わず、
    FakeReplyで様々な応答パターンを再現する）
  - OreHighlighterWindow._check_for_updates() が例外を投げずに呼べること（スモークテスト）
  - ウィンドウタイトルにアプリ名とバージョンが含まれること

実際のGitHub APIへは一切アクセスしない（テスト環境はネットワーク遮断されている
ことがあるため、FakeReplyで全パターンをオフラインに再現する）。
"""

import json
import os
import unittest

from helpers import make_window, get_app
import main as M
from PyQt6.QtNetwork import QNetworkReply


class FakeReply:
    """QNetworkReplyの代わりに使う、テスト用の最小限のダミー。"""

    def __init__(self, body: bytes = b"", error=QNetworkReply.NetworkError.NoError):
        self._body = body
        self._error = error
        self.delete_called = False

    def error(self):
        return self._error

    def readAll(self):
        return self._body

    def deleteLater(self):
        self.delete_called = True


class TestVersionComparison(unittest.TestCase):
    def test_newer_patch_version_is_detected(self):
        self.assertTrue(M.is_newer_version("v2.1.3", "2.1.2"))

    def test_newer_minor_version_is_detected(self):
        self.assertTrue(M.is_newer_version("v2.2.0", "2.1.2"))

    def test_newer_major_version_is_detected(self):
        self.assertTrue(M.is_newer_version("v3.0.0", "2.1.2"))

    def test_same_version_is_not_newer(self):
        self.assertFalse(M.is_newer_version("v2.1.2", "2.1.2"))

    def test_older_version_is_not_newer(self):
        self.assertFalse(M.is_newer_version("v2.1.0", "2.1.2"))

    def test_leading_v_is_optional_on_either_side(self):
        self.assertTrue(M.is_newer_version("2.1.3", "v2.1.2"))

    def test_unparseable_remote_version_is_not_treated_as_newer(self):
        self.assertFalse(M.is_newer_version("not-a-version", "2.1.2"))

    def test_unparseable_current_version_is_not_treated_as_older(self):
        self.assertFalse(M.is_newer_version("v2.1.3", "not-a-version"))


def _release(tag, prerelease=False, draft=False, html_url=None):
    """GitHub Releases APIの一覧に入っている1件分を模したdict。"""
    return {
        "tag_name": tag,
        "prerelease": prerelease,
        "draft": draft,
        "html_url": html_url or f"https://example.invalid/releases/tag/{tag}",
    }


class TestPickLatestRelease(unittest.TestCase):
    def test_update_check_targets_minecraft_tools_repo(self):
        self.assertEqual(M.GITHUB_REPO, "SHUN-CHACHA/minecraft-tools")
        self.assertIn("minecraft-tools", M.GITHUB_RELEASES_API_URL)
        self.assertNotIn("/releases/latest", M.GITHUB_RELEASES_API_URL)

    def test_only_orehighlighter_tags_are_considered(self):
        releases = [
            _release("headfirework-v1.3.0"),
            _release("orehighlighter-v2.1.4"),
            _release("headfirework-paper-v1.2.0"),
            _release("gamepadlite-v26.3.2"),
        ]
        self.assertEqual(
            M.pick_latest_release(releases),
            ("2.1.4", "https://example.invalid/releases/tag/orehighlighter-v2.1.4"),
        )

    def test_highest_version_wins_regardless_of_order(self):
        releases = [
            _release("orehighlighter-v2.1.4"),
            _release("orehighlighter-v2.10.0"),
            _release("orehighlighter-v2.2.0"),
        ]
        self.assertEqual(M.pick_latest_release(releases)[0], "2.10.0")

    def test_prerelease_and_draft_are_skipped(self):
        releases = [
            _release("orehighlighter-v3.0.0-beta.1", prerelease=True),
            _release("orehighlighter-v2.9.0", draft=True),
            _release("orehighlighter-v2.1.5"),
        ]
        self.assertEqual(M.pick_latest_release(releases)[0], "2.1.5")

    def test_no_orehighlighter_release_returns_none(self):
        self.assertIsNone(M.pick_latest_release([_release("headfirework-v1.3.0")]))
        self.assertIsNone(M.pick_latest_release([]))

    def test_non_list_input_returns_none(self):
        self.assertIsNone(M.pick_latest_release({"tag_name": "orehighlighter-v9.9.9"}))
        self.assertIsNone(M.pick_latest_release(None))

    def test_missing_html_url_falls_back_to_releases_page(self):
        rel = {"tag_name": "orehighlighter-v2.1.5", "prerelease": False, "draft": False}
        self.assertEqual(M.pick_latest_release([rel])[1], M.GITHUB_RELEASES_PAGE_URL)


class TestUpdateBanner(unittest.TestCase):
    def setUp(self):
        self.win = make_window()

    def tearDown(self):
        self.win.close()

    def test_banner_is_created_when_shown(self):
        self.assertIsNone(self.win._update_banner)
        self.win._show_update_banner("v9.9.9", "https://example.invalid/release")
        self.assertIsNotNone(self.win._update_banner)

    def test_banner_is_not_duplicated_on_repeated_calls(self):
        self.win._show_update_banner("v9.9.9", "https://example.invalid/release")
        first = self.win._update_banner
        self.win._show_update_banner("v9.9.9", "https://example.invalid/release")
        self.assertIs(self.win._update_banner, first)

    def test_dismiss_clears_the_banner(self):
        self.win._show_update_banner("v9.9.9", "https://example.invalid/release")
        self.win._dismiss_update_banner()
        self.assertIsNone(self.win._update_banner)

    def test_dismiss_without_a_banner_does_not_raise(self):
        self.win._dismiss_update_banner()  # 例外が出なければOK
        self.assertIsNone(self.win._update_banner)


class TestOnUpdateCheckFinished(unittest.TestCase):
    def setUp(self):
        self.win = make_window()

    def tearDown(self):
        self.win.close()

    def test_newer_version_in_response_shows_banner(self):
        body = json.dumps([
            _release("orehighlighter-v9.9.9", html_url="https://example.invalid/x"),
        ]).encode("utf-8")
        reply = FakeReply(body=body)
        self.win._on_update_check_finished(reply)
        self.assertIsNotNone(self.win._update_banner)
        self.assertTrue(reply.delete_called)

    def test_same_version_in_response_does_not_show_banner(self):
        body = json.dumps([_release(f"orehighlighter-v{M.APP_VERSION}")]).encode("utf-8")
        reply = FakeReply(body=body)
        self.win._on_update_check_finished(reply)
        self.assertIsNone(self.win._update_banner)

    def test_other_tools_newer_release_does_not_show_banner(self):
        """同じリポジトリの HeadFirework などのリリースは、番号が大きくても案内しない。"""
        body = json.dumps([
            _release("headfirework-v9.9.9"),
            _release("headfirework-paper-v9.9.9"),
            _release(f"orehighlighter-v{M.APP_VERSION}"),
        ]).encode("utf-8")
        reply = FakeReply(body=body)
        self.win._on_update_check_finished(reply)
        self.assertIsNone(self.win._update_banner)

    def test_old_single_release_object_format_is_ignored(self):
        """/releases/latest 形式（listでなくdict）が来ても例外を出さず、案内もしない。"""
        body = json.dumps({"tag_name": "v9.9.9"}).encode("utf-8")
        reply = FakeReply(body=body)
        self.win._on_update_check_finished(reply)
        self.assertIsNone(self.win._update_banner)
        self.assertTrue(reply.delete_called)

    def test_network_error_does_not_raise_or_show_banner(self):
        reply = FakeReply(error=QNetworkReply.NetworkError.HostNotFoundError)
        self.win._on_update_check_finished(reply)  # 例外が出なければOK
        self.assertIsNone(self.win._update_banner)
        self.assertTrue(reply.delete_called)

    def test_malformed_json_does_not_raise(self):
        reply = FakeReply(body=b"{not valid json")
        self.win._on_update_check_finished(reply)  # 例外が出なければOK
        self.assertIsNone(self.win._update_banner)
        self.assertTrue(reply.delete_called)


class TestCheckForUpdatesSmoke(unittest.TestCase):
    def test_check_for_updates_does_not_raise(self):
        """
        実際にネットワークリクエストを投げる経路そのものが例外を出さないことだけを
        確認する（応答の中身はテスト環境のネットワーク状況に依存するため検証しない）。
        """
        get_app()
        win = make_window()
        try:
            win._check_for_updates()  # 例外が出なければOK
        finally:
            win.close()


class TestWindowTitle(unittest.TestCase):
    def test_title_includes_app_name_and_version(self):
        win = make_window()
        try:
            title = win.windowTitle()
            self.assertIn("OreHighlighter", title)
            self.assertIn(M.APP_VERSION, title)
            self.assertIn("鉱石視認性向上ツール", title)
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()


class TestUpdateNoticeOnlyOncePerVersion(unittest.TestCase):
    """閉じた版はもう案内せず、もっと新しい版が出たらまた1回だけ案内する（v2.1.14〜）。"""

    def setUp(self):
        self.win = make_window()

    def tearDown(self):
        self.win.close()

    def _check(self, tag):
        body = json.dumps([_release(tag, html_url="https://example.invalid/x")]).encode("utf-8")
        self.win._on_update_check_finished(FakeReply(body=body))

    def test_closed_version_is_not_shown_again(self):
        self._check("orehighlighter-v9.9.9")
        self.assertIsNotNone(self.win._update_banner)
        self.win._close_update_banner_for_good()
        self.assertIsNone(self.win._update_banner)
        self.assertEqual(self.win._read_dismissed_update_version(), "9.9.9")
        # 次の起動（同じ版）では出ない
        self._check("orehighlighter-v9.9.9")
        self.assertIsNone(self.win._update_banner)
        # もっと新しい版なら、また出る
        self._check("orehighlighter-v9.9.10")
        self.assertIsNotNone(self.win._update_banner)

    def test_opening_download_page_also_counts_as_seen(self):
        from unittest import mock
        self._check("orehighlighter-v9.9.9")
        with mock.patch.object(M.QDesktopServices, "openUrl") as open_url:
            self.win._open_download_page_from_banner()
        opened = open_url.call_args[0][0].toString()
        self.assertEqual(opened, M.DOWNLOAD_PAGE_URL)
        self.assertNotIn("github.com", opened)
        self.assertIsNone(self.win._update_banner)
        self._check("orehighlighter-v9.9.9")
        self.assertIsNone(self.win._update_banner)

    def test_notice_file_is_separate_from_config(self):
        self._check("orehighlighter-v9.9.9")
        self.win._close_update_banner_for_good()
        self.assertNotIn("dismissed_version", self.win._current_config())
        self.assertTrue(os.path.exists(M.UPDATE_NOTICE_PATH))

    def test_broken_notice_file_is_ignored(self):
        os.makedirs(os.path.dirname(M.UPDATE_NOTICE_PATH), exist_ok=True)
        with open(M.UPDATE_NOTICE_PATH, "w", encoding="utf-8") as f:
            f.write("{こわれた")
        self._check("orehighlighter-v9.9.9")
        self.assertIsNotNone(self.win._update_banner)
