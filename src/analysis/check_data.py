"""Create and verify the frozen input checksums with the Python standard library."""
import argparse
import hashlib
from pathlib import Path

MANIFEST = Path("data/metadata/frozen.sha256")
INPUTS = [*sorted(Path("data/processed").glob("*.csv")), Path("data/metadata/coverage.csv")]


def line_for(filename):
    return f"{hashlib.sha256(filename.read_bytes()).hexdigest()}  {filename.as_posix()}\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    checksums = "".join(line_for(p) for p in INPUTS)
    if args.write:
        MANIFEST.write_text(checksums)
    elif MANIFEST.read_text() != checksums:
        raise SystemExit("Frozen inputs differ from data/metadata/frozen.sha256")
    else:
        print(f"Verified {len(INPUTS)} frozen inputs.")


if __name__ == "__main__":
    main()
