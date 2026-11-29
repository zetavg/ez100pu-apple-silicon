#!/bin/bash
# Build fixed, reviewed sources as the invoking user. Never sudo a build.
set -euo pipefail
[[ $(uname -s) == Darwin ]] || { echo 'macOS only' >&2; exit 1; }
[[ $EUID -ne 0 ]] || { echo 'Build as a regular user, without sudo.' >&2; exit 1; }
[[ $(uname -m) == arm64 ]] || { echo 'Use a native Apple Silicon terminal (not Rosetta).' >&2; exit 1; }
INSTALL=0
INSTALL_ARGS=()
for arg in "$@"; do
  case "$arg" in
    --install) INSTALL=1 ;;
    --replace|--disable-vendor) INSTALL_ARGS+=("$arg") ;;
    *) echo "Unknown argument: $arg" >&2; exit 1 ;;
  esac
done
command -v brew >/dev/null || { echo 'Homebrew required: https://brew.sh' >&2; exit 1; }
for dep in meson ninja pkgconf flex autoconf automake libtool; do
  brew list --formula "$dep" >/dev/null 2>&1 || { echo "Install build dependencies: brew install meson ninja pkgconf flex autoconf automake libtool" >&2; exit 1; }
done
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# Never delete or reuse a predictable build directory, including symlink targets.
mkdir -p "$SCRIPT_DIR/../build"
BUILD_DIR="$(mktemp -d "$SCRIPT_DIR/../build/run.XXXXXXXX")"
echo "Building in $BUILD_DIR"
readonly CCID_COMMIT=c37cf6cb42279ce9648ff7314180c866d68f9e0d
readonly LIBUSB_COMMIT=87a55632db62c9bdc58cd31d3ccfa673f1bb017f
fetch_source() {
  local url=$1 commit=$2 dest=$3
  git -c init.templateDir= init "$dest"
  git -C "$dest" -c core.hooksPath=/dev/null -c protocol.file.allow=never fetch --depth=1 "$url" "$commit"
  git -C "$dest" -c core.hooksPath=/dev/null checkout --detach FETCH_HEAD
  [[ $(git -C "$dest" rev-parse HEAD) == "$commit" ]]
}
fetch_source https://github.com/LudovicRousseau/CCID.git "$CCID_COMMIT" "$BUILD_DIR/CCID"
fetch_source https://github.com/libusb/libusb.git "$LIBUSB_COMMIT" "$BUILD_DIR/libusb"
git -C "$BUILD_DIR/CCID" apply --check "$SCRIPT_DIR/../patches/ccid-1.8.4-ez100pu.patch"
git -C "$BUILD_DIR/CCID" apply "$SCRIPT_DIR/../patches/ccid-1.8.4-ez100pu.patch"
# Only advertise the EZ100PU; leave all other readers to Apple's system driver.
printf '0x0CA6:0x0010:CASTLES EZUSB Smart Card Reader\n' > "$BUILD_DIR/CCID/src/supported_readers.txt"
FLEX_PREFIX=$(brew --prefix flex)
export PATH="$FLEX_PREFIX/bin:$PATH"
export MACOSX_DEPLOYMENT_TARGET=11.0
(
  cd "$BUILD_DIR/libusb"
  ./bootstrap.sh
  ./configure --prefix="$BUILD_DIR/deps" --disable-shared --enable-static
  make -j"$(sysctl -n hw.ncpu)"
  make install
)
# Absolute include paths work even when the checkout path contains spaces.
cat > "$BUILD_DIR/deps/lib/pkgconfig/libpcsclite.pc" <<EOF
usbdropdir=/usr/local/libexec/SmartCardServices/drivers
Name: PCSC Lite
Description: Apple PCSC framework headers
Version: 0.0
Libs: -framework PCSC
Cflags: -I"$BUILD_DIR/CCID/MacOSX"
EOF
export PKG_CONFIG_LIBDIR="$BUILD_DIR/deps/lib/pkgconfig"
unset PKG_CONFIG_PATH
export CFLAGS="-DRESPONSECODE_DEFINED_IN_WINTYPES_H -fstack-protector-strong -D_FORTIFY_SOURCE=2"
meson setup "$BUILD_DIR/obj" "$BUILD_DIR/CCID" \
  -Dpcsclite=false -Dos_log=true -Dclass=false -Dcomposite-as-multislot=true \
  -Dudev-rules=false -Dbuildtype=release
meson compile -C "$BUILD_DIR/obj"
STAGE="$BUILD_DIR/ifd-ez.bundle"
mkdir -p "$STAGE/Contents/MacOS"
cp "$BUILD_DIR/obj/Info.plist" "$STAGE/Contents/Info.plist"
cp "$BUILD_DIR/obj/libccid.dylib" "$STAGE/Contents/MacOS/libccid.dylib"
/usr/bin/plutil -lint "$STAGE/Contents/Info.plist"
/usr/bin/codesign --force --sign - "$STAGE"
/usr/bin/codesign --verify --strict --deep "$STAGE"
# Record the complete toolchain; fixed source commits do not imply bit-identical builds.
{
  printf 'CCID=%s\nlibusb=%s\n' "$CCID_COMMIT" "$LIBUSB_COMMIT"
  shasum -a 256 "$SCRIPT_DIR/../patches/ccid-1.8.4-ez100pu.patch"
  sw_vers
  xcrun clang --version
  meson --version
} > "$BUILD_DIR/BUILD-INFO.txt"
DIGEST=$(/usr/bin/perl "$SCRIPT_DIR/bundle-digest.pl" "$STAGE")
printf 'Bundle: %s\nSHA-256: %s\n' "$STAGE" "$DIGEST"
if [[ $INSTALL -eq 1 ]]; then
  sudo "$SCRIPT_DIR/install.sh" --bundle "$STAGE" --sha256 "$DIGEST" "${INSTALL_ARGS[@]}"
else
  printf 'Install with:\n  sudo %q --bundle %q --sha256 %q\n' "$SCRIPT_DIR/install.sh" "$STAGE" "$DIGEST"
fi
