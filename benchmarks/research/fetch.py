"""Explicit opt-in download only. The evaluator never accesses the network."""

import hashlib
from pathlib import Path
from urllib.request import urlopen
from .corpus import PUBLIC

if __name__ == "__main__":
    path = Path("data/runtime/research/public")
    path.mkdir(parents=True, exist_ok=True)
    for name, (url, digest) in PUBLIC.items():
        with urlopen("https://raw.githubusercontent.com/" + url, timeout=60) as response:
            data = response.read(20_000_000)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Edition changed for {name}")
        (path / name).write_bytes(data)
        print(name, digest)
