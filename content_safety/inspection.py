"""Read and inspect file contents without opening a database transaction."""
import hashlib

from . import antivirus
from .extract import extract
from .models import State


def stream_fingerprint(source):
    result = hashlib.sha256()
    for chunk in iter(lambda: source.read(65536), b""):
        result.update(chunk)
    return result.hexdigest()


def fingerprint(path):
    with path.open("rb") as source:
        return stream_fingerprint(source)


def inspect_path(path, kind, rules, *, check_virus):
    if check_virus and antivirus.infected(path):
        return State.BLOCK, {"malware": 1}
    return rules.inspect(extract(path, kind))
