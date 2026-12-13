from datetime import date
import json
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import sys
import unittest

from queue_profile import Profile
from recommender import ROOT, SNAPSHOT, Game, Recommender, load_catalog


class QueueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.games = load_catalog()
        cls.model = Recommender(cls.games)
        cls.seeds = [570940, 814380]

    def test_catalog_does_not_offer_unreleased_games_or_known_dlc(self):
        self.assertNotIn(442010, self.games)  # Verified app type "dlc".
        self.assertTrue(all(g.released <= SNAPSHOT and g.tags for g in self.games.values()))
        self.assertTrue(any(g.released.year == 2026 for g in self.games.values()))

    def test_queue_uses_tags_and_excludes_input(self):
        items = self.model.queue(self.seeds)
        ids = [r.appid for r in items]
        self.assertEqual(len(ids), 12)
        self.assertEqual(len(set(ids)), 12)
        self.assertTrue(set(self.seeds).isdisjoint(ids))
        self.assertIn(1245620, ids)
        self.assertIn("Souls-like", next(r.shared_tags for r in items if r.appid == 1245620))

    def test_freshness_moves_new_game_ahead_without_excluding_older_games(self):
        baseline = self.model.queue(self.seeds, freshness_bonus=0)
        ranked = self.model.queue(self.seeds)
        self.assertEqual([r.appid for r in baseline[:2]], [1245620, 3681010])
        self.assertEqual([r.appid for r in ranked[:2]], [3681010, 1245620])
        self.assertTrue(any(self.games[r.appid].released.year < 2020 for r in ranked))

    def test_empty_profile_ranks_review_counts_and_excludes_processed_games(self):
        items = self.model.queue(())
        self.assertEqual(len(items), 12)
        self.assertEqual([r.appid for r in items[:2]], [730, 578080])
        self.assertTrue(all(r.closest_id is None and r.similarity is None for r in items))
        self.assertNotIn(730, [r.appid for r in self.model.queue((), excluded={730})])

        self.assertTrue(all(self.games[r.appid].review_count > 0 for r in items))

    def test_startup_freshness_breaks_close_popularity_without_year_cutoff(self):
        games = {
            1: Game(1, "Classic", date(2010, 1, 1), "Action", ("Action",), 100),
            2: Game(2, "Recent", date(2026, 3, 1), "Action", ("Action",), 98),
            3: Game(3, "Legacy hit", date(2008, 1, 1), "Action", ("Action",), 300),
            4: Game(4, "Unreleased", date(2026, 3, 17), "Action", ("Action",), 1000),
        }
        model = Recommender(games)
        self.assertEqual([r.appid for r in model.queue((), freshness_bonus=0)], [3, 1, 2])
        self.assertEqual([r.appid for r in model.queue(())], [3, 2, 1])

    def test_state_records_each_action_and_keeps_position(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "user.json"
            p = Profile(path)
            p.configure(self.seeds)
            first = self.model.queue(p.favorites)
            p.start(r.appid for r in first)
            p.react("interested")
            p.react("ignore")
            p.react("skip")
            p = Profile(path)
            self.assertEqual(p.current, first[3].appid)
            self.assertEqual(p.favorites, self.seeds)
            self.assertEqual(p.saved, [first[0].appid])
            self.assertEqual([e["action"] for e in p.data["events"]], ["interested", "ignore", "skip"])
            next_ids = {r.appid for r in self.model.queue(p.favorites, p.excluded)}
            self.assertTrue(next_ids.isdisjoint(p.excluded))

    def test_legacy_filtered_queue_is_rebuilt_and_saved_games_are_kept(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "legacy.json"
            profile = Profile(path)
            profile.configure(self.seeds)
            start = self.model.queue(profile.favorites)
            profile.start(r.appid for r in start)
            profile.react("interested")
            profile.data["min_year"] = 2026
            profile.save()

            restored = Profile(path)
            self.assertIsNone(restored.current)
            self.assertEqual(restored.favorites, self.seeds)
            self.assertEqual(restored.saved, [start[0].appid])
            self.assertNotIn("min_year", restored.data)
            rebuilt = self.model.queue(restored.favorites, restored.excluded)
            self.assertTrue(any(self.games[r.appid].released.year < 2026 for r in rebuilt))

    def test_cli_search_preview_pause_and_restart(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "profile.json"
            args = [sys.executable, str(ROOT / "main.py"), "--profile", str(path)]

            def call(extra=(), actions=None):
                return run([*args, *extra], input=actions, text=True, encoding="utf-8",
                           capture_output=True, check=True, timeout=10).stdout

            self.assertIn("570940", call(["--search", "Remastered"]))
            self.assertNotIn("--min-year", call(["--help"]))
            self.assertNotIn("Год релиза", call(actions="0\n"))
            self.assertIn("[1/12]", call(["--games", "570940", "814380", "--list"]))
            self.assertFalse(path.exists())
            first = call(["--games", "570940", "814380"], "1\n2\n\n0\n")
            second = call(actions="1\n0\n0\n")
            self.assertIn("[4/12]", first)
            self.assertIn("[4/12]", second)
            self.assertEqual(len(json.loads(path.read_text(encoding="utf-8"))["events"]), 3)

    def test_cli_starts_with_popular_games_and_switches_to_tags(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "fresh.json"
            args = [sys.executable, str(ROOT / "main.py"), "--profile", str(path)]

            def call(extra=(), actions=None):
                return run([*args, *extra], input=actions, text=True, encoding="utf-8",
                           capture_output=True, check=True, timeout=10).stdout

            preview = call(["--list"])
            self.assertIn("[1/12] Counter-Strike 2", preview)
            self.assertIn("Отзывов в срезе Steam: 4 980 365", preview)
            self.assertIn("[3/12] Hollow Knight: Silksong", preview)
            self.assertFalse(path.exists())
            first = call(actions="1\n1\n0\n0\n")
            self.assertIn("[1/12] Counter-Strike 2", first)
            resumed = call(actions="1\n0\n0\n")
            self.assertIn("[2/12] PUBG", resumed)
            personal = call(actions="2\n570940\n814380\n\n1\n0\n0\n")
            self.assertIn("[1/12] Nioh 3", personal)
            self.assertIn("Общие теги профиля:", personal)
            profile = Profile(path)
            self.assertEqual(profile.saved, [730])
            self.assertEqual(profile.favorites, self.seeds)


if __name__ == "__main__":
    unittest.main()
