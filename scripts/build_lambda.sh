#!/usr/bin/env bash
# Package the query Lambda: the askgovuk package plus the chunk file used for keyword search.
# boto3 is provided by the Lambda Python runtime, so it is not bundled.
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf build/lambda build/lambda.zip
mkdir -p build/lambda/data
cp -R src/askgovuk build/lambda/askgovuk
find build/lambda -name __pycache__ -prune -exec rm -rf {} +
cp data/chunks.jsonl build/lambda/data/chunks.jsonl
(cd build/lambda && zip -qr ../lambda.zip .)
echo "built build/lambda.zip ($(du -h build/lambda.zip | cut -f1))"
