#!/bin/bash
# Hydrate model cache from canonical Drive → local EBS.
# Drive = durable canonical storage. EBS = disposable local cache.
# Emits .warmup-verified marker so refuter G2 can trust manifest without re-hashing 5 GB.

set -euo pipefail

MODEL_DIR="/var/afa/models"
DRIVE_SRC="MODELSTORE_DRIVE:AFA/modelstore/vision-prototype"
MARKER="$MODEL_DIR/.warmup-verified"

mkdir -p "$MODEL_DIR"

echo "[cache-warmup] hydrating manifest + test-image..."
rclone copy "$DRIVE_SRC/manifest.json" "$MODEL_DIR/" --progress
rclone copy "$DRIVE_SRC/test-image.jpg" "$MODEL_DIR/" --progress

MANIFEST="$MODEL_DIR/manifest.json"
[ -f "$MANIFEST" ] || { echo "ERROR: manifest missing"; exit 1; }

# Manifest schema:
# {
#   "files": [
#     {"name": "minicpm-v-2.6-q4.gguf", "role": "model",  "sha256": "..."},
#     {"name": "minicpm-v-2.6-mmproj.gguf", "role": "mmproj", "sha256": "..."}
#   ],
#   "test_image": {
#     "file": "test-image.jpg",
#     "sha256": "...",
#     "anchors": ["red", "circle", "white"],
#     "min_anchors_matched": 2,
#     "prompt": "Identify the main object and its dominant color. Answer in one short sentence."
#   },
#   "llama_cpp_commit": "b3617"
# }

FILES=$(jq -r '.files[].name' "$MANIFEST")

for F in $FILES; do
    echo "[cache-warmup] hydrating $F..."
    rclone copy "$DRIVE_SRC/$F" "$MODEL_DIR/" --progress --transfers 4

    EXPECTED_SHA=$(jq -r ".files[] | select(.name == \"$F\") | .sha256" "$MANIFEST")
    ACTUAL_SHA=$(sha256sum "$MODEL_DIR/$F" | awk '{print $1}')

    if [ "$EXPECTED_SHA" != "$ACTUAL_SHA" ]; then
        echo "ERROR: checksum mismatch for $F"
        echo "  expected: $EXPECTED_SHA"
        echo "  actual:   $ACTUAL_SHA"
        rm -f "$MODEL_DIR/$F"
        exit 1
    fi
    echo "[cache-warmup] $F verified"
done

# Also verify test image
EXPECTED_TESTIMG=$(jq -r '.test_image.sha256' "$MANIFEST")
ACTUAL_TESTIMG=$(sha256sum "$MODEL_DIR/test-image.jpg" | awk '{print $1}')
if [ "$EXPECTED_TESTIMG" != "$ACTUAL_TESTIMG" ]; then
    echo "ERROR: test image checksum mismatch"
    exit 1
fi

# Emit verified-state marker (consumed by refuter G2, avoids re-hashing 5 GB)
MODEL_SHA=$(jq -r '.files[] | select(.role=="model") | .sha256' "$MANIFEST")
MMPROJ_SHA=$(jq -r '.files[] | select(.role=="mmproj") | .sha256' "$MANIFEST")
jq -n \
    --arg model "$MODEL_SHA" \
    --arg mmproj "$MMPROJ_SHA" \
    --arg testimg "$EXPECTED_TESTIMG" \
    '{
        verified_at: (now|todate),
        model_sha256: $model,
        mmproj_sha256: $mmproj,
        test_image_sha256: $testimg
    }' > "$MARKER"

echo "[cache-warmup] ALL FILES verified. Marker: $MARKER"
