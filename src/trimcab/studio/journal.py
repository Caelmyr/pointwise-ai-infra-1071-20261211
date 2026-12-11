from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from trimcab.values import Fault, json_text

_COMPONENTS = ("rigs", "sessions", "models", "resident", "plays")


class Journal:
    def __init__(self, filename):
        self.filename = Path(filename)
        self.latch = self.filename.with_suffix(self.filename.suffix + ".lock")

    def read(self):
        try:
            snapshot = json.loads(self.filename.read_bytes())
        except FileNotFoundError:
            return {"format": 1, **{key: {} for key in _COMPONENTS}}
        except (ValueError, UnicodeError) as exc:
            raise Fault("workbench journal is damaged") from exc
        if (not isinstance(snapshot, dict) or snapshot.get("format") != 1
                or any(not isinstance(snapshot.get(key), dict) for key in _COMPONENTS)):
            raise Fault("unsupported workbench journal")
        return snapshot

    def save(self, snapshot):
        temporary = None
        try:
            with NamedTemporaryFile(mode="w", encoding="ascii", dir=self.filename.parent,
                                    prefix=self.filename.name + ".", delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(json_text(snapshot))
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.filename)
            directory = os.open(self.filename.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    @contextmanager
    def snapshot(self, write=False):
        with self.latch.open("ab") as latch:
            fcntl.flock(latch.fileno(), fcntl.LOCK_EX if write else fcntl.LOCK_SH)
            try:
                state = self.read()
                yield state
                if write:
                    self.save(state)
            finally:
                fcntl.flock(latch.fileno(), fcntl.LOCK_UN)
