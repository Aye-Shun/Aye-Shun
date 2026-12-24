"""Tests for league.py. No network: everything deeplol is mocked.

    python3 -m unittest discover -s .github/scripts -p "test_*.py"
"""

import contextlib
import http.client
import io
import os
import sys
import tempfile
import unittest
import urllib.error
import xml.etree.ElementTree as ET
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import league  # noqa: E402

ATTEMPTS = len(league.RETRY_WAITS) + 1


def http_error(code):
    return urllib.error.HTTPError("https://example.test", code, "error", {}, None)


def run_main():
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
        self.assertEqual(dl.call_count, ATTEMPTS)

    def test_5xx_on_summoner_is_an_outage_after_retries(self):
        with mock.patch.object(league, "download", side_effect=http_error(503)) as dl:
            with self.assertRaises(league.DeeplolDown):
                league.deeplol("/summoner/summoner", riot_id_name="x")
        self.assertEqual(dl.call_count, ATTEMPTS)

    def test_network_error_is_an_outage_after_retries(self):
        with mock.patch.object(league, "download", side_effect=urllib.error.URLError("no route")) as dl:
            with self.assertRaises(league.DeeplolDown):
                league.deeplol("/summoner/summoner", riot_id_name="x")
        self.assertEqual(dl.call_count, ATTEMPTS)

    def test_a_connection_dropped_mid_answer_is_retried(self):
        for error in (ConnectionResetError(), http.client.IncompleteRead(b"{")):
            with self.subTest(error=error), \
                    mock.patch.object(league, "download", side_effect=[error, b'{"ok": 1}']):
                self.assertEqual(league.deeplol("/match/matches"), {"ok": 1})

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

    def test_outage_fails_and_keeps_the_card(self):
        for error in (league.DeeplolDown("503"), urllib.error.URLError("ddragon")):
            with self.subTest(error=error), mock.patch.object(league, "fetch", side_effect=error), \
                    mock.patch.object(league, "save") as save:
                code, out = run_main()
                self.assertEqual(code, 1)
                self.assertIn("::error::", out)
                save.assert_not_called()

    def test_nothing_new_passes(self):
        with mock.patch.object(league, "fetch", return_value=None):
            code, out = run_main()
        self.assertIsNone(code)
        self.assertIn("nothing new", out)


def game(result="win", start=1798062835331, champion="Shen"):
    return {"champion": champion, "result": result, "kda": "4/6/16", "start": start, "duration": 1904, "icon": None}


def sample(**changes):
    return {"riot_id": "Some <One>#NA1", "platform": "na1", "queue": "Ranked Solo/Duo", "tier": "EMERALD",
            "division": "III", "lp": 60, "wins": 84, "losses": 89, "emblem": None,
            "games": [game("loss"), game("win")], "state": {"latest": "NA1_1"}, **changes}


class Fetch(unittest.TestCase):
    """fetch() skips the heavy downloads only when no game was played and the rank is the same."""

    RANK = {"tier": "EMERALD", "division": 3, "league_points": 60, "wins": 84, "losses": 89}

    def run_fetch(self, latest, previous):
        answers = {
            "/summoner/summoner": {"summoner_basic_info_dict": {
                "puu_id": "p", "riot_id_name": "Some", "riot_id_tag_line": "NA1"}},
            "/summoner/summoner-realtime": {"season_tier_info_dict": {"ranked_solo_5x5": self.RANK}},
            "/match/matches": {"match_id_list": [{"match_id": latest}]},
        }
        with mock.patch.object(league, "RIOT_ID", "Some#NA1"), \
                mock.patch.dict(os.environ, {"LEAGUE_FORCE": ""}), \
                mock.patch.object(league, "deeplol", side_effect=lambda path, **kw: answers[path]), \
                mock.patch.object(league, "previous_state", return_value=previous), \
                mock.patch.object(league, "champion_icons", return_value={}), \
                mock.patch.object(league, "emblem_uri", return_value=None), \
                mock.patch.object(league, "session_games", return_value=[game()]):
            return league.fetch()

    def test_same_match_and_rank_is_skipped(self):
        self.assertIsNone(self.run_fetch("NA1_1", {"latest": "NA1_1", **self.RANK}))

    def test_a_new_match_is_not_skipped(self):
        stats = self.run_fetch("NA1_2", {"latest": "NA1_1", **self.RANK})
        self.assertEqual(stats["state"]["latest"], "NA1_2")


class Render(unittest.TestCase):
    def test_both_themes_are_valid_svg_and_differ(self):
        light, dark = (league.render(sample(), theme) for theme in ("light", "dark"))
        for svg in (light, dark):
            ET.fromstring(svg)
        self.assertNotEqual(light, dark)

    def test_odd_data(self):
        for changes in ({"tier": None, "division": None, "wins": 0, "losses": 0, "games": []},
                        {"tier": "MASTER", "division": "I"}, {"division": None},
                        {"games": [game("remake")] * 30}):
            with self.subTest(changes=changes):
                svg = league.render(sample(**changes))
                ET.fromstring(svg)
                self.assertNotIn("None", svg)

    def test_counts_read_naturally(self):
        svg = league.render(sample())
        self.assertIn("Last session: 1 win, 1 loss.", svg)
        self.assertIn("Emerald III, 60 LP", svg)


class Save(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patch = mock.patch.object(league, "OUT_DIR", tmp.name)
        patch.start()
        self.addCleanup(patch.stop)

    def save(self, stats):
        with contextlib.redirect_stdout(io.StringIO()):
            return league.save(stats)

    def test_writes_both_cards_and_remembers_their_data(self):
        self.assertIsNone(league.previous_state())
        self.assertTrue(self.save(sample()))
        self.assertEqual(sorted(os.listdir(league.OUT_DIR)), ["league-dark.svg", "league.svg"])
        self.assertEqual(league.previous_state(), {"latest": "NA1_1"})

    def test_a_missing_card_means_no_previous_state(self):
        self.save(sample())
        os.remove(os.path.join(league.OUT_DIR, "league-dark.svg"))
        self.assertIsNone(league.previous_state())
        self.assertTrue(self.save(sample()))

    def test_does_not_write_when_the_cards_would_look_the_same(self):
        self.save(sample())
        self.assertFalse(self.save(sample(state={"latest": "NA1_2"})))
        self.assertTrue(self.save(sample(lp=61)))


if __name__ == "__main__":
    unittest.main()
