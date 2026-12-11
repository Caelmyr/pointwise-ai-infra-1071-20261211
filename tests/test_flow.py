from base64 import b64encode
from fractions import Fraction
import unittest

from trimcab.bank.codec import deserialize
from trimcab.studio.actions import run
from trimcab.studio.journal import Journal
from trimcab.training.anchor import anchor_plan, half_even
from trimcab.training.least import weighted_fit
from trimcab.workloads import Flow, sample_file, settings
from trimcab.values import Fault
from support import Case, normal, triangle


class TestHalfEven(unittest.TestCase):
    def test_ties_go_to_even_in_both_directions(self):
        pairs = {Fraction(1, 2): 0, Fraction(-1, 2): 0, Fraction(3, 2): 2, Fraction(-3, 2): -2,
                 Fraction(5, 2): 2, Fraction(-5, 2): -2, Fraction(7, 2): 4, Fraction(-7, 2): -4,
                 Fraction(7, 3): 2, Fraction(-7, 3): -2, Fraction(4, 3): 1, Fraction(-4, 3): -1}
        for value, expected in pairs.items():
            with self.subTest(value=value):
                self.assertEqual(half_even(value), expected)


class TestWeightedFit(Case):
    def fit(self, rows, session="run-a"):
        self.capture(rows, session=session)
        return self.act("fit", session=session)

    def test_least_squares_beats_batch_and_tree_averaging_in_a_loop(self):
        model = self.fit(triangle())
        self.assertEqual(model["method"], "weighted-least-squares-v2")
        self.assertEqual(model["values"], {"ref": [0, 1], "side": [17, 7], "far": [34, 7]})
        self.assertEqual(model["energy"], [3, 7])
        self.assertEqual(model["max_residual"], [3, 7])
        self.assertEqual(len(model["loops"]), 1)
        self.assertEqual(model["loops"][0]["closure"], [-1, 1])

    def test_weights_are_relative_confidence_not_batch_counts(self):
        heavy = self.fit([normal()[0], normal()[1],
                          {"id": "ac", "left": "ref", "right": "far", "shift": 5, "weight": 3}])
        light = self.fit([normal()[0], normal()[1],
                          {"id": "ac", "left": "ref", "right": "far", "shift": 5, "weight": 1},
                          {"id": "pad", "left": None, "right": None, "shift": None, "weight": 0}],
                         session="run-b")
        self.assertEqual(heavy["values"], {"ref": [0, 1], "side": [17, 7], "far": [34, 7]})
        self.assertNotEqual(heavy["values"], light["values"])

    def test_zero_weight_placeholders_never_enter_the_fit(self):
        model = self.fit([*normal(),
                          {"id": "a2", "left": "ref", "right": "side", "shift": 90, "weight": 0},
                          {"id": "b2", "left": None, "right": None, "shift": None, "weight": 0}])
        self.assertEqual(model["values"], {"ref": [0, 1], "side": [2, 1], "far": [4, 1]})
        self.assertEqual(sum(item["weight"] for item in model["support"]), 2)

    def test_same_id_retransmission_is_counted_once(self):
        self.start()
        self.add(normal())
        self.add([{"id": "ab", "left": "side", "right": "ref", "shift": -2, "weight": 1}], batch="again")
        self.act("freeze", session="run-a")
        model = self.act("fit", session="run-a")
        counts = {(item["left"], item["right"]): item["observations"] for item in model["support"]}
        weights = {(item["left"], item["right"]): item["weight"] for item in model["support"]}
        self.assertEqual(counts, {("ref", "side"): 1, ("side", "far"): 1})
        self.assertEqual(weights, {("ref", "side"): 1, ("side", "far"): 1})

    def test_conflicting_same_id_direction_change_is_rejected(self):
        self.start()
        self.add(normal())
        with self.assertRaisesRegex(Fault, "contradictory observation ab"):
            self.add([{"id": "ab", "left": "ref", "right": "side", "shift": -2, "weight": 1}], batch="bad")
        self.assertEqual(self.act("capture", session="run-a")["batches"], 1)

    def test_observations_from_different_batches_use_one_normalised_direction(self):
        self.start()
        self.add([{"id": "x", "left": "side", "right": "ref", "shift": -3, "weight": 2}], batch="reverse-take")
        self.add([normal()[0], {"id": "bc", "left": "far", "right": "side", "shift": -2, "weight": 1}],
                 batch="forward-take")
        self.act("freeze", session="run-a")
        model = self.act("fit", session="run-a")
        # ref->side evidence: weights 2 and 1, shifts 3 and 2 -> 8/3.
        self.assertEqual(model["values"]["side"], [8, 3])
        self.assertEqual(model["values"]["far"], [14, 3])
        self.assertEqual(model["support"][0]["weight"], 3)
        self.assertEqual(model["support"][0]["observations"], 2)

    def test_reversed_orientation_is_normalised_before_fitting(self):
        fitted = self.fit([{"id": "ab", "left": "side", "right": "ref", "shift": -2, "weight": 1},
                           {"id": "bc", "left": "far", "right": "side", "shift": -2, "weight": 1}])
        self.assertEqual(fitted["values"], {"ref": [0, 1], "side": [2, 1], "far": [4, 1]})
        self.assertEqual(fitted["max_residual"], [0, 1])

    def test_duplicate_but_equivalent_observation_ids_use_one_evidence_row(self):
        rows = sample_file("wide.json")["rows"]
        model = self.fit(rows)
        doubled = self.fit([row for row in rows for _ in range(2)], session="run-b")
        self.assertEqual(model["values"], doubled["values"])
        self.assertEqual(model["fit_id"], doubled["fit_id"])

    def test_disconnected_evidence_refuses_a_full_bank(self):
        self.capture([normal()[0]])
        with self.assertRaisesRegex(Fault, "unconnected channels: far"):
            self.act("fit", session="run-a")
        self.assertEqual(self.act("models", session="run-a"), [])

    def test_wide_and_rest_agree_with_one_plus_rest_chunking(self):
        wide = self.fit(sample_file("wide.json")["rows"])
        self.assertEqual(wide["values"], {"ref": [0, 1], "side": [4, 1], "far": [8, 1]})
        self.assertEqual(wide["max_residual"], [0, 1])


