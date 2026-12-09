#!/bin/bash
# Hardware ray tracing test (VK_KHR_acceleration_structure + VK_KHR_ray_query) against a KosmicKrisp build.
#   run.sh <kosmickrisp icd json> [build dir]    (needs Homebrew glslang, spirv-tools, vulkan-loader, vulkan-headers)
# Exit 0 = pass, 77 = skipped (the driver does not expose ray tracing, or a tool is missing). The run is killed
# after 60 s.
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
ICD="$1"; OUT="${2:-${TMPDIR:-/tmp}/kk-rt-test}"
BREW="${HOMEBREW_PREFIX:-/opt/homebrew}"
for tool in glslangValidator spirv-val cc; do
    command -v "$tool" >/dev/null 2>&1 || { echo "SKIP: $tool not found"; exit 77; }
done
mkdir -p "$OUT"
for variant in "rt:" "rt.noopaque:-DNOOPAQUE" "rt.addr:-DADDR" "rt.noopaque.addr:-DNOOPAQUE -DADDR"; do
    name="${variant%%:*}"; defs="${variant#*:}"
    # shellcheck disable=SC2086
    glslangValidator --quiet -V --target-env vulkan1.3 $defs "$HERE/rt.comp" -o "$OUT/$name.spv"
    spirv-val --target-env vulkan1.3 "$OUT/$name.spv"
done
cc -O1 -Wall -I"$BREW/include" "$HERE/rt_test.c" -L"$BREW/lib" -lvulkan -lm -Wl,-rpath,"$BREW/lib" -o "$OUT/rt_test"
TIMEOUT="$(command -v gtimeout || command -v timeout || true)"
VK_DRIVER_FILES="$ICD" VK_ICD_FILENAMES="$ICD" ${TIMEOUT:+$TIMEOUT -s KILL 60} "$OUT/rt_test" "$OUT"
