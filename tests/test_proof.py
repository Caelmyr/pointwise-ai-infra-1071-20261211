from trimcab.values import Fault
from trimcab.workloads import sample
from support import Case, normal, triangle


class TestProof(Case):
    def test_exact_energy_uses_unique_weighted_signed_residual(self):
        self.capture(triangle())
        assessed = self.act("assess", session="run-a", values={"ref": 0, "side": [3, 2], "far": 4})
        self.assertEqual(assessed["fit"]["energy"], [7, 2])
        self.assertEqual(assessed["fit"]["weight"], 5)
        self.assertEqual(assessed["limits"]["nonintegral"], ["side"])
        self.assertEqual(assessed["limits"]["span"], [4, 1])

    def test_uniform_translation_is_same_pairwise_loss(self):
        self.capture()
        result = self.act("compare-fit", session="run-a", first={"ref": 0, "side": 2, "far": 4},
                          second={"ref": -3, "side": -1, "far": 1})
        self.assertEqual(result["energy_delta"], [0, 1])
        self.assertEqual(result["uniform_shift"], [-3, 1])
        self.assertNotEqual(result["left"], result["right"])

    def test_loop_signed_closure_changes_sign_when_reversed(self):
        self.capture(triangle())
        a = self.act("loop", session="run-a", channels=["ref", "side", "far"])
        b = self.act("loop", session="run-a", channels=["far", "side", "ref"])
        self.assertEqual(a["closure"], [-1, 1])
        self.assertEqual(b["closure"], [1, 1])
        self.assertEqual(a["segments"][-1]["delta"], [-5, 1])
        summary = self.act("cycles", session="run-a")
        self.assertEqual(summary["cycles"], [{"loop": ["ref", "side", "far", "ref"], "closure": [-1, 1]}])

    def test_missing_edge_never_passes_as_zero_closed_loop(self):
        self.capture()
        outcome = self.act("loop", session="run-a", channels=["ref", "side", "far"])
        self.assertEqual(outcome["missing"], [["far", "ref"]])
        self.assertIsNone(outcome["closure"])
        with self.assertRaises(Fault):
            self.act("loop", session="run-a", channels=["ref", "ref", "far"])

    def test_stress_uses_exact_overrun_for_both_polarities(self):
        out = self.act("stress", cabinet=self.cabinet, values={"ref": 0, "side": -4, "far": 4},
                       scenarios=[{"ref": 0, "side": -8, "far": 6}, {"ref": 0, "side": -6, "far": 9}])
        self.assertEqual(out["clip_by_channel"], {"ref": 0, "side": 1, "far": 1})
        self.assertEqual(out["maximum_overrun"], [3, 1])

    def test_require_one_fraction_or_integer_per_channel(self):
        self.capture()
        for table in ({"ref": 0}, {"ref": 0, "side": [2, 0], "far": 4}, {"ref": 0, "side": True, "far": 4}):
            with self.subTest(table=table), self.assertRaises(Fault):
                self.act("assess", session="run-a", values=table)

    def test_support_difference_uses_actual_changed_weights(self):
        self.capture()
        self.capture([sample("ab", "ref", "side", 2, weight=5), sample("ac", "ref", "far", 6)], session="next")
        compared = self.act("compare-support", first="run-a", second="next")
        self.assertEqual(compared["new_pairs"], [("ref", "far")])
        self.assertEqual(compared["lost_pairs"], [("side", "far")])
        self.assertEqual(compared["changed_pairs"], [{"edge": ["ref", "side"], "rows_delta": 0, "weight_delta": 4}])

    def test_energy_counts_repeated_take_once_and_one_axis_is_implicated(self):
        self.start()
        self.add(normal())
        self.add([sample("ab", "side", "ref", -2)], batch="later")
        self.act("freeze", session="run-a")
        evidence = self.act("assess", session="run-a", values={"ref": 0, "side": 3, "far": 5})
        self.assertEqual(evidence["fit"]["by_edge"], [
            {"left": "ref", "right": "side", "weight": 1, "energy": [1, 1], "largest_error": [1, 1]},
            {"left": "side", "right": "far", "weight": 1, "energy": [0, 1], "largest_error": [0, 1]},
        ])

    def test_headroom_and_stress_distinguish_touch_from_overrun(self):
        values = {"ref": 0, "side": [1, 2], "far": 8}
        levels = {"ref": -10, "side": 2, "far": 2}
        forecast = self.act("headroom-for", cabinet=self.cabinet, values=values, levels=levels)
        self.assertEqual(forecast["channels"]["ref"]["negative"], [0, 1])
        self.assertEqual(forecast["channels"]["far"]["positive"], [0, 1])
        self.assertEqual(forecast["channels"]["side"]["positive"], [15, 2])
        stress = self.act("stress", cabinet=self.cabinet, values=values, scenarios=[levels])
        self.assertEqual(stress["maximum_overrun"], [0, 1])
        self.assertFalse(any(stress["clip_by_channel"].values()))
