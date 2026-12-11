from trimcab.values import Fault
from trimcab.workloads import sample
from support import Case, normal, triangle


class TestTraining(Case):
    def test_ordinary_tree_preserves_exact_reference_and_two_hops(self):
        self.capture()
        model = self.act("fit", session="run-a")
        self.assertEqual(model["values"], {"ref": [0, 1], "side": [2, 1], "far": [4, 1]})
        self.assertEqual(model["parents"], {"ref": None, "side": "ref", "far": "side"})
        self.assertEqual(self.act("model-path", model_id=model["model_id"], channel="far")["parents"],
                         ["ref", "side", "far"])

    def test_unfrozen_or_disconnected_data_cannot_reach_resident_bank(self):
        self.start()
        self.add([normal()[0]])
        with self.assertRaisesRegex(Fault, "seal"):
            self.act("fit", session="run-a")
        self.act("freeze", session="run-a")
        with self.assertRaisesRegex(Fault, "unconnected channels: far"):
            self.act("fit", session="run-a")
        self.assertEqual(self.act("models", session="run-a"), [])

    def test_reverse_only_measurement_is_still_same_physical_direction(self):
        self.capture([sample("ab", "side", "ref", -2), sample("bc", "far", "side", -2)])
        fitted = self.act("fit", session="run-a")
        self.assertEqual(fitted["values"]["far"], [4, 1])
        self.assertEqual(fitted["edges"][0], {"left": "ref", "right": "side", "mean": [2, 1]})

    def test_path_readback_reports_children_and_depths(self):
        self.capture()
        model = self.act("fit", session="run-a")
        result = self.act("branches", model_id=model["model_id"])["branches"]
        self.assertEqual(result[0], {"channel": "far", "depth": 2, "parent": "side", "children": [],
                                     "source_path": ["ref", "side", "far"]})
        with self.assertRaises(Fault):
            self.act("model-path", model_id=model["model_id"], channel="unknown")

    def test_model_retains_frozen_physical_witness_and_comparison(self):
        source = self.capture()
        first = self.act("fit", session="run-a")
        retry = self.act("fit", session="run-a")
        self.assertEqual(first, retry)
        self.assertEqual(first["source"], source["evidence_id"])
        self.capture([sample("ab", "ref", "side", 3), normal()[1]], session="other")
        second = self.act("fit", session="other")
        delta = self.act("compare-models", first=first["model_id"], second=second["model_id"])
        self.assertEqual(delta["channels"], {"ref": [0, 1], "side": [1, 1], "far": [1, 1]})
        self.assertFalse(delta["same_pairwise_values"])

    def test_training_diagnostics_show_unmatched_edge_and_holdout(self):
        self.capture(triangle())
        tracked = self.act("fit", session="run-a")
        ident = tracked["model_id"]
        report = self.act("model-check", model_id=ident)
        # least squares splits the 1-unit triangle tension as side=17/7,
        # far=34/7, so every edge misses its own mean by 3/7.
        self.assertEqual(report["max_residual"], [3, 7])
        self.assertEqual(report["values"], {"ref": [0, 1], "side": [17, 7], "far": [34, 7]})
        observation = self.act("holdout", model_id=ident, samples=[{"left": "far", "right": "side", "shift": -4}])
        self.assertEqual(observation["worst_absolute_error"], [11, 7])
        self.assertEqual(observation["observations"][0]["predicted"], [-17, 7])

    def test_zero_weight_padding_is_excluded_from_existing_fit(self):
        self.capture([*normal(), sample("filler", "far", "ref", 384, weight=0)])
        result = self.act("fit", session="run-a")
        self.assertEqual(result["values"]["far"], [4, 1])
        self.assertEqual(len(result["edges"]), 2)

    def test_nonfirst_reference_propagates_back_through_signed_edges(self):
        from trimcab.workloads import settings

        self.cabinet = "far-anchor"
        self.act("register", **{**settings(self.cabinet), "reference": "far"})
        self.capture()
        result = self.act("fit", session="run-a")
        self.assertEqual(result["values"], {"far": [0, 1], "side": [-2, 1], "ref": [-4, 1]})
        traced = self.act("model-path", model_id=result["model_id"], channel="ref")
        self.assertEqual(traced["parents"], ["far", "side", "ref"])
        measured = self.act("model-check", model_id=result["model_id"])
        self.assertEqual(measured["max_residual"], [0, 1])
        self.assertEqual(measured["span"], [4, 1])

    def test_report_uses_bank_activation_only_via_explicit_install(self):
        from trimcab.values import Absent

        self.capture()
        fitted = self.act("fit", session="run-a")
        verified = self.act("assess-model", model_id=fitted["model_id"])
        self.assertEqual(verified["fit"]["energy"], [0, 1])
        with self.assertRaises(Absent):
            self.act("resident", cabinet=self.cabinet)
        installed = self.act("install-fit", model_id=fitted["model_id"])
        self.assertEqual(installed["generation"], 1)
        self.assertEqual(verified["source"], fitted["source"])

    def test_all_padding_yields_explicit_no_model(self):
        self.capture([sample("pad", "ref", "side", 384, weight=0)])
        evidence = self.act("capture", session="run-a")
        self.assertEqual(evidence["observations"], 0)
        self.assertEqual(evidence["weight"], 0)
        self.assertTrue(evidence["sealed"])
        with self.assertRaisesRegex(Fault, "unconnected channels"):
            self.act("fit", session="run-a")
        self.assertEqual(self.act("models", session="run-a"), [])
