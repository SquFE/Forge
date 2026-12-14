#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
src=.local/rapfi
out=.local/build
rev=1387d11312190ec66665d361ff07a7c70221b78a
if [ ! -d "$src/.git" ]; then
    git clone --no-checkout https://github.com/dhbloo/rapfi.git "$src"
    git -C "$src" checkout "$rev"
fi
test "$(git -C "$src" rev-parse HEAD)" = "$rev"
git -C "$src" submodule update --init Networks
cmake -S "$src/Rapfi" -B "$out" -G Ninja -DCMAKE_BUILD_TYPE=Release "$@"
cmake --build "$out" -j 6
cp "$src/Networks/classical/model260809.bin" "$out/"
sed 's/^coord_conversion_mode = .*/coord_conversion_mode = "none"/;s/^message_mode = .*/message_mode = "brief"/' \
    "$src/Networks/config-example/gomocalc-classical260809.toml" > "$out/config.toml"
