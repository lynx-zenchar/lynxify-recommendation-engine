#!/usr/bin/env bash
# Exercise the real Kotlin transport against the API's disposable loopback fixture.
set -euo pipefail
cd "$(dirname "$0")/../.."
testdir="$PWD/tests/android"
android=${1:-"$HOME/documents/programming/Kotlin/dev2"}
fixture=$(docker run --rm -d --cpus=1 --memory=512m --network=host --entrypoint python \
  lynxify-m1-api -c '
import sys, time
sys.path.insert(0, "/engine/tests/api")
from test_http import Access
case = Access()
try:
    case.setUp()
    case.visible["alice"] = case.visible["bob"] = ["a", "b", "c"]
    print(case.port, flush=True)
    time.sleep(150)
finally:
    case.doCleanups()
')
trap 'docker stop -t 1 "$fixture" >/dev/null || true' EXIT
for i in {1..50}; do
    port=$(docker logs "$fixture" | head -1)
    if [[ "$port" =~ ^[0-9]+$ ]]; then break; fi
    sleep 0.2
done
[[ "$port" =~ ^[0-9]+$ ]]
export LYNX_FIXTURE_PORT="$port"
cd "$android"
./gradlew --offline --max-workers=2 -Pkotlin.compiler.execution.strategy=in-process \
  -I "$testdir/fixture.gradle" :app:testDebugUnitTest --tests music.grove.LiveEngineTest
