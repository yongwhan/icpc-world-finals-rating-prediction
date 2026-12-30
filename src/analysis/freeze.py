"""Freeze the nonidentifying, team-level analysis inputs from a private audit."""
import argparse
from pathlib import Path

import pandas as pd

from .experiment import make_input


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--private", type=Path, default=Path(".private"))
    args = parser.parse_args()
    make_input(pd.read_csv(args.private / "teams.csv"), Path("data/processed"))
    editions = pd.read_csv(args.private / "editions.csv")
    editions.to_csv("data/metadata/coverage.csv", index=False)


if __name__ == "__main__":
    main()
