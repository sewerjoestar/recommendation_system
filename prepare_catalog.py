"""Подготовка игрового каталога из исходного CSV."""
import argparse
import csv
from datetime import date
import hashlib
import io
from pathlib import Path
from urllib.request import urlopen
import zipfile

ROOT = Path(__file__).resolve().parent
SOURCE = (
    "https://www.kaggle.com/api/v1/datasets/download/"
    "waddahali/top-1000-steam-games-20242026?datasetVersionNumber=1"
)
SNAPSHOT = date(2026, 3, 16)  # Дата среза каталога.
FIELDS = ("appid", "name", "release_date", "genre", "tags", "review_count")
SOURCE_SHA256 = "999cfa4aeb46c1101085d1d8d81910dcfb47c5aa32bc067f4500fcad23ca7faa"


def prepare(data: bytes, out: Path, types_path: Path) -> tuple[int, int]:
    with types_path.open(encoding="utf-8", newline="") as file:
        types = {int(r["appid"]): r["type"] for r in csv.DictReader(file)}
    with zipfile.ZipFile(io.BytesIO(data)) as archive, archive.open("steam_games_2026.csv") as file:
        source = list(csv.DictReader(io.TextIOWrapper(file, encoding="utf-8-sig")))
    games = {}
    for row in source:
        try:
            released = date.fromisoformat(row["Release_Date"])
            appid = int(row["AppID"])
        except ValueError:
            continue
        tags = list(dict.fromkeys(tag.strip() for tag in row["All_Tags"].split(";") if tag.strip()))
        if types.get(appid) != "game" or not tags or not row["Name"].strip() or released > SNAPSHOT:
            continue
        if appid in games:
            raise ValueError(f"Повтор AppID: {appid}")
        review_count = int(row["Total_Reviews"] or 0)
        games[appid] = (
            appid, row["Name"], released.isoformat(), row["Primary_Genre"],
            ";".join(tags), review_count,
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(FIELDS)
        writer.writerows(games[k] for k in sorted(games))
    return len(source), len(games)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Путь к скачанному ZIP вместо загрузки")
    parser.add_argument("--out", type=Path, default=ROOT / "data/catalog.csv")
    parser.add_argument("--types", type=Path, default=ROOT / "data/app_types.csv")
    args = parser.parse_args()
    if args.archive:
        data = args.archive.read_bytes()
    else:
        with urlopen(SOURCE, timeout=30) as response:
            data = response.read(10 * 1024 * 1024 + 1)
        if len(data) > 10 * 1024 * 1024:
            parser.exit(1, "Размер исходного архива неожиданно изменился.\n")
    if hashlib.sha256(data).hexdigest() != SOURCE_SHA256:
        parser.exit(1, "SHA-256 не совпадает с проверенным исходным архивом.\n")
    original, kept = prepare(data, args.out, args.types)
    print(f"Исходных записей: {original}; подготовлено игр: {kept}.")
    print("SHA-256 исходного ZIP:", hashlib.sha256(data).hexdigest())
