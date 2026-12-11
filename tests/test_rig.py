from trimcab.values import Fault
from trimcab.workloads import settings
from support import Case


class TestRig(Case):
    def test_repeated_profile_keeps_fingerprint_and_slot_order(self):
        first = self.act("cabinet", name=self.cabinet)
        second = self.act("register", **settings())
        self.assertEqual(first["profile_id"], second["profile_id"])
        self.assertEqual(len(first["profile_id"]), 64)
        self.assertEqual(first["channels"], ["ref", "side", "far"])

    def test_changed_contract_cannot_silently_reuse_reference_name(self):
        with self.assertRaisesRegex(Fault, "different wiring"):
            self.act("register", **{**settings(), "reference": "side"})
        self.assertEqual(self.act("cabinet", name=self.cabinet)["reference"], "ref")

    def test_incomplete_doubled_and_bad_dimensions_rejected(self):
        for overrides in ({"channels": ["ref", "ref"]}, {"reference": "elsewhere"},
                          {"rail": 0}, {"trim_limit": True}, {"channels": ["ref"]}):
            with self.subTest(overrides=overrides), self.assertRaises(Fault):
                self.act("register", **{**settings("new-cabinet"), **overrides})
        self.assertEqual(len(self.act("cabinets")), 1)

    def test_junctions_reports_isolated_channels(self):
        separated = self.act("junctions", name=self.cabinet, wires=[["side", "far"]])
        self.assertEqual(separated["reference_group"], ["ref"])
        self.assertEqual(separated["components"], [["ref"], ["side", "far"]])
        self.assertEqual(self.act("junctions", name=self.cabinet, wires=[])["components"],
                         [["ref"], ["side"], ["far"]])

    def test_disabled_midpoint_breaks_only_dependent_path(self):
        wires = [["ref", "side"], ["side", "far"]]
        survey = self.act("survey", name=self.cabinet, wires=wires)
        self.assertEqual(survey["steps"], {"ref": 0, "side": 1, "far": 2})
        survey = self.act("survey", name=self.cabinet, wires=wires, unavailable=["side"])
        self.assertEqual(survey["isolated"], ["far"])
        self.assertEqual(survey["disabled"], ["side"])

    def test_wiring_and_clearance_show_slot_and_bipolar_range(self):
        record = self.act("wiring", name=self.cabinet, unavailable=["ref"])
        self.assertFalse(record["reference_available"])
        self.assertEqual(record["terminals"][0], {"channel": "ref", "slot": 0, "reference": True, "active": False})
        spec = self.act("clearance", name=self.cabinet)
        self.assertEqual(spec["always_inside_for_legal_trims"], [-2, 2])
        self.assertEqual(spec["physical_output"], [-10, 10])

    def test_compare_preserves_actual_slot_moves_and_rail(self):
        self.act("register", **{**settings("second-cabinet"), "channels": ["side", "ref", "new"], "rail": 11})
        out = self.act("compare-cabinets", first=self.cabinet, second="second-cabinet")
        self.assertEqual(out["added"], ["new"])
        self.assertEqual(out["removed"], ["far"])
        self.assertEqual(out["moved"], {"ref": [0, 1], "side": [1, 0]})
        self.assertEqual(out["rail_change"], 1)

    def test_reference_is_a_named_slot_and_can_be_disabled(self):
        profile = settings("reference-last")
        profile.update(channels=["side", "far", "ref"], rail=7, trim_limit=8)
        self.act("register", **profile)
        levels = self.act("clearance", name=profile["name"])
        self.assertEqual(levels["reference_slot"], 2)
        self.assertIsNone(levels["always_inside_for_legal_trims"])
        wires = [["side", "far"], ["far", "ref"]]
        reach = self.act("survey", name=profile["name"], wires=wires, unavailable=["ref"])
        self.assertEqual(reach["steps"], {"side": None, "far": None, "ref": None})
        self.assertEqual(reach["isolated"], ["side", "far"])
        self.assertEqual(reach["disabled"], ["ref"])

    def test_wire_rejects_self_loop_missing_terminal_and_non_pair(self):
        for invalid in ([["ref", "ref"]], [["ref", "garage"]], [["ref"]], [["ref", 1]]):
            with self.subTest(invalid=invalid), self.assertRaises(Fault):
                self.act("junctions", name=self.cabinet, wires=invalid)
        state = self.act("cabinet", name=self.cabinet)
        self.assertEqual(state["channels"], ["ref", "side", "far"])
