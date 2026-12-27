#!/bin/sh
# Gateway routing check (#137): runs deploy/nginx.conf in nginx:alpine with a stub upstream and
# asserts that internal endpoints are blocked while public routes still reach Django.
# Usage: scripts/ci/gateway_check.sh   (needs docker; exits non-zero on any mismatch)
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
NET=dfgw-check-net
TMP=$(mktemp -d); trap 'docker rm -f dfgw-check dfgw-up >/dev/null 2>&1; docker network rm "$NET" >/dev/null 2>&1; rm -rf "$TMP"' EXIT
 docker network create "$NET" >/dev/null 2>&1 || true
# Stub "backend": answers 200 on everything, so 404 can only come from the gateway itself.
printf 'server { listen 8000; location / { return 200 "django\\n"; } }\n' > "$TMP/up.conf"
docker run -d --name dfgw-up --network "$NET" --network-alias backend -v "$TMP/up.conf:/etc/nginx/conf.d/default.conf:ro" nginx:1.27-alpine >/dev/null
docker run -d --name dfgw-check --network "$NET" -v "$ROOT/deploy/nginx.conf:/etc/nginx/conf.d/default.conf:ro" nginx:1.27-alpine >/dev/null
sleep 2
fail=0
check() {  # check <path> <expected-code>
  code=$(docker exec dfgw-check wget -S -q -O /dev/null "http://127.0.0.1:8080$1" 2>&1 | awk '/HTTP\//{print $2; exit}')
  [ -n "$code" ] || code=000
  if [ "$code" = "$2" ]; then echo "ok   $2 $1"; else echo "FAIL $1: got $code, want $2"; fail=1; fi
}
check "/api/internal/search-usage/" 404
check "/api/internal/market-prices/?category=bikes" 404
check "/api/internal/" 404
check "/api/listings/" 200
check "/api/health/" 200
check "/gateway-health" 200
exit $fail
