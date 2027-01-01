from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows native Python: read-only paths must still import.
    fcntl = None


class AssetError(Exception):
    pass


INTERRUPT_BEFORE_REPLACE = False
LOCK_TIMEOUT_SEC = 5.0


class DuplicateKeyError(ValueError):
    pass


def no_duplicate_pairs(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise DuplicateKeyError(f"duplicate JSON key: {key}")
        seen[key] = value
    return seen


def reject_nan(value):
    raise ValueError(f"invalid numeric constant: {value}")


def load_json_file(path: Path):
    raw = Path(path).read_text(encoding="utf-8")
    if not raw.strip():
        raise AssetError("empty file")
    return json.loads(raw, object_pairs_hook=no_duplicate_pairs, parse_constant=reject_nan)


def atomic_write_json(path: Path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2, allow_nan=False)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        if INTERRUPT_BEFORE_REPLACE:
            raise AssetError("simulated interrupt before replace")
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    return load_json_file(path)


class AssetLock:
    def __init__(self, path: Path, timeout=LOCK_TIMEOUT_SEC):
        self.path = Path(path)
        self.lock_path = self.path.with_suffix(self.path.suffix + ".lock")
        self.timeout = timeout
        self.fh = None

    def __enter__(self):
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        self.fh = open(self.lock_path, "a+", encoding="utf-8")
        if fcntl is None:
            self.fh.close()
            self.fh = None
            raise AssetError("file locking unavailable; refusing unsafe concurrent write")
        deadline = time.time() + self.timeout
        while True:
            try:
                fcntl.flock(self.fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except BlockingIOError:
                if time.time() >= deadline:
                    self.fh.close()
                    self.fh = None
                    raise AssetError("lock timeout")
                time.sleep(0.05)

    def __exit__(self, exc_type, exc, tb):
        if self.fh:
            if fcntl is not None:
                fcntl.flock(self.fh.fileno(), fcntl.LOCK_UN)
            self.fh.close()
            self.fh = None
        return False


def locked_update(path, expected_revision, mutator, project_id=None, schema_version=None, validate=None):
    path = Path(path)
    with AssetLock(path):
        current = load_json_file(path)
        meta = current.get("metadata") or {}
        actual_rev = meta.get("asset_revision")
        if expected_revision is None:
            raise AssetError("expected_revision is required for updates")
        if int(actual_rev) != int(expected_revision):
            raise AssetError(f"asset_revision conflict: expected {expected_revision}, actual {actual_rev}")
        if project_id and meta.get("project_id") != project_id:
            raise AssetError(f"project_id mismatch: expected {project_id}, actual {meta.get('project_id')}")
        if schema_version and current.get("schema_version") != schema_version:
            raise AssetError(f"schema_version mismatch: expected {schema_version}, actual {current.get('schema_version')}")
        updated = mutator(current)
        if validate:
            findings = []
            validate(updated, findings)
            errors = [f for f in findings if f.get("level") == "ERROR"]
            if errors:
                raise AssetError("updated asset failed validation: " + errors[0]["message"])
        backup = path.with_suffix(path.suffix + ".bak")
        backup.write_bytes(path.read_bytes())
        try:
            saved = atomic_write_json(path, updated)
        except Exception:
            if backup.exists():
                path.write_bytes(backup.read_bytes())
            raise
        return saved
