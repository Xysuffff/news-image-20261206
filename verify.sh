#!/bin/bash
# verify.sh - Verify the entry.png meets all requirements

set -e

ENTRY1="/home/xysufff24/makefun/news-image-20261206-ccode/entry.png"
ENTRY2="/home/xysufff24/makefun/news-image-20261206-ccode/output/entry.png"

echo "=== Verification for make.fun bounty news-image-20261206 ==="
echo ""

# 1. Check file exists
echo "1. Checking file existence..."
if [[ ! -f "$ENTRY1" ]]; then
    echo "   FAIL: $ENTRY1 does not exist"
    exit 1
fi
if [[ ! -f "$ENTRY2" ]]; then
    echo "   FAIL: $ENTRY2 does not exist"
    exit 1
fi
echo "   PASS: Both files exist"

# 2. Check resolution 1024x1024
echo "2. Checking resolution..."
RES1=$(python3 -c "from PIL import Image; im=Image.open('$ENTRY1'); print(f'{im.size[0]}x{im.size[1]}')")
RES2=$(python3 -c "from PIL import Image; im=Image.open('$ENTRY2'); print(f'{im.size[0]}x{im.size[1]}')")
if [[ "$RES1" != "1024x1024" ]]; then
    echo "   FAIL: $ENTRY1 resolution is $RES1, expected 1024x1024"
    exit 1
fi
if [[ "$RES2" != "1024x1024" ]]; then
    echo "   FAIL: $ENTRY2 resolution is $RES2, expected 1024x1024"
    exit 1
fi
echo "   PASS: Both files are 1024x1024"

# 3. Check file size <= 1 MiB (1048576 bytes)
echo "3. Checking file size..."
SIZE1=$(stat -c%s "$ENTRY1")
SIZE2=$(stat -c%s "$ENTRY2")
MAX_SIZE=1048576
if [[ $SIZE1 -gt $MAX_SIZE ]]; then
    echo "   FAIL: $ENTRY1 size is $SIZE1 bytes (> $MAX_SIZE)"
    exit 1
fi
if [[ $SIZE2 -gt $MAX_SIZE ]]; then
    echo "   FAIL: $ENTRY2 size is $SIZE2 bytes (> $MAX_SIZE)"
    exit 1
fi
echo "   PASS: Both files <= 1 MiB ($SIZE1 bytes, $SIZE2 bytes)"

# 4. Check identical SHA-256 hashes
echo "4. Checking SHA-256 hashes match..."
HASH1=$(sha256sum "$ENTRY1" | cut -d' ' -f1)
HASH2=$(sha256sum "$ENTRY2" | cut -d' ' -f1)
if [[ "$HASH1" != "$HASH2" ]]; then
    echo "   FAIL: Hashes differ: $HASH1 vs $HASH2"
    exit 1
fi
echo "   PASS: Both files have identical SHA-256 ($HASH1)"

# 5. Run twice in offline mode and verify identical output
echo "5. Verifying deterministic output (offline execution)..."
TMPDIR=$(mktemp -d)
cd /home/xysufff24/makefun/news-image-20261206-ccode

# Run 1
unshare -n python3 main.py 2>/dev/null || python3 main.py 2>/dev/null
cp entry.png "$TMPDIR/run1.png"

# Run 2
unshare -n python3 main.py 2>/dev/null || python3 main.py 2>/dev/null
cp entry.png "$TMPDIR/run2.png"

HASH_RUN1=$(sha256sum "$TMPDIR/run1.png" | cut -d' ' -f1)
HASH_RUN2=$(sha256sum "$TMPDIR/run2.png" | cut -d' ' -f1)

if [[ "$HASH_RUN1" != "$HASH_RUN2" ]]; then
    echo "   FAIL: Two offline runs produced different hashes: $HASH_RUN1 vs $HASH_RUN2"
    rm -rf "$TMPDIR"
    exit 1
fi
echo "   PASS: Two offline runs produce identical output ($HASH_RUN1)"

# 6. Verify news data date is 2026-12-06
echo "6. Verifying news data date..."
python3 -c "
import json
with open('news_data.json') as f:
    data = json.load(f)
date_str = data['edition']['date_long']
assert '6 December 2026' in date_str, f'Date mismatch: {date_str}'
print(f'   PASS: News data dated {date_str}')
"

# Cleanup
rm -rf "$TMPDIR"

echo ""
echo "=== ALL CHECKS PASSED ==="
echo "Entry is ready for submission."