from trimcab.values import Fault
from trimcab.workloads import sample
from support import Case, normal


class TestCapture(Case):
    def test_reversed_equivalent_repeat_is_one_evidence_row(self):
        self.start()
        self.add(normal())
        self.add([sample("ab", "side", "ref", -2)], batch="repeat")
        evidence = self.act("evidence", session="run-a")
        self.assertEqual(evidence[0], normal()[0])
        state = self.act("capture", session="run-a")
        self.assertEqual((state["observations"], state["duplicates"], state["weight"]), (2, 1, 2))
        self.assertEqual(sum(len(item["shared"]) for item in self.act("coverage", session="run-a")["batches"]), 2)

    def test_conflicting_rows_do_not_leave_half_batch(self):
        self.start()
        self.add(normal())
        with self.assertRaisesRegex(Fault, "contradictory observation ab"):
            self.add([sample("new", "ref", "far", 4), sample("ab", "ref", "side", 6)], batch="conflict")
        state = self.act("capture", session="run-a")
        self.assertEqual(state["batches"], 1)
        self.assertEqual(self.act("observation", session="run-a", observation="new"), [])

    def test_pad_does_not_interpret_blank_fields_or_hide_valid_id(self):
        self.start()
        pad = {"id": "ab", "left": None, "right": "placeholder", "shift": None, "weight": 0}
        self.add([pad, normal()[0]])
        actual = self.act("capture", session="run-a")
        self.assertEqual(actual["observations"], 1)
        self.assertEqual(actual["pads"], 1)
        self.assertEqual(actual["duplicates"], 0)
        self.assertEqual(self.act("coverage", session="run-a")["unmeasured"], ["far"])

    def test_sealed_capture_allows_exact_retry_without_new_observation(self):
        self.capture()
        retry = self.add(normal())
        self.assertTrue(retry["replayed"])
        with self.assertRaisesRegex(Fault, "sealed"):
            self.add(normal(), batch="unseen")
        with self.assertRaisesRegex(Fault, "different input"):
            self.add([normal()[0]])
        self.assertEqual(self.act("capture", session="run-a")["observations"], 2)

    def test_evidence_id_stable_across_chunking_and_order(self):
        self.capture()
        self.start("run-b")
        self.add([normal()[1]], "second", "run-b")
        self.add([normal()[0]], "first", "run-b")
        left, right = [self.act("capture", session=session) for session in ("run-a", "run-b")]
        self.assertEqual(left["evidence_id"], right["evidence_id"])
        self.assertNotEqual(left["batches"], right["batches"])

    def test_compare_revisions_reports_modified_added_and_retired_rows(self):
        self.capture()
        self.capture([sample("ab", "ref", "side", 3), sample("ac", "ref", "far", 4)], session="run-b")
        self.assertEqual(self.act("compare-captures", left="run-a", right="run-b"),
                         {"added": ["ac"], "removed": ["bc"], "modified": ["ab"]})
        result = self.act("terminals", session="run-b", channel="ref")
        self.assertEqual(result, {"channel": "ref", "samples": 2, "weight": 2, "neighbors": ["side", "far"]})

    def test_bad_typed_data_stays_out_of_capture(self):
        self.start()
        for invalid in (sample("one", "ref", "never", 1), sample("one", "ref", "side", 1, True),
                        sample("one", "ref", "ref", 1), sample("one", "ref", "side", 385)):
            with self.subTest(invalid=invalid), self.assertRaises(Fault):
                self.add([invalid])
        with self.assertRaisesRegex(Fault, "empty"):
            self.act("freeze", session="run-a")

    def test_same_observation_id_keeps_batch_trace_by_physical_position(self):
        self.start()
        self.add([normal()[0], normal()[1]], batch="z-take")
        self.add([normal()[1], sample("ab", "side", "ref", -2)], batch="a-take")
        observed = self.act("observation", session="run-a", observation="ab")
        self.assertEqual([row["batch"] for row in observed], ["a-take", "z-take"])
        self.assertEqual([row["row"] for row in observed], [1, 0])
        self.assertEqual([row["row_data"]["shift"] for row in observed], [-2, 2])
        detail = self.act("batch", session="run-a", batch="a-take")
        self.assertEqual(detail["rows"][1], observed[0]["row_data"])
        self.assertEqual(len(detail["batch_id"]), 64)

    def test_retransmission_with_changed_weight_is_conflict_even_if_same_value(self):
        self.capture()
        self.start("unsealed")
        self.add(normal(), session="unsealed")
        before = self.act("evidence", session="unsealed")
        with self.assertRaisesRegex(Fault, "contradictory observation"):
            self.add([sample("ab", "side", "ref", -2, weight=2)], batch="late", session="unsealed")
        self.assertEqual(self.act("evidence", session="unsealed"), before)
        self.assertEqual(self.act("capture", session="unsealed")["batches"], 1)
