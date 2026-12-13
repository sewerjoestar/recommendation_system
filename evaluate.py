"""Экспериментальная проверка игровых рекомендаций."""
import argparse
import csv
import json
from math import log2
from pathlib import Path

from recommender import (FRESHNESS_BONUS, MIN_SIMILARITY, QUEUE_SIZE,
                         ROOT, SNAPSHOT, Recommender, load_catalog)

SCENARIOS = {
    "Соулслайки": [570940, 814380],
    "Соревновательные шутеры": [730, 2357570, 1172470, 2767030, 578080],
    "PAYDAY 2 и PUBG": [218620, 578080],
}


def hidden_test(path, games, out):
    profiles = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(profiles, dict) or not profiles:
        raise ValueError("Нужны непустые списки любимых игр.")
    queries = []
    for name, likes in profiles.items():
        if not isinstance(likes, list) or len(likes) < 3:
            raise ValueError(f"{name}: нужно минимум три любимые игры.")
        if any(type(k) is not int or k not in games for k in likes):
            raise ValueError(f"{name}: есть неизвестный AppID.")
        if len(likes) != len(set(likes)):
            raise ValueError(f"{name}: повтор AppID.")
        for target in likes:
            seeds = [k for k in likes if k != target]
            queries.append((name, target, seeds))

    results = {}
    with (out / "hidden_queries.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["profile", "feature", "target_appid", "seed_appids",
                         "rank", "queue_size", "dcg", "queue_appids"])
        for feature in ("tags", "genre"):
            model = Recommender(games, feature)
            hits = 0
            dcg = 0.0
            length = 0
            for name, target, seeds in queries:
                result = [rec.appid for rec in model.queue(
                    seeds, limit=QUEUE_SIZE, as_of=SNAPSHOT,
                    min_similarity=MIN_SIMILARITY, freshness_bonus=FRESHNESS_BONUS)]
                rank = result.index(target) + 1 if target in result else 0
                gain = 1 / log2(rank + 1) if rank else 0.0
                hits += int(rank > 0)
                dcg += gain
                length += len(result)
                writer.writerow([name, feature, target, ";".join(map(str, seeds)),
                                 rank if rank else "", len(result), f"{gain:.9f}",
                                 ";".join(map(str, result))])
            results[feature] = {
                "hits": hits, "hit_rate_at_12": hits / len(queries),
                "ndcg_at_12": dcg / len(queries),
                "mean_queue_size": length / len(queries),
            }

    return {"profiles": len(profiles), "queries": len(queries),
            "candidate_cutoff": SNAPSHOT.isoformat(),
            "limit": QUEUE_SIZE, "min_similarity": MIN_SIMILARITY,
            "freshness_bonus": FRESHNESS_BONUS,
            "held_out_per_query": 1, "results": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", type=Path, default=ROOT / "data/favorites.json",
                        help="JSON со списками любимых игр для проверки")
    parser.add_argument("--out", type=Path, default=ROOT / "results")
    args = parser.parse_args()
    if not args.profiles.is_file():
        parser.error(f"Нет файла со списками любимых игр: {args.profiles}")
    games = load_catalog()
    model = Recommender(games)
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "scenarios.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["scenario", "freshness_bonus", "position", "appid", "name", "release_date",
                         "similarity", "ranking_score", "closest_game", "matched_tags"])
        for name, seeds in SCENARIOS.items():
            for bonus in (0.0, FRESHNESS_BONUS):
                queue = model.queue(seeds, freshness_bonus=bonus)
                print(f"{name} | бонус {bonus:.0%} | {len(queue)}:", ", ".join(
                    games[r.appid].name for r in queue[:5]))
                for pos, r in enumerate(queue, 1):
                    g = games[r.appid]
                    writer.writerow([name, bonus, pos, g.appid, g.name, g.released,
                                     f"{r.similarity:.6f}", f"{r.score:.6f}", games[r.closest_id].name,
                                     ";".join(r.shared_tags)])
    result = hidden_test(args.profiles, games, args.out)
    raw = json.dumps(result, ensure_ascii=False, indent=2)
    (args.out / "hidden_test.json").write_text(raw + "\n", encoding="utf-8")
    print(raw)


if __name__ == "__main__":
    main()
