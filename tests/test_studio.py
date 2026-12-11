from base64 import b64decode
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from trimcab.__main__ import main
from trimcab.studio.transport import request_data, server
from trimcab.values import Fault
from trimcab.workloads import bench, corrupt
from support import Case


class TestStudio(Case):
    def test_cli_reads_state_after_write_and_returns_parse_error(self):
        output, errors = StringIO(), StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            valid = main(["--state", str(self.path), "act", "cabinet", "--json", '{"name":"floor-cabinet"}'])
            bad = main(["--state", str(self.path), "act", "cabinet", "--json", '[]'])
        self.assertEqual(valid, 0)
        self.assertEqual(json.loads(output.getvalue())["rail"], 10)
        self.assertEqual(bad, 2)
        self.assertIn("JSON object", json.loads(errors.getvalue())["error"])

    def test_live_http_write_then_cli_reads_same_journal(self):
        with server(self.journal, "127.0.0.1", 0) as address:
            def requests():
                for _ in range(3):
                    address.handle_request()

            worker = Thread(target=requests, daemon=True)
            worker.start()
            base = f"http://127.0.0.1:{address.server_address[1]}"
            with urlopen(base + "/healthz", timeout=2) as health:
                self.assertEqual(json.load(health)["status"], "ready")
            data = b'{"cabinet":"floor-cabinet","session":"http-run"}'
            with urlopen(Request(base + "/action/open", data=data), timeout=2) as response:
                self.assertEqual(json.load(response)["id"], "http-run")
            with self.assertRaises(HTTPError) as error:
                urlopen(Request(base + "/action/resident", data=b'{"cabinet":"floor-cabinet"}'), timeout=2)
            self.assertEqual(error.exception.code, 404)
            error.exception.close()
            worker.join(1)
            self.assertFalse(worker.is_alive())
        report = self.act("capture", session="http-run")
        self.assertEqual(report["batches"], 0)

    def test_failed_transaction_does_not_replace_prior_readable_state(self):
        before = self.path.read_bytes()
        with self.assertRaisesRegex(RuntimeError, "interrupted"), self.journal.snapshot(write=True) as state:
            state["rigs"] = {}
            raise RuntimeError("interrupted")
        self.assertEqual(before, self.path.read_bytes())
        self.assertEqual(self.act("cabinet", name=self.cabinet)["name"], self.cabinet)

    def test_malformed_or_duplicate_json_fields_are_rejected(self):
        for body in (b'{"a":0,"a":1}', b'{"a":NaN}', b'{', b'\xff'):
            with self.subTest(body=body), self.assertRaises(Fault):
                request_data(body)
        self.assertEqual(request_data(b'{"limit":1}'), {"limit": 1})

    def test_seeded_faults_and_bench_run_on_real_bank(self):
        a, b = corrupt(132, 40), corrupt(132, 40)
        self.assertEqual(a, b)
        self.assertEqual(sum(a["reasons"].values()), 40)
        result = bench(5)
        image_size = len(b64decode(self.make()["image"]))
        self.assertEqual(result["bytes"], 5 * image_size)

    def test_registry_checks_action_signature_before_write(self):
        with self.assertRaises(Fault):
            self.act("open", session="case-a", cabinate=self.cabinet)
        with self.assertRaisesRegex(Fault, "not found"):
            self.act("capture", session="case-a")

    def test_damage_is_reported_without_overwriting_the_journal(self):
        self.path.write_text('{"format":2}')
        with self.assertRaisesRegex(Fault, "unsupported"):
            self.act("cabinets")
        self.assertEqual(self.path.read_text(), '{"format":2}')

    def test_concurrent_auditions_keep_every_completed_write(self):
        from concurrent.futures import ThreadPoolExecutor

        self.install()
        def action(index):
            return self.act("listen", cabinet=self.cabinet, audition=f"tone-{index}", levels={"ref": index})
        with ThreadPoolExecutor(max_workers=4) as pool:
            collected = list(pool.map(action, range(8)))
        self.assertEqual(sorted(row["seq"] for row in collected), list(range(1, 9)))
        cold = self.act("audition-history", cabinet=self.cabinet)
        self.assertEqual({row["audition"]: row["heard"]["ref"] for row in cold},
                         {f"tone-{index}": index for index in range(8)})

    def test_cli_reads_controls_from_document_and_checks_file_limit(self):
        from trimcab.studio.transport import BODY_LIMIT

        request = self.path.with_name("request.json")
        request.write_text('{"name":"floor-cabinet"}')
        out, err = StringIO(), StringIO()
        args = ["--state", str(self.path), "act", "cabinet", "--input", str(request)]
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(main(args), 0)
            request.write_text(" " * (BODY_LIMIT + 1))
            self.assertEqual(main(args), 2)
        self.assertEqual(json.loads(out.getvalue())["name"], self.cabinet)
        self.assertIn("size limit", json.loads(err.getvalue())["error"])
