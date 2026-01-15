#!/usr/bin/env bash
# Script to verify MySQL tarball availability and fetch MD5 checksums
# This script checks each URL in tarball_list.json and optionally fetches checksums

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
TARBALL_LIST="$PROJECT_ROOT/downloads/tarball_list.json"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo "==============================================="
echo "MySQL Tarball Verification and Checksum Tool"
echo "==============================================="
echo ""

# Check if jq is available
if ! command -v jq &> /dev/null; then
    echo -e "${RED}Error: jq is required but not installed.${NC}"
    echo "Install with: brew install jq (macOS) or apt-get install jq (Linux)"
    exit 1
fi

# Function to check URL availability
check_url() {
    local url="$1"
    local name="$2"

    # Use curl to check if URL exists (follow redirects)
    if curl -s -f -I -L "$url" > /dev/null 2>&1; then
        echo -e "${GREEN}✓${NC} $name"
        return 0
    else
        echo -e "${RED}✗${NC} $name - URL not accessible"
        return 1
    fi
}

# Function to fetch MD5 checksum by downloading the file
fetch_md5_by_download() {
    local url="$1"
    local name="$2"

    echo -e "${BLUE}  Downloading $name to calculate MD5...${NC}"

    # Download to temp file and calculate MD5
    local temp_file=$(mktemp)
    if curl -L -s -f "$url" -o "$temp_file" 2>/dev/null; then
        local md5sum
        if command -v md5sum &> /dev/null; then
            md5sum=$(md5sum "$temp_file" | awk '{print $1}')
        elif command -v md5 &> /dev/null; then
            md5sum=$(md5 -q "$temp_file")
        else
            echo -e "${RED}  No MD5 tool available${NC}"
            rm "$temp_file"
            return 1
        fi
        rm "$temp_file"
        echo -e "${GREEN}  MD5: $md5sum${NC}"
        echo "$md5sum"
        return 0
    else
        rm -f "$temp_file"
        echo -e "${RED}  Download failed${NC}"
        return 1
    fi
}

# Parse command line arguments
MODE="${1:-check}"  # check, fetch, or update

case "$MODE" in
    check)
        echo "Mode: Verification only (no downloads)"
        echo ""

        # Extract all tarballs with TBD checksums
        VERSIONS=$(jq -r '.Tarballs[] | select(.checksum == "MD5:TBD") | "\(.version)|\(.name)|\(.url)"' "$TARBALL_LIST")

        TOTAL=0
        SUCCESS=0
        FAILED=0

        while IFS='|' read -r version name url; do
            TOTAL=$((TOTAL + 1))
            echo -n "[$version] "
            if check_url "$url" "$name"; then
                SUCCESS=$((SUCCESS + 1))
            else
                FAILED=$((FAILED + 1))
            fi
        done <<< "$VERSIONS"

        echo ""
        echo "==============================================="
        echo -e "Total: $TOTAL | ${GREEN}Available: $SUCCESS${NC} | ${RED}Failed: $FAILED${NC}"
        echo "==============================================="

        if [ $FAILED -eq 0 ]; then
            echo -e "${GREEN}All URLs are accessible!${NC}"
            exit 0
        else
            echo -e "${YELLOW}Some URLs are not accessible. Check the MySQL archives.${NC}"
            exit 1
        fi
        ;;

    fetch)
        echo "Mode: Fetch checksums (downloads files)"
        echo -e "${YELLOW}WARNING: This will download files to calculate MD5 checksums.${NC}"
        echo ""
        read -p "Continue? (y/N) " -n 1 -r
        echo
        if [[ ! $REPLY =~ ^[Yy]$ ]]; then
            exit 0
        fi

        # This would download and calculate checksums
        echo "Fetching checksums..."
        jq -r '.Tarballs[] | select(.checksum == "MD5:TBD") | "\(.name)|\(.url)"' "$TARBALL_LIST" | \
        while IFS='|' read -r name url; do
            echo "Processing: $name"
            fetch_md5_by_download "$url" "$name"
        done
        ;;

    *)
        echo "Usage: $0 [mode]"
        echo ""
        echo "Modes:"
        echo "  check  - Verify URLs are accessible (default, no downloads)"
        echo "  fetch  - Download files and calculate MD5 checksums (slow)"
        echo ""
        echo "Examples:"
        echo "  $0               # Just check URLs"
        echo "  $0 check         # Same as above"
        echo "  $0 fetch         # Download and get checksums"
        exit 1
        ;;
esac
