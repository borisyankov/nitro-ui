#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 3 || ! $2 =~ ^(baseline|candidate)$ || $3 != *.app ]]; then
  echo "Usage: $0 <nitro-ui-source-checkout> <baseline|candidate> <output.app>" >&2
  exit 2
fi

source_root=$(cd "$1" && pwd)
fixture_dir=$(cd "$(dirname "$0")/fixture" && pwd)
revision=$(git -C "$source_root" rev-parse HEAD)
output=$3
if [[ -e "$output" ]]; then
  echo "Output already exists: $output" >&2
  exit 2
fi

git -C "$source_root" submodule update --init -- packages/nitro-ui-layout-yoga/yoga
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT

# Use the public SDK's standalone ThreadBenchmark at v0.2.1.
sdk_revision=d0f91e83bbe1be64efa3fd60a2a2253b553b5ff1
sdk_path=packages/react-native-sdk/apple/Sources/CallstackPerformanceAnalytics/ThreadBenchmark.swift
sdk_file="$scratch/ThreadBenchmark.swift"
curl --fail --silent --show-error --location --retry 3 \
  "https://raw.githubusercontent.com/callstackincubator/performance-analytics/$sdk_revision/$sdk_path" -o "$sdk_file"
echo "f7c70f02647cc94580be84cc8ae256d21657f635c53453fc5f3e0bd9d0e28ee8  $sdk_file" | shasum -a 256 -c -

cmake -S "$fixture_dir" -B "$scratch/build" -G Xcode \
  -DCMAKE_SYSTEM_NAME=iOS -DCMAKE_OSX_SYSROOT=iphonesimulator \
  -DCMAKE_OSX_ARCHITECTURES="$(uname -m)" -DCMAKE_OSX_DEPLOYMENT_TARGET=16.0 \
  -DNITRO_SOURCE_ROOT="$source_root" -DTHREAD_BENCHMARK_SOURCE="$sdk_file" \
  -DNITRO_REVISION="$revision" -DNITRO_VARIANT="$2"
cmake --build "$scratch/build" --config Release --target NitroPerf -- -quiet CODE_SIGNING_ALLOWED=NO
mkdir -p "$(dirname "$output")"
ditto "$scratch/build/app/NitroPerf.app" "$output"
codesign --force --sign - "$output"
