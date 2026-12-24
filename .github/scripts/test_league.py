"""Tests for league.py's error handling. No network: everything deeplol is mocked.

    python3 -m unittest discover -s .github/scripts -p "test_*.py"
"""

import contextlib
import io
import os
import sys
import tempfile
import time
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import league  # noqa: E402

DAY = 24 * 3600


def http_error(code):
    return urllib.error.HTTPError("https://example.test", code, "error", {}, None)


def run_main(**patches):
    """Run league.main() with no arguments; return (exit code or None, printed output)."""
    out = io.StringIO()
    code = None
    with mock.patch.object(sys, "argv", ["league.py"]), contextlib.redirect_stdout(out):
        try:
            league.main()
        except SystemExit as e:
            code = e.code
    return code, out.getvalue()


@mock.patch.object(league.time, "sleep", lambda s: None)
class DeeplolRequests(unittest.TestCase):
    def test_404_on_summoner_is_riot_id_not_found_and_not_retried(self):
        with mock.patch.object(league, "download", side_effect=http_error(404)) as dl:
            with self.assertRaises(league.RiotIdNotFound):
                league.deeplol("/summoner/summoner", riot_id_name="x", riot_id_tag_line="y", platform_id="NA1")
        self.assertEqual(dl.call_count, 1)

    def test_404_elsewhere_is_an_outage_after_retries(self):
        with mock.patch.object(league, "download", side_effect=http_error(404)) as dl:
            with self.assertRaises(league.DeeplolDown):
                league.deeplol("/match/match-cached", match_id="1")
        self.assertEqual(dl.call_count, 3)

    def test_5xx_on_summoner_is_an_outage_after_retries(self):
        with mock.patch.object(league, "download", side_effect=http_error(503)) as dl:
            with self.assertRaises(league.DeeplolDown):
                league.deeplol("/summoner/summoner", riot_id_name="x")
        self.assertEqual(dl.call_count, 3)

    def test_network_error_is_an_outage_after_retries(self):
        with mock.patch.object(league, "download", side_effect=urllib.error.URLError("no route")) as dl:
            with self.assertRaises(league.DeeplolDown):
                league.deeplol("/summoner/summoner", riot_id_name="x")
        self.assertEqual(dl.call_count, 3)

    def test_recovers_after_a_temporary_error(self):
        with mock.patch.object(league, "download", side_effect=[http_error(502), b'{"ok": 1}']):
            self.assertEqual(league.deeplol("/summoner/summoner"), {"ok": 1})


class Main(unittest.TestCase):
    def test_riot_id_not_found_fails_with_a_clear_message(self):
        with mock.patch.object(league, "RIOT_ID", "Someone#1234"), \
                mock.patch.object(league, "fetch", side_effect=league.RiotIdNotFound("404")):
            code, out = run_main()
        self.assertEqual(code, 1)
        self.assertIn("::error::", out)
        self.assertIn("Someone#1234", out)
        self.assertIn("RIOT_ID repository variable", out)

    def test_outage_with_a_fresh_card_keeps_it_and_passes(self):
        state = {"updated": time.time() - 2 * DAY}
        with mock.patch.object(league, "fetch", side_effect=league.DeeplolDown("503")), \
                mock.patch.object(league, "previous_state", return_value=state), \
                mock.patch.object(league, "render") as render:
            code, out = run_main()
        self.assertIsNone(code)
        self.assertIn("::warning::", out)
        render.assert_not_called()

    def test_outage_with_a_stale_card_fails(self):
        state = {"updated": time.time() - 8 * DAY}
        with mock.patch.object(league, "fetch", side_effect=league.DeeplolDown("503")), \
                mock.patch.object(league, "previous_state", return_value=state):
            code, out = run_main()
        self.assertEqual(code, 1)
        self.assertIn("::error::", out)
        self.assertIn("8 days old", out)

    def test_outage_with_no_saved_card_fails(self):
        with mock.patch.object(league, "fetch", side_effect=league.DeeplolDown("503")), \
                mock.patch.object(league, "previous_state", return_value=None):
            code, out = run_main()
        self.assertEqual(code, 1)
        self.assertIn("no saved card", out)

    def test_stale_card_without_an_outage_is_not_an_error(self):
        # deeplol is up and simply has nothing new
        with mock.patch.object(league, "fetch", return_value=None), \
                mock.patch.object(league, "previous_state", return_value={"updated": time.time() - 30 * DAY}):
            code, _ = run_main()
        self.assertIsNone(code)


class CheckStale(unittest.TestCase):
    def test_boundary_is_seven_days(self):
        now = 1_000_000_000
        self.assertIsNone(league.check_stale({"updated": now - 7 * DAY}, now))
        self.assertIsNotNone(league.check_stale({"updated": now - 7 * DAY - 1}, now))

    def test_missing_state(self):
        self.assertIsNotNone(league.check_stale(None))
        self.assertIsNotNone(league.check_stale({}))


class BustReadmeCache(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.readme = os.path.join(self.dir.name, "README.md")

    def run_bust(self, text):
        with open(self.readme, "w") as f:
            f.write(text)
        with mock.patch.object(league, "README", self.readme):
            league.bust_readme_cache("<svg/>")
        with open(self.readme) as f:
            return f.read()

    def test_readme_without_the_card_is_untouched(self):
        text = "# Hi\n\n<img src=\"stats.svg\">\n"
        self.assertEqual(self.run_bust(text), text)

    def test_missing_readme_is_fine(self):
        with mock.patch.object(league, "README", os.path.join(self.dir.name, "nope.md")):
            league.bust_readme_cache("<svg/>")

    def test_readme_with_the_card_gets_a_versioned_url(self):
        out = self.run_bust('<img src="league.svg">')
        self.assertRegex(out, r'src="https://raw\.githubusercontent\.com/.*/league\.svg\?v=[0-9a-f]{8}"')


if __name__ == "__main__":
    unittest.main()
