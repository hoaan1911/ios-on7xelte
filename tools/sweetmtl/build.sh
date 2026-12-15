#!/bin/bash
# Builds the SweetMTL Metal driver bundle for the J7 Prime (SM-G610F, Mali-T830) from the vendored
# Viva Metal sources (see NOTICE.md): Mesa 26.2 Panfrost (Midgard) for iOS 16 arm64, the vmg back-end,
# the Metal plug-in classes, the J7 vgpu back-end (vgpu/vgpu_j7.c) and this port's DRM layer
# (tools/sweetgl-mali/sweet_drm_mali.c).  Output: out/SweetMTLDriver.bundle.
#
#   tools/sweetmtl/build.sh [all|mesa|driver]
# Needs Xcode and, for the Mesa host tools, a macOS with Homebrew llvm, spirv-llvm-translator,
# spirv-tools, zstd, pkgconf (the sweetmtl-build workflow installs them).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
GPU="$HERE"
ROOT="$(cd "$HERE/../.." && pwd)"
OUT="$HERE/out"
SDK="$(xcrun --sdk iphoneos --show-sdk-path 2>/dev/null || true)"
[ -n "$SDK" ] || { echo "build.sh: no iOS SDK" >&2; exit 1; }
CC="$(xcrun --sdk iphoneos -f clang)"
TARGET="-target arm64-apple-ios16.0 -isysroot $SDK"
mkdir -p "$OUT"

mesa() {
  local B="$GPU/mesa/build-ios"
  [ -x "$GPU/mesa/build-macos/src/panfrost/clc/panfrost_compile" ] || bash "$GPU/mesa/build.sh" macos-nosmoke
  sed -e "s|@IOS_SDK@|$SDK|" -e "s|@GPU@|$GPU|" "$GPU/mesa/cross/ios-arm64.ini" > "$OUT/ios-arm64.ini"
  export PATH="$GPU/.venv/bin:$GPU/mesa/build-macos/src/compiler/clc:$GPU/mesa/build-macos/src/compiler/spirv:$GPU/mesa/build-macos/src/panfrost/clc:$PATH"
  [ -f "$B/build.ninja" ] || "$GPU/.venv/bin/meson" setup "$B" "$GPU/mesa/src" --cross-file "$OUT/ios-arm64.ini" \
      -Dgallium-drivers=panfrost -Dvulkan-drivers= -Dllvm=disabled -Ddraw-use-llvm=false -Dplatforms= \
      -Dopengl=false -Dgles1=disabled -Dgles2=disabled -Degl=disabled -Dglx=disabled -Dgbm=disabled \
      -Dmesa-clc=system -Dprecomp-compiler=system -Dshader-cache=disabled -Dzstd=disabled -Dexpat=disabled
  local targets
  targets="$(bash "$GPU/mesa/build.sh" fn mesa_libs 2>/dev/null | grep -v -i 'llvmpipe\|gallivm\|null_sw' || true)"
  "$GPU/.venv/bin/ninja" -C "$B" $targets
  mkdir -p "$OUT/lib"
  local libs=()
  for t in $targets; do [ -f "$B/$t" ] && libs+=("$B/$t"); done
  printf '%s\n' "${libs[@]}" > "$OUT/lib/mesa-libs.txt"
  echo "mesa ios: ${#libs[@]} archives"
}

driver() {
  local CF OBJ
  CF="$(sed -e 's/-std=[a-z0-9]*//' "$GPU/mesa/out/macos/cflags.txt" | tr '\n' ' ' | sed "s|$GPU/mesa/out/macos/include/build|$GPU/mesa/build-ios|g; s|-DHAVE_LLVMPIPE||; s|-DDRAW_LLVM_AVAILABLE=1||; s|-DLLVM_IS_SHARED=1||")"
  OBJ="$OUT/obj"; mkdir -p "$OBJ"
  local INC="-I$GPU/ios/compat -I$GPU/vgpu -I$GPU/uapi -I$GPU/driver -I$GPU/driver/isa -I$GPU/libdrm-xnu/include -I$GPU/libdrm-xnu/include/libdrm"
  # this port's DRM layer and the J7 back-end
  $CC $TARGET -O2 -g -Wall -Wno-unused-parameter -Wno-four-char-constants \
      -I"$ROOT/tools/sweetgl-mali" -I"$ROOT/tools/sweetgl-mali/include" -I"$ROOT/tools/sweetgl-mali/test/include" \
      $INC -c "$ROOT/tools/sweetgl-mali/sweet_drm_mali.c" -o "$OBJ/sweet_drm_mali.o"
  for f in vgpu.c vgpu_j7.c; do
    $CC $TARGET -O2 -g -Wall -Wno-unused-parameter -Wno-four-char-constants \
        -I"$ROOT/tools/sweetgl-mali" -I"$ROOT/tools/sweetgl-mali/include" -I"$ROOT/tools/sweetgl-mali/test/include" \
        $INC -c "$GPU/vgpu/$f" -o "$OBJ/${f%.c}.o"
  done
  $CC $TARGET -O2 -g -Wall $INC -c "$GPU/j7_drm_xnu.c" -o "$OBJ/j7_drm_xnu.o"
  # vmg back-end, shader translation and the AIR -> ISA compiler (Valhall only; unused on Midgard, linked for
  # the shared code paths)
  for f in vmg_air vmg_screen vmg_exec vmg_bounds; do
    $CC $TARGET -std=gnu11 -O2 -g -DVMG_HAVE_LLVMPIPE=0 $CF $INC -c "$GPU/driver/$f.c" -o "$OBJ/$f.o"
  done
  for f in "$GPU"/driver/isa/*.c; do
    $CC $TARGET -std=gnu11 -O2 -g -DVMG_HAVE_LLVMPIPE=0 $CF $INC -c "$f" -o "$OBJ/isa_$(basename "${f%.c}").o"
  done
  $CC $TARGET -fobjc-arc -O2 -g -DVMG_HAVE_LLVMPIPE=0 $CF $INC -c "$GPU/driver/vmg_formats.m" -o "$OBJ/vmg_formats.o"

  local B="$OUT/SweetMTLDriver.bundle"
  rm -rf "$B"; mkdir -p "$B"
  $CC $TARGET -fobjc-arc -O2 -g -bundle -Wno-deprecated-declarations $CF -I"$GPU/driver/metal" $INC \
      "$GPU"/driver/metal/*.m "$OBJ"/*.o $(cat "$OUT/lib/mesa-libs.txt") -lz -lc++ \
      -framework Foundation -framework Metal -framework IOSurface -framework IOKit -framework QuartzCore -framework CoreGraphics \
      -o "$B/SweetMTLDriver"
  sed -e "s/BUILD_VERSION/$(date +%Y%m%d.%H%M)/" "$GPU/ios/Info.plist" > "$B/Info.plist"
  cp "$GPU/ios/vmg.env" "$B/vmg.env"   # logging on by default (see the file)
  rm -rf "$B/SweetMTLDriver.dSYM"
  codesign -s - -f "$B"
  echo "bundle: $B"
  lipo -info "$B/SweetMTLDriver"
}

case "${1:-all}" in
  mesa) mesa ;;
  driver) driver ;;
  all) mesa; driver ;;
  *) echo "usage: $0 [all|mesa|driver]" >&2; exit 2 ;;
esac
