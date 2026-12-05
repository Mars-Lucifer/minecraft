# Сервер RPG-сборки (NeoForge 1.21.1) в Docker

Всё лежит в одной папке `minecraft`:

```
minecraft/
├─ docker-compose.yml   — сервер и бэкапы
├─ .env                 — пароль RCON, внутренние порты, ник админа
├─ nginx/minecraft.conf — конфиг для nginx, уже установленного на сервере
├─ mods/                — серверные моды (92 шт., клиентские убраны)
├─ data/                — мир, конфиги, логи (создаётся и наполняется сервером)
└─ backups/             — резервные копии мира (не больше 3)
```

## Как это устроено

- **mc** — сервер NeoForge 21.1.267 (образ `itzg/minecraft-server`). Слушает только `127.0.0.1:25566` (игра) и `127.0.0.1:24455/udp` (голосовой чат) — снаружи напрямую недоступен.
- **nginx сервера** (не в docker) — принимает игроков на `25565/tcp` и `24454/udp` и проксирует их на эти локальные порты.

```
Игрок → IP:25565 → nginx → 127.0.0.1:25566 → контейнер mc
Голос → IP:24454/udp → nginx → 127.0.0.1:24455 → контейнер mc
```
- **backup** — каждые 6 часов делает `tar.gz` всей папки `data` (мир + конфиги), предварительно отключая запись мира через RCON (`save-off` → `save-all` → архив → `save-on`). Хранит только **3 последние** копии, старые удаляются автоматически.

Память: куча Java до 4 ГБ, лимит контейнера 5 ГБ. Флаги Aikar, дальность прорисовки 8, симуляции 6.

## Требования к серверу

- Linux с Docker и Docker Compose v2 (`docker compose version`).
- nginx с модулем stream (см. ниже).
- Минимум 6 ГБ ОЗУ на машине (5 ГБ сервер + система), 2+ ядра.
- Открытые порты в файрволе: `25565/tcp` и `24454/udp`. Порты 25566 и 24455 открывать не нужно.

## Запуск

1. Скопировать папку `minecraft` на сервер (например, в `/opt/minecraft`).
2. При желании поменять пароль в `.env` (`RCON_PASSWORD`).
3. Запустить:

```bash
cd /opt/minecraft
docker compose up -d
docker compose logs -f mc     # первый запуск 3–6 минут: скачивание NeoForge и генерация мира
```

Когда в логе появится `Done (...)! For help, type "help"` — сервер готов. Проверить локально: `nc -zv 127.0.0.1 25566`.

## Настройка nginx на сервере

Minecraft работает по TCP, а не HTTP, поэтому нужен модуль **stream** и блок `stream { }` — обычный `server { }` в `sites-enabled` (он внутри `http { }`) не подойдёт.

1. Проверить, что модуль stream есть:

```bash
nginx -V 2>&1 | grep -o with-stream
ls /etc/nginx/modules-enabled/ | grep stream
```

Если ничего не нашлось (Ubuntu/Debian): `sudo apt install libnginx-mod-stream`.

2. Положить конфиг:

```bash
sudo mkdir -p /etc/nginx/streams
sudo cp nginx/minecraft.conf /etc/nginx/streams/minecraft.conf
```

3. В конец `/etc/nginx/nginx.conf` (на верхнем уровне, вне `http { }`) добавить один раз:

```nginx
stream {
    include /etc/nginx/streams/*.conf;
}
```

4. Проверить и применить:

```bash
sudo nginx -t && sudo systemctl reload nginx
```

5. Открыть порты в файрволе, например `sudo ufw allow 25565/tcp && sudo ufw allow 24454/udp`.

Игроки заходят по адресу `IP_СЕРВЕРА:25565` (или просто `IP_СЕРВЕРА` — 25565 порт по умолчанию). Можно привязать домен A-записью и заходить по `mc.домен.ru`.

## Первый запуск: оператор и белый список

Сервер в пиратском режиме (`ONLINE_MODE=false`), поэтому операторов не задаём в настройках — образ пытается найти ник у Mojang и выдаёт ошибку `Could not resolve user from Playerdb`. Выдать один раз из консоли (сохраняется в `data/ops.json`):

```bash
docker exec mc rcon-cli "op MarsLucifer"
docker exec mc rcon-cli "whitelist add MarsLucifer"
docker exec mc rcon-cli "whitelist add myaakishhh"
docker exec mc rcon-cli "whitelist on"
```

Ники вводить ровно так, как в TLauncher (регистр важен).

## Управление

```bash
docker compose ps                      # статус
docker compose restart mc              # перезапуск сервера
docker compose down                    # остановить всё
docker exec -i mc rcon-cli             # консоль сервера (выход — Ctrl+C)
docker exec mc rcon-cli "rpg show MarsLucifer"   # одна команда
```

Выдать профиль из рулетки: `docker exec mc rcon-cli "rpg set <ник> <код>"` (или в игре от оператора).

## Бэкапы

- Лежат в `backups/` как `world-ГГГГММДД-ЧЧММСС.tgz`.
- Сделать копию прямо сейчас: `docker exec mc-backup backup now`
- Восстановить:

```bash
docker compose stop mc
mv data data.old
mkdir data && tar -xzf backups/world-XXXX.tgz -C data
docker compose start mc
```

## Обновление модов

Положить новые `.jar` в `mods/` (старые версии удалить) и выполнить `docker compose restart mc` — сервер сам синхронизирует папку.
Если добавляется мод, который нужен только клиенту (шейдеры, анимации, камера, звуки, подсказки), на сервер его класть не нужно.

## Перенос существующего мира

Скопировать папку мира из `saves/<мир>` клиента в `data/world` (до первого запуска или после `docker compose stop mc`).

## Важно

- `ONLINE_MODE=false` — заходить можно с TLauncher, но любой может зайти под любым ником. Рекомендуется включить белый список: в консоли `whitelist add <ник>` для каждого, затем `whitelist on`.
- Через nginx сервер видит IP всех игроков как IP nginx — баны по IP работать не будут (баны по нику работают).
- `ALLOW_FLIGHT=true` обязателен: иначе Фею и двойной прыжок кикает за «полёт».
