#!/bin/bash
# Secret sweep v2 — contextual patterns only; no generic-40-char false positives.
# Never rewrites original file in place. Emits sibling .redacted marker on match.

set -euo pipefail

FILE="${1:-}"
[ -z "$FILE" ] || [ ! -f "$FILE" ] && { echo "usage: $0 <file>"; exit 2; }

# Contextual patterns — each pairs a NAME with a VALUE shape, so hashes and IDs of
# similar length don't false-trigger.
FORBIDDEN_PATTERNS=(
    'AKIA[0-9A-Z]{16}'                                                   # AWS access key ID (prefix-anchored)
    'ASIA[0-9A-Z]{16}'                                                   # AWS session key ID
    'aws_secret_access_key[[:space:]]*=[[:space:]]*[A-Za-z0-9/+=]{20,}'  # named secret assignment
    'aws_session_token[[:space:]]*=[[:space:]]*[A-Za-z0-9/+=]{20,}'
    'ya29\.[A-Za-z0-9_-]{20,}'                                           # Google OAuth access token
    '1//[A-Za-z0-9_-]{40,}'                                              # Google refresh token
    'sk-[A-Za-z0-9]{20,}'                                                # OpenAI-style API key
    'sk-ant-[A-Za-z0-9_-]{20,}'                                          # Anthropic-style API key
    'ghp_[A-Za-z0-9]{20,}'                                               # GitHub personal token
    'gho_[A-Za-z0-9]{20,}'                                               # GitHub OAuth token
    'client_secret[[:space:]]*=[[:space:]]*[A-Za-z0-9_-]{10,}'           # named client_secret assignment
    'refresh_token[[:space:]]*=[[:space:]]*[A-Za-z0-9_-]{10,}'           # named refresh_token assignment
    'BEGIN (RSA |EC |OPENSSH |PGP )?PRIVATE KEY'                         # private key block
    '-----BEGIN CERTIFICATE-----'                                        # certificate block
)

FOUND=0
MATCHED_PATTERNS=()
for pat in "${FORBIDDEN_PATTERNS[@]}"; do
    if grep -qE "$pat" "$FILE" 2>/dev/null; then
        COUNT=$(grep -cE "$pat" "$FILE" 2>/dev/null || echo 0)
        # Only pattern NAME logged, never the matched value
        echo "SECRET PATTERN MATCH: '$pat' ×$COUNT in $FILE"
        MATCHED_PATTERNS+=("$pat")
        FOUND=$((FOUND + 1))
    fi
done

if [ "$FOUND" -gt 0 ]; then
    echo "REFUSE UPLOAD: $FOUND pattern(s) in $FILE"
    # Emit sibling .redacted marker (NEVER overwrite original)
    ORIG_HASH=$(sha256sum "$FILE" | awk '{print $1}')
    jq -n \
        --arg orig "$FILE" \
        --arg hash "$ORIG_HASH" \
        --argjson count "$FOUND" \
        --argjson patterns "$(printf '%s\n' "${MATCHED_PATTERNS[@]}" | jq -R . | jq -s .)" \
        '{
            redacted: true,
            reason: "secret patterns detected — refused evidence upload",
            original_file: $orig,
            original_sha256: $hash,
            detected_pattern_count: $count,
            detected_patterns: $patterns,
            detected_at: (now|todate)
        }' > "$FILE.redacted"
    exit 1
fi

echo "OK: no secret patterns in $FILE"
exit 0
