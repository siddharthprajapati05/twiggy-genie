"""Install the pinned challenge archive without committing the organizer's files."""

import argparse
import hashlib
import io
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip"
SHA256 = "c05d33d4d9099778d618b759b38c6c995690047e83b50cb12ba56ad35ce5c68f"


def install(archive):
    if hashlib.sha256(archive).hexdigest() != SHA256:
        raise ValueError("Unexpected dataset checksum. Check the v1 archive.")
    dest = ROOT / "twiggy_genie_v1"
    with zipfile.ZipFile(io.BytesIO(archive)) as z, tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        for name in ("restaurants.json", "dishes.json", "restaurants.csv", "dishes.csv", "intents.json", "README.md"):
            raw = z.read("twiggy_genie_v1/" + name)
            if dest.exists():
                if (dest / name).read_bytes() != raw:
                    raise ValueError(f"Refusing to overwrite existing {name}")
            else:
                (Path(temp) / name).write_bytes(raw)
        if not dest.exists():
            Path(temp).rename(dest)
    print("Verified Twiggy v1 in twiggy_genie_v1")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", nargs="?", type=Path)
    args = parser.parse_args()
    if args.archive:
        install(args.archive.read_bytes())
    else:
        with urllib.request.urlopen(URL, timeout=30) as response:
            install(response.read(2_000_000))
