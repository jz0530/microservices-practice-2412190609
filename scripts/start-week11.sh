#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONIOENCODING=utf-8
PYTHON="${PYTHON:-python}"
MVN="${MVN:-mvn}"
mode="${1:-dev}"
case "$mode" in
  dev)
    export APP_ENV=dev
    export GATEWAY_URL=http://127.0.0.1:8080
    export NACOS_CONSOLE_URL=http://127.0.0.1:18080
    export NACOS_AUTH_URL=http://127.0.0.1:8848
    export GATEWAY_PORT=8080 NACOS_CONSOLE_PORT=18080 NACOS_HTTP_PORT=8848 NACOS_GRPC_PORT=9848
    compose=(docker compose -p cyy-trade-week07 -f compose.yaml)
    ;;
  test)
    export APP_ENV=test
    export GATEWAY_URL=http://127.0.0.1:8088
    export NACOS_CONSOLE_URL=http://127.0.0.1:18090
    export NACOS_AUTH_URL=http://127.0.0.1:8858
    compose=(docker compose -p cyy-trade-test -f compose.yaml -f compose.test.yaml)
    ;;
  *) echo 'Usage: bash scripts/start-week11.sh dev|test' >&2; exit 1;;
esac
"$PYTHON" scripts/init-week09-env.py
"${compose[@]}" up -d nacos user-mysql product-mysql order-mysql
ready=0
for attempt in $(seq 1 60); do
  if "$PYTHON" -c 'import os,urllib.request; urllib.request.urlopen(os.environ["NACOS_CONSOLE_URL"],timeout=3)' 2>/dev/null; then ready=1; break; fi
  sleep 2
done
if [ "$ready" != 1 ]; then echo 'Nacos console not ready' >&2; exit 1; fi
"$PYTHON" scripts/nacos_config.py --initialize --environment "$mode"
# Seed the other environment for isolation checks; existing documents are never overwritten by default.
other=test; if [ "$mode" = test ]; then other=dev; fi
"$PYTHON" scripts/nacos_config.py --environment "$other"
if [ "${SKIP_BUILD:-0}" != 1 ]; then
  for service in gateway-service user-service product-service order-service notification-service; do
    "$MVN" -B -ntp -f "services/$service/pom.xml" package
  done
  "${compose[@]}" build gateway-service user-service product-service order-service notification-service
fi
"${compose[@]}" up -d user-service product-service order-service gateway-service notification-service
ready=0
for attempt in $(seq 1 90); do
  if "$PYTHON" scripts/wait-auth-ready.py; then ready=1; break; fi
  sleep 2
done
if [ "$ready" != 1 ]; then echo 'Login not ready; check service logs' >&2; exit 1; fi
"${compose[@]}" up -d user-service-2
echo "Started $mode at $GATEWAY_URL. Wait for instance 2, then run message-test.sh (MESSAGE_TEST_ENV=test for test)."