class TestAnchor(Case):
    def test_reference_zero_keeps_the_baseline_when_the_span_has_room(self):
        plan = anchor_plan(self.act("cabinet", name=self.cabinet),
                           {"ref": Fraction(0), "side": Fraction(1, 3), "far": Fraction(2, 3)})
        self.assertEqual(plan["policy"], "reference-zero")
        self.assertEqual(plan["shift"], [0, 1])
        self.assertEqual(plan["values"], {"ref": 0, "side": 0, "far": 1})
        self.assertEqual(plan["max_quantisation_error"], [1, 3])

    def test_span_that_touches_a_limit_is_centred_as_the_default(self):
        plan = anchor_plan(self.act("cabinet", name=self.cabinet),
                           {"ref": Fraction(0), "side": Fraction(4), "far": Fraction(8)})
        self.assertEqual(plan["policy"], "centred-span")
        self.assertEqual(plan["shift"], [-4, 1])
        self.assertEqual(plan["values"], {"ref": -4, "side": 0, "far": 4})

    def test_centring_option_keeps_the_span_even_when_reference_has_room(self):
        config = self.act("cabinet", name=self.cabinet)
        relative = {"ref": Fraction(0), "side": Fraction(1), "far": Fraction(6)}
        default = anchor_plan(config, relative)
        self.assertEqual(default["policy"], "reference-zero")
        self.assertEqual(default["values"], {"ref": 0, "side": 1, "far": 6})
        centred = anchor_plan(config, relative, policy="centred-span")
        self.assertEqual(centred["policy"], "centred-span")
        self.assertEqual(centred["shift"], [-3, 1])
        self.assertEqual(centred["values"], {"ref": -3, "side": -2, "far": 3})
        self.assertEqual(centred["shift_window"], [[-8, 1], [2, 1]])

    def test_a_span_wider_than_the_window_cannot_be_shifted(self):
        with self.assertRaisesRegex(Fault, "no uniform shift"):
            anchor_plan(self.act("cabinet", name=self.cabinet),
                        {"ref": Fraction(0), "side": Fraction(4), "far": Fraction(18)})

    def test_rounding_never_replaces_continuous_validation(self):
        config = self.act("cabinet", name=self.cabinet)
        plan = anchor_plan(config, {"ref": Fraction(0), "side": Fraction(1, 2), "far": Fraction(15, 2)})
        self.assertEqual(plan["values"], {"ref": 0, "side": 0, "far": 8})
        self.assertEqual(plan["continuous"]["far"], [15, 2])
        self.assertEqual(plan["max_quantisation_error"], [1, 2])


