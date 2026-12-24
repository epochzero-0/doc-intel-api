"""One hash for the code that reads, searches and answers. Standard library only, so CI can import it."""
import hashlib
from pathlib import Path


def code_hash(app_dir) -> str:
    """sha256 over <app_dir>/app/processing/*.py: names and contents, with LF line endings."""
    files = sorted((Path(app_dir) / "app" / "processing").glob("*.py"), key=lambda p: p.name)
    if not files:
        raise FileNotFoundError(f"no app/processing/*.py in {app_dir}")
    digest = hashlib.sha256()
    for path in files:
        body = path.read_bytes().replace(b"\r\n", b"\n")
        digest.update(f"{path.name}\0{len(body)}\0".encode() + body)
    return digest.hexdigest()
