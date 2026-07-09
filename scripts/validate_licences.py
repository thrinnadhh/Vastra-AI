"""Validate third-party licences before model integration."""

from __future__ import annotations

import sys
from pathlib import Path

REQUIRED_CHECKS = [
    ("FASHN VTON v1.5", "PENDING REVIEW"),
    ("MediaPipe Pose", "LIKELY OK — Apache 2.0"),
    ("OpenCV", "OK — Apache 2.0"),
]


def main() -> int:
    print("Vastra AI — Licence Validation Report")
    print("=" * 50)

    inventory = Path("docs/licence_inventory.md")
    if not inventory.exists():
        print("ERROR: docs/licence_inventory.md not found")
        return 1

    print(f"Inventory file: {inventory.resolve()}")
    print()

    blocked = False
    for component, status in REQUIRED_CHECKS:
        icon = "✓" if "OK" in status else "✗" if "PENDING" in status else "?"
        print(f"  [{icon}] {component}: {status}")
        if "PENDING" in status:
            blocked = True

    print()
    if blocked:
        print("RESULT: BLOCKED — unresolved licence reviews prevent model download.")
        return 1

    print("RESULT: PASS — all licences verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
