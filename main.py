"""Персональная очередь игр. Запуск: python main.py."""
import argparse
from pathlib import Path

from queue_profile import Profile
from recommender import ROOT, Recommender, load_catalog


def choose_games(model):
    chosen = []
    print("\nВведи название игры для поиска, затем её числовой ID.")
    print("Когда закончишь, нажми Enter на пустой строке.")
    while True:
        query = input("Игра: ").strip()
        if not query:
            return chosen
        if query.isdecimal() and int(query) in model.games:
            key = int(query)
            if key not in chosen:
                chosen.append(key)
                print("Добавлено:", model.games[key].name)
        else:
            print_matches(model, query)


def print_matches(model, query):
    results = model.search(query)
    for g in results:
        print(f"{g.appid:>8}  {g.name}")
    if not results:
        print("В этом каталоге ничего не найдено.")


def print_card(model, recommendation, position, length, url=True):
    g = model.games[recommendation.appid]
    print(f"\n[{position}/{length}] {g.name} — {g.released.strftime('%d.%m.%Y')}")
    if recommendation.closest_id is None:
        print("  Стартовая подборка по популярности с учётом свежести.")
        if g.review_count > 0:
            print(f"  Отзывов в срезе Steam: {g.review_count:,}".replace(",", " "))
    else:
        print("  Ближе всего к:", model.games[recommendation.closest_id].name)
        print("  Общие теги профиля:", ", ".join(recommendation.shared_tags))
    if url:
        print(f"  Steam: https://store.steampowered.com/app/{g.appid}/")


def browse_queue(model, profile):
    if profile.current is None:
        items = model.queue(profile.favorites, profile.excluded)
        if not items:
            if profile.favorites:
                print("Непросмотренных подходящих игр не осталось. Можно изменить любимые игры.")
            else:
                print("В каталоге нет подходящих непросмотренных игр с данными об отзывах.")
            return
        profile.start(rec.appid for rec in items)
    queue = profile.data["queue"]
    while profile.current is not None:
        rec = model.explain(profile.current, profile.favorites)
        print_card(model, rec, queue["position"] + 1, len(queue["items"]))
        while True:
            command = input("[1] Интересно  [2] Игнорировать  [Enter] Далее  [0] Пауза: ").strip()
            if command == "0":
                print("Позиция сохранена.")
                return
            if command in ("1", "2", ""):
                profile.react({"1": "interested", "2": "ignore", "": "skip"}[command])
                break
            print("Выбери 1, 2, Enter или 0.")
    print("\nОчередь закончилась. Сохранённые игры доступны в меню.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data/catalog.csv")
    parser.add_argument("--profile", type=Path, default=ROOT / "profile.json")
    parser.add_argument("--search", help="Поиск игр без изменения профиля")
    parser.add_argument("--games", type=int, nargs="+", help="ID любимых игр")
    parser.add_argument("--list", action="store_true", help="Предпросмотр новой очереди без записи")
    args = parser.parse_args()
    try:
        model = Recommender(load_catalog(args.data))
        if args.search is not None:
            print_matches(model, args.search)
            return
        profile = Profile(args.profile)
        seeds = list(dict.fromkeys(args.games)) if args.games else profile.favorites
        if any(g not in model.games for g in seeds):
            raise ValueError("Один из ID отсутствует в каталоге. Найди игру через --search.")
        if args.list:
            recs = model.queue(seeds, profile.excluded)
            if not seeds:
                print("Популярные игры по числу отзывов с учётом свежести")
            print(f"Найдено: {len(recs)}. Предпросмотр — действия не записываются.")
            for i, rec in enumerate(recs, 1):
                print_card(model, rec, i, len(recs), url=False)
            return
        profile.configure(seeds)
        if args.games:
            browse_queue(model, profile)
            return
        print("Персональная очередь Steam-игр")
        while True:
            print(f"\nЛюбимых игр: {len(profile.favorites)}.")
            queue_label = "Очередь" if profile.favorites else "Популярные игры"
            print(f"[1] {queue_label}  [2] Любимые игры  [3] Сохранённое  [0] Выход")
            command = input("> ").strip()
            if command == "0":
                return
            if command == "1":
                browse_queue(model, profile)
            elif command == "2":
                chosen = choose_games(model)
                if chosen:
                    profile.configure(chosen)
            elif command == "3":
                for key in dict.fromkeys(profile.saved):
                    g = model.games.get(key)
                    print(f"{g.name if g else key}: https://store.steampowered.com/app/{key}/")
                if not profile.saved:
                    print("Сохранённых игр пока нет.")
    except (EOFError, KeyboardInterrupt):
        print("\nВыход. Подтверждённые действия сохранены.")
    except (OSError, ValueError, KeyError, TypeError) as err:
        parser.exit(1, f"Ошибка: {err}\n")


if __name__ == "__main__":
    main()
