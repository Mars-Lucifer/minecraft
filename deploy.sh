#!/bin/bash
# Применить изменения в modpack/. С ключом --pull сначала забрать обновления из git.
set -e
cd "$(dirname "$0")"
[ "$1" = "--pull" ] && git pull --ff-only
# Сначала проверка сборки: при ошибке сервер продолжит работать как был
docker compose run --rm prepare
docker compose stop pregen mc
docker compose up -d
docker compose logs -f --tail 20 mc
