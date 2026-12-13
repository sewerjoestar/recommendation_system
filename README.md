# Персональная очередь компьютерных игр

Консольное приложение для формирования очереди рекомендаций игр из каталога Steam.

## Требования

- Python 3.10 или новее.
- Для запуска приложения дополнительные библиотеки не требуются.

## Запуск

В папке проекта выполните:

```sh
python main.py
```

## Проверка

```sh
python -m unittest discover -s tests -v
python evaluate.py
```

Списки любимых игр для эксперимента находятся в `data/favorites.json`. Проверка поочередно скрывает одну игру из каждого списка и сравнивает подбор по тегам и жанру. Результаты сохраняются в `results/hidden_test.json` и `results/hidden_queries.csv`. Дополнительные библиотеки не требуются.

## Источники данных

Каталог содержит 911 игр, отобранных из исходной выгрузки. Использованные источники:

- Waddah Ali, [Top 1000 Steam Games (2024–2026)](https://www.kaggle.com/datasets/waddahali/top-1000-steam-games-20242026), версия 1 от 16.03.2026, [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) (лицензия также распространяется на преобразованный каталог).
- [Публичная копия исходного CSV](https://github.com/hadeesasghar8-alt/Steam_Data_Analysis/blob/main/steam_games_2026.csv) — число отзывов.
- Donald Fountain, [Steam Dataset 2025](https://doi.org/10.5281/zenodo.17266923), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) — типы приложений.
- [Steam Store API](https://store.steampowered.com/api/appdetails?appids=1245620) — уточнение типов приложений.
