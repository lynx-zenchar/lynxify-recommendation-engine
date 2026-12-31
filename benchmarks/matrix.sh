#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
name=lynxify-m1-emulator
if [[ ${1:-} != --emulator-only ]]; then
    python3 benchmarks/development.py bare
fi
docker run --rm -d --name "$name" --device /dev/kvm --shm-size=1g \
    -e EMULATOR_DEVICE="Samsung Galaxy S10" \
    -e EMULATOR_ADDITIONAL_ARGS="-no-snapshot -memory 2048 -cores 2" \
    budtmo/docker-android:emulator_14.0
trap 'docker stop "$name"' EXIT
for attempt in {1..90}; do
    if docker exec "$name" adb -e shell getprop sys.boot_completed 2>/dev/null | grep -q 1; then
        docker exec "$name" adb -e shell "wm size 720x1520; wm density 300"
        sleep 15
        python3 benchmarks/development.py emulator
        exit 0
    fi
    sleep 2
done
echo "Android did not boot" >&2
exit 1
