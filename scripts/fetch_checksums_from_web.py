#!/usr/bin/env python3
"""
Script to fetch MD5 checksums from MySQL download pages without downloading files.
This is much faster than downloading ~10-13GB of tarballs.

Usage: ./fetch_checksums_from_web.py [version] [--all]

Examples:
  ./fetch_checksums_from_web.py 8.4.7              # Fetch checksums for 8.4.7
  ./fetch_checksums_from_web.py 8.4.7 8.0.41       # Fetch for multiple versions
  ./fetch_checksums_from_web.py --all              # Fetch all TBD checksums
"""

import json
import sys
import re
import subprocess
from pathlib import Path
from urllib.parse import quote

def fetch_checksum_from_mysql_cdn(url, filename):
    """
    Fetch MD5 checksum from MySQL CDN .md5 file.

    MySQL provides .md5 files alongside tarballs on the CDN.
    Example: mysql-8.4.7-linux-glibc2.28-x86_64.tar.xz.md5

    Strategy:
    1. Take the tarball URL (dev.mysql.com)
    2. Convert to CDN URL (cdn.mysql.com)
    3. Append .md5 to get the checksum file URL
    4. Download the small .md5 file (<100 bytes)
    5. Parse the MD5 checksum from it
    """

    # Convert dev.mysql.com URL to cdn.mysql.com URL
    # Example: https://dev.mysql.com/get/Downloads/MySQL-8.4/...
    #       -> https://cdn.mysql.com//Downloads/MySQL-8.4/...
    cdn_url = url.replace('dev.mysql.com/get', 'cdn.mysql.com/')

    # Try primary location first
    md5_url = cdn_url + '.md5'
    print(f"  Fetching from: {md5_url}")

    # Store archive URL as fallback
    # Example: https://cdn.mysql.com//Downloads/MySQL-8.0/mysql-8.0.41-...
    #       -> https://cdn.mysql.com//archives/mysql-8.0/mysql-8.0.41-...
    archive_md5_url = None
    if '//Downloads/MySQL-8.0/' in cdn_url:
        archive_md5_url = cdn_url.replace('//Downloads/MySQL-8.0/', '//archives/mysql-8.0/') + '.md5'
    elif '//Downloads/MySQL-8.4/' in cdn_url:
        archive_md5_url = cdn_url.replace('//Downloads/MySQL-8.4/', '//archives/mysql-8.4/') + '.md5'

    try:
        # Use curl to fetch the .md5 file
        result = subprocess.run(
            ['curl', '-sL', '-f', md5_url],
            capture_output=True,
            text=True,
            check=True,
            timeout=10
        )

        md5_content = result.stdout.strip()

        # MD5 files typically contain: "hash  filename"
        # Example: "cf91da52190c223e860614d5e3c4ba8d  mysql-8.4.7-linux-glibc2.28-x86_64.tar.xz"

        # Extract just the hash (first 32 hex characters)
        md5_match = re.match(r'^([a-f0-9]{32})', md5_content, re.IGNORECASE)

        if md5_match:
            md5 = md5_match.group(1)
            print(f"  ✓ Found MD5: {md5}")

            # Try to get file size using HTTP HEAD request
            size_bytes = 0
            try:
                head_result = subprocess.run(
                    ['curl', '-sI', '-L', cdn_url],
                    capture_output=True,
                    text=True,
                    timeout=10
                )

                # Look for Content-Length header
                for line in head_result.stdout.split('\n'):
                    if line.lower().startswith('content-length:'):
                        size_bytes = int(line.split(':')[1].strip())
                        print(f"  ✓ Found size: {size_bytes:,} bytes")
                        break
            except:
                pass  # Size is optional

            return md5, size_bytes
        else:
            print(f"  ⚠ Could not parse MD5 from content: {md5_content[:50]}")
            return None, None

    except subprocess.CalledProcessError as e:
        # Try archive location as fallback
        if archive_md5_url:
            print(f"  Trying archive location: {archive_md5_url}")
            try:
                result = subprocess.run(
                    ['curl', '-sL', '-f', archive_md5_url],
                    capture_output=True,
                    text=True,
                    check=True,
                    timeout=10
                )

                md5_content = result.stdout.strip()
                md5_match = re.match(r'^([a-f0-9]{32})', md5_content, re.IGNORECASE)

                if md5_match:
                    md5 = md5_match.group(1)
                    print(f"  ✓ Found MD5 (from archive): {md5}")

                    # Try to get file size
                    size_bytes = 0
                    try:
                        # Use the original cdn_url for size check
                        head_result = subprocess.run(
                            ['curl', '-sI', '-L', cdn_url],
                            capture_output=True,
                            text=True,
                            timeout=10
                        )
                        for line in head_result.stdout.split('\n'):
                            if line.lower().startswith('content-length:'):
                                size_bytes = int(line.split(':')[1].strip())
                                print(f"  ✓ Found size: {size_bytes:,} bytes")
                                break
                    except:
                        pass

                    return md5, size_bytes

            except subprocess.CalledProcessError:
                pass  # Fallback also failed

        print(f"  ✗ MD5 file not found (HTTP 404 or other error)")
        return None, None
    except subprocess.TimeoutExpired:
        print(f"  ✗ Request timeout")
        return None, None
    except Exception as e:
        print(f"  ✗ Error: {e}")
        return None, None

def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    # Parse arguments
    if '--all' in sys.argv:
        versions_to_update = None  # Update all
    else:
        versions_to_update = [v for v in sys.argv[1:] if not v.startswith('--')]

    # Load tarball list
    tarball_file = Path(__file__).parent.parent / 'downloads' / 'tarball_list.json'

    with open(tarball_file, 'r') as f:
        data = json.load(f)

    # Find and update entries
    updated_count = 0
    total_to_update = 0
    skipped_count = 0

    for tarball in data['Tarballs']:
        version = tarball.get('version')
        checksum = tarball.get('checksum', '')

        # Check if this entry needs updating
        if checksum != 'MD5:TBD':
            continue

        # Check if we should update this version
        if versions_to_update is not None and version not in versions_to_update:
            continue

        total_to_update += 1
        name = tarball.get('name')
        url = tarball.get('url')

        print(f"\n[{version}] {name}")

        md5, size = fetch_checksum_from_mysql_cdn(url, name)

        if md5:
            tarball['checksum'] = f'MD5:{md5}'
            if size and size > 0:
                tarball['size'] = size
            updated_count += 1
        else:
            print(f"  ⚠ Skipping (checksum not found)")
            skipped_count += 1

    # Save updated file
    if updated_count > 0:
        with open(tarball_file, 'w') as f:
            json.dump(data, f, indent=2)

        print(f"\n{'='*60}")
        print(f"✓ Updated {updated_count} out of {total_to_update} entries")
        if skipped_count > 0:
            print(f"⚠ Skipped {skipped_count} entries (checksums not found)")
        print(f"✓ Saved to {tarball_file}")
    else:
        print(f"\n{'='*60}")
        print(f"No entries were updated.")
        if skipped_count > 0:
            print(f"⚠ {skipped_count} entries could not be updated")

    print(f"{'='*60}")

if __name__ == '__main__':
    main()
