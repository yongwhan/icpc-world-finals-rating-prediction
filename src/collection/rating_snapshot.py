"""Index a public API mirror locally. Rating values remain in the private cache."""
import argparse
import json
import sqlite3
import tarfile
import zlib
from pathlib import Path

SOURCE = "https://codeforces.com/topic/158208/en1?mobile=false"


def build_index(tar_path, database):
    temporary = database.with_suffix(".tmp")
    temporary.unlink(missing_ok=True)
    with sqlite3.connect(temporary) as connection, tarfile.open(tar_path, "r|xz") as archive:
        connection.execute("CREATE TABLE snapshot (handle TEXT PRIMARY KEY, response BLOB)")
        for member in archive:
            if not member.isfile() or not member.name.startswith("userdata/"):
                continue
            path = Path(member.name)
            if path.suffix != ".json" or len(path.parts) != 2:
                continue
            raw = archive.extractfile(member).read()
            payload = json.loads(raw)
            if payload.get("status") != "OK" or not isinstance(payload.get("result"), list):
                continue
            handle = path.stem.casefold()
            if any(row["handle"].casefold() != handle for row in payload["result"]):
                continue
            connection.execute("INSERT OR IGNORE INTO snapshot VALUES (?, ?)",
                               (handle, zlib.compress(raw)))
        print(connection.execute("SELECT count(*) FROM snapshot").fetchone()[0])
        connection.commit()
    temporary.replace(database)


def open_snapshot(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) if path.exists() else None


def mirror_response(connection, handle):
    if connection is None:
        return None
    row = connection.execute("SELECT response FROM snapshot WHERE handle = ?", (handle,)).fetchone()
    return zlib.decompress(row[0]) if row else None


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tarball", type=Path)
    parser.add_argument("database", type=Path)
    args = parser.parse_args()
    build_index(args.tarball, args.database)
