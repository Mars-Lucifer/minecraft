#!/bin/bash
# Один раз прогружает карту через Chunky. После перезапуска продолжает с того же места.
size=${WORLD_SIZE:-10000}
state="/data/.pregen/${LEVEL}"
log=/data/logs/latest.log
mkdir -p "$state"

rcon() { rcon-cli --host mc --port 25575 --password "$RCON_PASSWORD" "$@" 2>/dev/null; }
wait_server() { until rcon list >/dev/null; do sleep 10; done; }

# generate <измерение> <радиус>
generate() {
  local world=$1 radius=$2 out
  local mark="$state/${world//[:\/]/_}.$radius.done"
  [ "$radius" -gt 0 ] || return 0
  [ -e "$mark" ] && { echo "$world: уже прогружен"; return 0; }
  while true; do
    wait_server
    out=$(rcon chunky continue "$world")
    if ! grep -qE 'continuing|already started' <<<"$out"; then
      rcon chunky quiet 60 >/dev/null
      out=$(rcon chunky start "$world" square 0 0 "$radius")
    fi
    echo "$out"
    if ! grep -qE 'continuing|already started|Task started' <<<"$out"; then
      echo "$world: Chunky не начал работу, повтор через минуту"
      sleep 60
      continue
    fi
    while sleep 30; do
      out=$(rcon chunky progress) || break          # сервер перезапускается
      if grep -q 'No tasks' <<<"$out"; then
        # Готово только если Chunky сам об этом написал, иначе продолжаем
        if grep -q "Task finished for $world" "$log"; then
          touch "$mark"
          echo "$world: готово"
          return 0
        fi
        break
      fi
      echo "$out"
    done
    sleep 10
  done
}

wait_server
rcon execute in minecraft:overworld run worldborder center 0 0
rcon execute in minecraft:overworld run worldborder set "$size"

# +160 блоков: игрок у границы видит чанки за ней, они тоже должны быть готовы
generate minecraft:overworld $((size / 2 + 160))
generate minecraft:the_nether "${PREGEN_NETHER_RADIUS:-1000}"
generate minecraft:the_end "${PREGEN_END_RADIUS:-1000}"
echo "Вся карта прогружена"
exec sleep infinity
