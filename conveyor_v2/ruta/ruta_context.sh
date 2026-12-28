#!/usr/bin/env bash
# Сжатие контекста проекта через RUTA (https://ruta-dev.space/) для экономии токенов агентов.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$ROOT/conveyor_v2/ruta/context_map.txt"

echo "Генерация сжатой карты кода через ruta-dev..."
npx -y ruta-dev map "$ROOT/conveyor_v2" > "$OUT" 2>/dev/null || {
  echo "Подсказка: убедитесь, что доступен npm/npx (Node 20+) для запуска ruta-dev." >&2
  exit 1
}
echo "Готово: $OUT ($(wc -c < "$OUT") байт)"
