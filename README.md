# Pokemon TG Bot

Telegram-бот на Python для игроков в Pokemon третьего поколения.

## Возможности

- изменение пола персонажа в .sav файле (Pokemon Emerald)
- изменение количества денег в .sav файле (Pokemon Emerald)
- поиск места поимки покемона (данные Serebii)
- поиск способов получения предмета (данные Bulbapedia)

## Запуск

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export BOT_TOKEN="токен от BotFather"
python pokemon.py
```

Перед изменением сохранения сделайте его резервную копию.
