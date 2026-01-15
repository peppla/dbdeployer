#!/usr/bin/env python3
"""
Script to update MD5 checksums in tarball_list.json by downloading files.
Usage: ./update_checksums.py [version] [--all]

Examples:
  ./update_checksums.py 8.4.7              # Update only 8.4.7
  ./update_checksums.py 8.4.7 8.0.41       # Update multiple versions
  ./update_checksums.py --all              # Update all TBD checksums (slow!)
"""

import json
import sys
import hashlib
import subprocess
from pathlib import Path

def calculate_md5_from_url(url, name):
    """Download file and calculate MD5 checksum."""
    print(f"  Downloading {name}...")

    try:
        # Download file
        result = subprocess.run(
            ['curl', '-L', '-s', url],
            capture_output=True,
            check=True
        )

        # Calculate MD5
        md5 = hashlib.md5(result.stdout).hexdigest()
        size = len(result.stdout)

        print(f"  ✓ MD5: {md5}")
        print(f"  ✓ Size: {size:,} bytes")
        return md5, size

    except subprocess.CalledProcessError as e:
        print(f"  ✗ Download failed: {e}")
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

        md5, size = calculate_md5_from_url(url, name)

        if md5:
            tarball['checksum'] = f'MD5:{md5}'
            tarball['size'] = size
            updated_count += 1
        else:
            print(f"  ⚠ Skipping (download failed)")

    # Save updated file
    if updated_count > 0:
        with open(tarball_file, 'w') as f:
            json.dump(data, f, indent=2)

        print(f"\n{'='*60}")
        print(f"✓ Updated {updated_count} out of {total_to_update} entries")
        print(f"✓ Saved to {tarball_file}")
    else:
        print(f"\n{'='*60}")
        print(f"No entries were updated.")

    print(f"{'='*60}")

if __name__ == '__main__':
    main()
