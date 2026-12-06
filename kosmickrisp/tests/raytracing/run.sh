#!/bin/bash
# Hardware ray tracing test (VK_KHR_acceleration_structure + VK_KHR_ray_query) against a KosmicKrisp build.
#   run.sh <kosmickrisp icd json> [build dir]    (needs Homebrew glslang, vulkan-loader, vulkan-headers)
# Exit 0 = pass, 77 = the driver does not expose ray tracing. The run is killed after 60 s.
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
ICD="$1"; OUT="${2:-${TMPDIR:-/tmp}/kk-rt-test}"
BREW="${HOMEBREW_PREFIX:-/opt/homebrew}"
mkdir -p "$OUT"
glslangValidator --quiet -V --target-env vulkan1.3 "$HERE/rt.comp" -o "$OUT/rt.spv"
glslangValidator --quiet -V --target-env vulkan1.3 -DNOOPAQUE "$HERE/rt.comp" -o "$OUT/rt.noopaque.spv"
spirv-val --target-env vulkan1.3 "$OUT/rt.spv"
spirv-val --target-env vulkan1.3 "$OUT/rt.noopaque.spv"
cc -O1 -Wall -I"$BREW/include" "$HERE/rt_test.c" -L"$BREW/lib" -lvulkan -Wl,-rpath,"$BREW/lib" -o "$OUT/rt_test"
TIMEOUT="$(command -v gtimeout || command -v timeout || true)"
VK_DRIVER_FILES="$ICD" VK_ICD_FILENAMES="$ICD" ${TIMEOUT:+$TIMEOUT -s KILL 60} "$OUT/rt_test" "$OUT"
