"""Ранжирование игр по тегам и числу отзывов."""
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from math import log, log1p, sqrt
from pathlib import Path

from prepare_catalog import SNAPSHOT

ROOT = Path(__file__).resolve().parent
QUEUE_SIZE = 12
MIN_SIMILARITY = 0.30
FRESHNESS_BONUS = 0.05
STARTUP_FRESHNESS_BONUS = 0.15
FRESHNESS_DAYS = 730


@dataclass(frozen=True)
class Game:
    appid: int
    name: str
    released: date
    genre: str
    tags: tuple[str, ...]
    review_count: int = 0


@dataclass(frozen=True)
class Recommendation:
    appid: int
    similarity: float | None = None
    score: float | None = None
    shared_tags: tuple[str, ...] = ()
    closest_id: int | None = None


def load_catalog(path: Path = ROOT / "data/catalog.csv") -> dict[int, Game]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        games = [
            Game(
                int(r["appid"]), r["name"], date.fromisoformat(r["release_date"]), r["genre"],
                tuple(dict.fromkeys(tag.strip() for tag in r["tags"].split(";") if tag.strip())),
                int(r.get("review_count") or 0),
            )
            for r in csv.DictReader(file)
        ]
    if not games or len({g.appid for g in games}) != len(games):
        raise ValueError("Каталог пуст или содержит повторяющиеся ID.")
    return {g.appid: g for g in games}


def unit(vector: dict[str, float]) -> dict[str, float]:
    length = sqrt(sum(value * value for value in vector.values()))
    return {key: value / length for key, value in vector.items()} if length else {}


def dot(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(value * b.get(key, 0.0) for key, value in a.items())


def freshness_multiplier(released, as_of, bonus):
    age = max(0, (as_of - released).days)
    return 1 + bonus * max(0.0, 1 - age / FRESHNESS_DAYS)


class Recommender:
    def __init__(self, games: dict[int, Game], feature: str = "tags"):
        if feature not in ("tags", "genre"):
            raise ValueError("Неизвестный набор признаков.")
        self.games = games
        labels = {
            appid: tuple(dict.fromkeys(t.casefold() for t in (g.tags if feature == "tags" else (g.genre,)) if t))
            for appid, g in games.items()
        }
        counts = Counter(t for row in labels.values() for t in row)
        self.tag_names = {tag.casefold(): tag for g in games.values() for tag in (*g.tags, g.genre) if tag}
        self.vectors = {
            appid: unit({
                t: min(3.0, 1 + log((1 + len(games)) / (1 + counts[t]))) *
                   (1 - 0.35 * i / max(1, len(row) - 1))
                for i, t in enumerate(row)
            })
            for appid, row in labels.items()
        }

    def search(self, text: str) -> list[Game]:
        text = text.strip().casefold()
        if text.isdecimal() and int(text) in self.games:
            return [self.games[int(text)]]
        return [g for g in self.games.values() if text and text in g.name.casefold()][:12]

    def queue(self, seeds, excluded=(), limit=QUEUE_SIZE, as_of=SNAPSHOT,
              min_similarity=MIN_SIMILARITY, *, freshness_bonus=None) -> list[Recommendation]:
        seeds = tuple(dict.fromkeys(seeds))
        if any(k not in self.games for k in seeds):
            raise ValueError("Все любимые игры должны присутствовать в каталоге.")
        if limit < 1 or not 0 <= min_similarity <= 1:
            raise ValueError("Некорректные параметры очереди.")
        if freshness_bonus is None:
            freshness_bonus = FRESHNESS_BONUS if seeds else STARTUP_FRESHNESS_BONUS
        blocked = set(seeds) | set(excluded)
        candidates = [
            game for game in self.games.values()
            if game.appid not in blocked and game.released <= as_of
        ]
        if not seeds:
            ranked = sorted(
                (game for game in candidates if game.review_count > 0),
                key=lambda game: (
                    -log1p(game.review_count) * freshness_multiplier(game.released, as_of, freshness_bonus),
                    -game.review_count,
                    game.appid,
                ),
            )
            return [Recommendation(game.appid) for game in ranked[:limit]]

        profile = defaultdict(float)
        for k in seeds:
            for tag, weight in self.vectors[k].items():
                profile[tag] += weight
        profile = unit(profile)
        items = []
        for game in candidates:
            vector = self.vectors[game.appid]
            sim = dot(profile, vector)
            if sim <= 0 or sim < min_similarity:
                continue
            score = sim * freshness_multiplier(game.released, as_of, freshness_bonus)
            items.append((score, sim, game.appid))
        items.sort(key=lambda item: (-item[0], -item[1], item[2]))
        return [self.explain(k, seeds, profile, sim, score) for score, sim, k in items[:limit]]

    def explain(self, appid, seeds, profile=None, sim=0.0, score=0.0) -> Recommendation:
        if not seeds:
            return Recommendation(appid)
        vector = self.vectors[appid]
        if profile is None:
            combined = defaultdict(float)
            for k in seeds:
                for tag, weight in self.vectors[k].items():
                    combined[tag] += weight
            profile = unit(combined)
            sim = dot(profile, vector)
            score = sim * freshness_multiplier(self.games[appid].released, SNAPSHOT, FRESHNESS_BONUS)
        common = sorted(vector.keys() & profile.keys(), key=lambda t: (-vector[t] * profile[t], t))
        closest = max(seeds, key=lambda k: dot(vector, self.vectors[k]))
        return Recommendation(appid, sim, score, tuple(self.tag_names[t] for t in common[:5]), closest)
