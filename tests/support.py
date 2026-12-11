from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from trimcab.studio.actions import run
from trimcab.studio.journal import Journal
from trimcab.workloads import sample, settings


class Case(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "data.json"
        self.journal = Journal(self.path)
        self.cabinet = "floor-cabinet"
        self.act("register", **settings())

    def act(self, op, **payload):
        return run(self.journal, op, payload)

    def start(self, session="run-a"):
        return self.act("open", session=session, cabinet=self.cabinet)

    def add(self, rows, batch="first", session="run-a"):
        return self.act("add", session=session, batch=batch, rows=rows)

    def capture(self, rows=None, session="run-a"):
        self.start(session)
        self.add(normal() if rows is None else rows, session=session)
        return self.act("freeze", session=session)

    def make(self, values=None):
        table = {"ref": 0, "side": 2, "far": 4} if values is None else values
        return self.act("manufacture", cabinet=self.cabinet, values=table)

    def install(self, values=None, **options):
        image = self.make(values)["image"]
        return self.act("install", cabinet=self.cabinet, image=image, **options)


def normal():
    return [sample("ab", "ref", "side", 2), sample("bc", "side", "far", 2)]


def triangle():
    return [*normal(), sample("ac", "ref", "far", 5, weight=3)]
