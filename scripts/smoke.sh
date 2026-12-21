#!/usr/bin/env bash
# İmajı geçici bir konteynerde çalıştırıp temel uçları yoklar.
set -euo pipefail
image="$1"
port="${2:-18000}"
name="perde-smoke-$$"
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
docker run -d --name "$name" -p "$port:8000" "$image" >/dev/null
for _ in $(seq 1 30); do
  curl -fsS "http://127.0.0.1:$port/readyz" >/dev/null 2>&1 && break
  sleep 1
done
curl -fsS "http://127.0.0.1:$port/readyz"; echo
curl -fsS "http://127.0.0.1:$port/healthz"; echo
curl -fsS "http://127.0.0.1:$port/" | grep -q "Gösterim programı"
curl -fsS "http://127.0.0.1:$port/metrics" | grep -q perde_films
[ "$(docker exec "$name" id -u)" = "10001" ]
echo "Duman testi geçti"
