#!/usr/bin/env bash
# Black Diamond — build + serve (bitta buyruqda)
set -e
cd "$(dirname "$0")"

if [ ! -d web/node_modules ]; then
  echo "→ Frontend paketlari o'rnatilmoqda..."
  (cd web && npm install --no-audit --no-fund)
fi

echo "→ Frontend build qilinmoqda..."
(cd web && npm run build)

echo "→ Server ishga tushmoqda: http://localhost:${PORT:-8000}  (/mijoz · /yuk · /admin)"
cd api
exec python3 -m uvicorn main:app --host 0.0.0.0 --port "${PORT:-8000}"
