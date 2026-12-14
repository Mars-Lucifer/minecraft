# Сервер The Age of Ashes (NeoForge 1.21.1) в Docker

Всё лежит в одной папке `minecraft`:

```
minecraft/
├─ modpack/             — ВСЯ сборка: сюда кладутся моды, и клиентские тоже
│  ├─ mods/  resourcepacks/  shaderpacks/  kubejs/  config/ ...
├─ deploy.sh            — применить изменения сборки
├─ docker-compose.yml   — сервер, генерация карты и бэкапы
├─ .env                 — пароль RCON, порты, сид и размер мира
├─ rules/               — исключения для отбора серверных модов
├─ server-config/       — настройки модов, которые нужны только серверу
├─ scripts/             — подготовка сборки и генерация карты
├─ nginx/minecraft.conf — конфиг для nginx, уже установленного на сервере
├─ data/                — мир, конфиги, логи (создаётся сервером)
└─ backups/             — резервные копии мира (не больше 3)
```

## Как это устроено

- **prepare** — перед запуском сервера берёт `modpack/`, отбирает серверные моды и готовит полную сборку для раздачи игрокам. Отработал и завершился.
- **mc** — сервер NeoForge 21.1.267 (образ `itzg/minecraft-server`). Слушает только `127.0.0.1:25566` (игра) и `127.0.0.1:24455/udp` (голосовой чат) — снаружи напрямую недоступен.
- **nginx сервера** (не в docker) — принимает игроков на `25565/tcp` и `24454/udp` и проксирует их на эти локальные порты.

```
Игрок → IP:25565 → nginx → 127.0.0.1:25566 → контейнер mc
Голос → IP:24454/udp → nginx → 127.0.0.1:24455 → контейнер mc
```
- **pregen** — один раз прогружает всю карту и ставит границу мира.
- **backup** — каждые 6 часов делает `tar.gz` всей папки `data` (мир + конфиги), предварительно отключая запись мира через RCON (`save-off` → `save-all` → архив → `save-on`). Хранит только **3 последние** копии, старые удаляются автоматически.

Память: куча Java до 4,5 ГБ, лимит контейнера 6 ГБ. Флаги Aikar, дальность прорисовки 8, симуляции 6.

## Требования к серверу

- Linux с Docker и Docker Compose v2 (`docker compose version`).
- nginx с модулем stream (см. ниже).
- 6 ГБ ОЗУ и 4 ядра. Если на машине ровно 6 ГБ, включите swap 2–4 ГБ: контейнеру разрешено занять почти всю память.
- Около 25 ГБ свободного места: сборка, карта и три её копии.
- Открытые порты в файрволе: `25565/tcp` и `24454/udp`. Порты 25566 и 24455 открывать не нужно.

## Запуск

1. Скопировать папку `minecraft` на сервер (например, в `/opt/minecraft`).
2. Создать `.env` из `.env.example`: пароль `RCON_PASSWORD` и сид `WORLD_SEED`. Сид нужно задать **до** первого запуска.
3. Запустить:

```bash
cd /opt/minecraft
docker compose up -d
docker compose logs -f mc     # первый запуск 5–15 минут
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

## Карта

В `.env`: `WORLD_SEED` (сид), `WORLD_SIZE` (сторона карты, 10000 = от -5000 до 5000), `WORLD_NAME` (имя мира).

После первого запуска карта прогружается сама. Это несколько часов, возможно до суток; на это время лучше не играть. Перезапуски не страшны, генерация продолжится с того же места.

```bash
docker compose logs -f pregen          # ход генерации
docker exec mc rcon-cli "chunky pause" # приостановить (скрипт сам продолжит)
docker compose stop pregen             # чтобы не продолжал: сначала это, потом pause
```

Новый мир: поменять `WORLD_NAME` и `WORLD_SEED`, затем `bash deploy.sh`. Старый мир остаётся в `data/<имя>`. Прежний мир сервера лежит в `data/world`.

Незер и Энд прогружаются в радиусе 1000 блоков (`PREGEN_NETHER_RADIUS`, `PREGEN_END_RADIUS`), границы там нет.

## Управление

```bash
docker compose ps                      # статус
docker compose restart mc              # перезапуск сервера
docker compose down                    # остановить всё
docker exec -i mc rcon-cli             # консоль сервера (выход — Ctrl+C)
docker exec mc rcon-cli "list"         # одна команда
```

## Бэкапы

- Лежат в `backups/` как `world-ГГГГММДД-ЧЧММСС.tgz`.
- Сделать копию прямо сейчас: `docker exec mc-backup backup now`
- Восстановить:

```bash
docker compose down
mv data data.old
mkdir data && tar -xzf backups/world-XXXX.tgz -C data
bash deploy.sh
```

## Обновление сборки

1. Положить новые `.jar` в `modpack/mods/`, старые версии удалить. Клиентские моды кладутся туда же. Ресурспаки и шейдеры — в соседние папки.
2. Выполнить `bash deploy.sh`. Если сборка обновляется через git: `bash deploy.sh --pull`.

Обычный `docker compose restart mc` изменения в `modpack/` **не** подхватит.

Выберите один способ: либо git, либо загрузка файлов прямо на сервер. Если смешивать, git на сервере начнёт ругаться на изменённые файлы.

Клиентские моды определяются сами: по списку `rules/client-only.txt`, по метке внутри мода и по данным Modrinth. Если сервер после обновления падает из-за нового клиентского мода, допишите его modId в `rules/client-only.txt`. Если серверный мод ошибочно пропущен — в `rules/server-too.txt`.

## Игрокам: один раз

1. Чистая сборка Minecraft 1.21.1 с **NeoForge 21.1.267**.
2. В папку `mods` положить только [AutoModpack 4.0.7](https://modrinth.com/mod/automodpack/version/QpFRQTSU).
3. Зайти на сервер, подтвердить отпечаток, дождаться загрузки и перезапустить игру.

Дальше сборка обновляется сама. Отпечаток для сверки: `docker exec mc rcon-cli "automodpack host fingerprint"`.
Ресурспаки скачиваются, но включить их в настройках нужно самому. Свои настройки игры и конфиги модов у игроков не затираются.

## Перенос существующего мира

Скопировать папку мира из `saves/<мир>` клиента в `data/<WORLD_NAME>` (до первого запуска или после `docker compose stop mc`).

## Важно

- `ONLINE_MODE=false` — заходить можно с TLauncher, но любой может зайти под любым ником. Рекомендуется включить белый список: в консоли `whitelist add <ник>` для каждого, затем `whitelist on`.
- Через nginx сервер видит IP всех игроков как IP nginx — баны по IP работать не будут (баны по нику работают).
- `ALLOW_FLIGHT=true` обязателен: иначе игроков на летающих кораблях Create Aeronautics кикает за «полёт».
