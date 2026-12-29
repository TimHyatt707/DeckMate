#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")/.."
scratch="$(mktemp -d)"
trap 'rm -rf -- "$scratch"' EXIT

git clone --quiet --depth 1 --branch v1.9.6 https://github.com/ggml-org/whisper.cpp.git "$scratch/source"
test "$(git -C "$scratch/source" rev-parse HEAD)" = 96ec4d9823e9d0211944172da35f9f29134af990
cmake -S "$scratch/source" -B "$scratch/build" \
  -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
  -DGGML_NATIVE=OFF -DGGML_AVX2=ON -DGGML_OPENMP=OFF \
  -DWHISPER_BUILD_IS_DEV=OFF -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_SERVER=OFF -DWHISPER_BUILD_EXAMPLES=ON
cmake --build "$scratch/build" --parallel 2 --target whisper-cli

mkdir -p build/whisper
install -m 755 "$scratch/build/bin/whisper-cli" build/whisper/whisper-cli
install -m 644 "$scratch/source/LICENSE" build/whisper/LICENSE
install -m 644 "$scratch/source/samples/jfk.wav" build/whisper/speech-sample.wav
strip build/whisper/whisper-cli
build/whisper/whisper-cli --help >/dev/null 2>&1