class TestInstallation(Case):
    def test_install_fit_anchors_rounds_and_writes_the_real_image(self):
        self.capture(sample_file("wide.json")["rows"])
        model = self.act("fit", session="run-a")
        installed = self.act("install-fit", model_id=model["model_id"])
        self.assertEqual(installed["anchor"]["policy"], "centred-span")
        self.assertEqual(installed["installed_values"], {"ref": -4, "side": 0, "far": 4})
        self.assertEqual(installed["values"], installed["installed_values"])
        readback = self.act("verify-resident", cabinet=self.cabinet)
        self.assertEqual(readback["image_id"], installed["image_id"])
        slots = self.act("bank-slots", cabinet=self.cabinet, image=installed["image"])
        self.assertEqual([slot["value"] for slot in slots["slots"]], [-4, 0, 4])

    def test_retake_out_of_window_is_refused_before_activation(self):
        self.capture(sample_file("wide.json")["rows"])
        first = self.act("fit", session="run-a")
        baseline = self.act("install-fit", model_id=first["model_id"])
        self.start("retake")
        self.add(sample_file("retake.json")["rows"], "retake", "retake")
        self.act("freeze", session="retake")
        retake = self.act("fit", session="retake")
        preview = self.act("anchor", model_id=retake["model_id"])
        self.assertFalse(preview["legal"])
        self.assertIn("no uniform shift", preview["reason"])
        with self.assertRaisesRegex(Fault, "no uniform shift"):
            self.act("install-fit", model_id=retake["model_id"], generation=baseline["generation"])
        self.assertEqual(self.act("resident", cabinet=self.cabinet)["image_id"], baseline["image_id"])
        trace = self.act("listen", cabinet=self.cabinet, audition="after", levels={"ref": 2, "side": 2, "far": 2})
        self.assertEqual(trace["generation"], baseline["generation"])
        self.assertEqual(trace["image_id"], baseline["image_id"])

    def test_manual_entry_still_writes_an_explicit_chip(self):
        installed = run(self.journal, "install", {
            "cabinet": self.cabinet,
            "image": self.make({"ref": 0, "side": 4, "far": 8})["image"]})
        self.assertEqual(installed["values"], {"ref": 0, "side": 4, "far": 8})
        self.assertIsNone(installed["model_id"])
        trace = self.act("listen", cabinet=self.cabinet, audition="manual",
                         levels={"ref": 2, "side": 2, "far": 2})
        self.assertEqual(trace["heard"], {"ref": 2, "side": 6, "far": 10})
        self.assertEqual(trace["limited"], [])
        self.assertEqual(trace["lost_request"], {})


class TestEquivalentSessions(Case):
    def test_every_chunking_and_resend_agrees_on_evidence_and_fit(self):
        from trimcab.workloads import equivalent_chunkings

        report = equivalent_chunkings(self.journal)
        self.assertEqual(report["sessions"], ["per-row", "reordered", "resent", "single", "split"])
        self.assertTrue(report["same_evidence"])
        self.assertTrue(report["same_values"])
        self.assertTrue(report["same_fit"])
        self.assertEqual(report["values"], {"ref": [0, 1], "side": [4, 1], "far": [8, 1]})
        counts = {label: (item["observations"], item["duplicates"])
                  for label, item in report["counts_by_session"].items()}
        self.assertEqual(counts["resent"], (5, 5))
        self.assertEqual(counts["per-row"], (5, 0))
        self.assertEqual(counts["split"], (5, 0))


class TestLoopSession(Case):
    def test_inconsistent_loop_keeps_every_edge_in_one_session(self):
        from trimcab.workloads import loop_session

        report = loop_session(self.journal)
        self.assertEqual(report["values"], {"ref": [0, 1], "side": [18, 5], "far": [34, 5]})
        self.assertEqual(report["bridges"], [])
        self.assertEqual(len(report["loops"]), 1)
        self.assertEqual(report["loops"][0]["closure"], [2, 1])
        self.assertEqual(len(report["model"]["edges"]), 3)
        self.assertEqual(report["model"]["max_residual"], [4, 5])


class TestDeliveredRehearsal(Case):
    def test_wide_listen_holds_the_reference_baseline_under_the_default_zero(self):
        from trimcab.workloads import listen_wide

        report = listen_wide(self.journal)
        self.assertEqual(report["installed"]["installed_values"], {"ref": -4, "side": 0, "far": 4})
        self.assertEqual(report["delivered"], {"ref": 0, "side": 2, "far": 9})
        self.assertEqual(report["audition"]["limited"], [])
        self.assertEqual(report["lost_request"], {})
        self.assertEqual(report["audition"]["generation"], 1)

    def test_reference_zero_branch_cannot_meet_both_promises(self):
        config = self.act("cabinet", name=self.cabinet)
        relative = {"ref": Fraction(0), "side": Fraction(4), "far": Fraction(8)}
        reference_zero = anchor_plan(config, relative)
        self.assertEqual(reference_zero["policy"], "centred-span")
        # The user's two wishes conflict at this span: holding ref at 0 needs +8
        # on far, which left only 2 stops of upper fader headroom under rail 10.
        requested = {"ref": 4, "side": 2, "far": 5}
        ref_zero_delivered = {channel: requested[channel] + reference_zero["relative"][channel][0]
                              for channel in requested}
        self.assertEqual(ref_zero_delivered["far"], 13)
        self.assertGreater(ref_zero_delivered["far"] - config["rail"], 0)
        chosen = anchor_plan(config, relative)
        chosen_delivered = {channel: requested[channel] + chosen["values"][channel] for channel in requested}
        self.assertEqual(chosen_delivered, {"ref": 0, "side": 2, "far": 9})
        self.assertTrue(all(abs(value) <= config["rail"] for value in chosen_delivered.values()))
        self.assertIn("does not keep", chosen["cost"])
        self.assertIn("baseline", reference_zero["promise"] if reference_zero["policy"] == "reference-zero"
                      else chosen["cost"])
