from trimcab.studio.actions import run
from trimcab.studio.journal import Journal
from trimcab.values import Absent, Fault
from support import Case


class TestAudition(Case):
    def listen(self, audition="tone", levels=None):
        faders = {"ref": 1, "side": 2, "far": 3} if levels is None else levels
        return self.act("listen", cabinet=self.cabinet, audition=audition, levels=faders)

    def test_resident_corrections_are_used_even_with_sparse_faders(self):
        active = self.install()
        played = self.listen(levels={"ref": -2, "far": 3})
        self.assertEqual(played["heard"], {"ref": -2, "far": 7})
        self.assertEqual(played["image_id"], active["image_id"])
        self.assertEqual(played["limited"], [])

    def test_listen_requires_bank_and_valid_levels(self):
        with self.assertRaises(Absent):
            self.listen()
        self.install()
        for levels in ({}, {"other": 1}, {"ref": False}, {"far": 10_001}):
            with self.subTest(levels=levels), self.assertRaises(Fault):
                self.listen(levels=levels)
        self.assertEqual(self.act("audition-history", cabinet=self.cabinet), [])

    def test_zero_trim_limits_both_directions_and_records_touched_channels(self):
        self.install({"ref": 0, "side": 0, "far": 0})
        trace = self.listen(levels={"ref": -12, "side": 10, "far": 14})
        self.assertEqual(trace["heard"], {"ref": -10, "side": 10, "far": 10})
        self.assertEqual(trace["limited"], ["ref", "far"])
        self.assertEqual(trace["lost_request"], {"ref": -2, "far": 4})
        self.assertEqual(trace["requested"], {"ref": -12, "side": 10, "far": 14})

    def test_correction_is_added_before_the_bidirectional_rail_limit(self):
        self.install({"ref": 0, "side": 4, "far": 8})
        trace = self.listen(levels={"ref": 2, "side": 2, "far": 5})
        self.assertEqual(trace["requested"], {"ref": 2, "side": 6, "far": 13})
        self.assertEqual(trace["heard"], {"ref": 2, "side": 6, "far": 10})
        self.assertEqual(trace["limited"], ["far"])
        self.assertEqual(trace["lost_request"], {"far": 3})
        self.assertEqual(trace["over_rail"], [])
        lower = self.listen(audition="low", levels={"ref": -9, "side": -9, "far": -9})
        self.assertEqual(lower["heard"], {"ref": -9, "side": -5, "far": -1})
        self.assertEqual(lower["limited"], [])
        self.assertEqual(lower["lost_request"], {})
        self.assertEqual(trace["over_rail"], [])
        events = self.act("rails", cabinet=self.cabinet)["events"]
        self.assertEqual(events["far"]["upper"], 1)
        self.assertEqual(events["far"]["lower"], 0)

    def test_same_id_uses_persisted_hearing_across_new_bank_and_reopen(self):
        self.install()
        receipt = self.listen()
        self.install({"ref": -2, "side": 0, "far": 2})
        restarted = Journal(self.path)
        found = run(restarted, "verify-hearing", {"cabinet": self.cabinet, "audition": "tone"})
        self.assertEqual(found["heard"], receipt["heard"])
        self.assertEqual(found["generation"], 1)
        retry = self.listen()
        self.assertTrue(retry["replayed"])
        with self.assertRaises(Fault):
            self.listen(levels={"far": 0})
        fresh = self.listen(audition="different")
        self.assertEqual(fresh["generation"], 2)
        self.assertEqual(fresh["heard"], {"ref": -1, "side": 2, "far": 5})

    def test_headroom_reports_request_plus_correction_before_limit(self):
        self.install()
        view = self.act("headroom", cabinet=self.cabinet, levels={"far": 7, "ref": -5})
        self.assertEqual(view["channels"]["far"], {"requested": 11, "upper_headroom": -1, "lower_headroom": 21})
        self.assertEqual(view["channels"]["ref"]["lower_headroom"], 5)

    def test_receipt_comparison_keeps_only_shared_controls(self):
        self.install()
        self.listen(audition="first", levels={"far": 4, "ref": 0})
        self.listen(audition="second", levels={"far": 2, "side": 4})
        record = self.act("compare-hearing", cabinet=self.cabinet, first="first", second="second")
        self.assertTrue(record["same_bank"])
        self.assertEqual(record["channels"], [{"channel": "far", "input_delta": -2, "output_delta": -2,
                                                "engaged_before": False, "engaged_after": False}])
        bounds = self.act("excursion", cabinet=self.cabinet)["excursion"]
        self.assertEqual(bounds["far"], {"min": 6, "max": 8, "plays": 2, "limited": 0})

    def test_validation_pair_requires_actual_delivery_of_each_channel(self):
        self.install()
        self.listen(levels={"ref": 2, "side": 3})
        result = self.act("paired-tone", cabinet=self.cabinet, audition="tone", left="ref", right="side", expected=3)
        self.assertTrue(result["usable_for_validation"])
        self.assertEqual(result["deviation"], 0)
        with self.assertRaisesRegex(Fault, "both tone"):
            self.act("paired-tone", cabinet=self.cabinet, audition="tone", left="ref", right="far", expected=4)

    def test_touching_the_rail_without_losing_request_is_not_limited(self):
        self.install({"ref": 0, "side": 0, "far": 0})
        trace = self.listen(levels={"ref": 10, "side": -10, "far": 3})
        self.assertEqual(trace["heard"], {"ref": 10, "side": -10, "far": 3})
        self.assertEqual(trace["limited"], [])
        self.assertEqual(trace["lost_request"], {})
        events = self.act("rails", cabinet=self.cabinet)["events"]
        self.assertEqual(events["ref"]["upper"], 1)
        self.assertEqual(events["side"]["lower"], 1)
        self.assertEqual(events["far"]["upper"], 0)

    def test_legacy_receipt_without_mix_is_still_readable_and_verifiable(self):
        active = self.install({"ref": 0, "side": 4, "far": 8})
        with self.journal.snapshot(write=True) as state:
            state["plays"].setdefault(self.cabinet, {})["legacy"] = {
                "cabinet": self.cabinet, "audition": "legacy",
                "levels": {"ref": 2, "side": 2, "far": 2},
                "heard": {"ref": 2, "side": 6, "far": 10},
                "image_id": active["image_id"], "generation": active["generation"],
                "limited": ["side", "far"], "over_rail": [], "seq": 1}
        record = self.act("hearing", cabinet=self.cabinet, audition="legacy")
        # The legacy path clamped the faders first and then added the trim; it
        # reports the channels it touched even though the delivered number is
        # the same as the current order for this receipt.
        self.assertEqual(record["heard"], {"ref": 2, "side": 6, "far": 10})
        self.assertEqual(record["limited"], ["side", "far"])
        replay = self.act("verify-hearing", cabinet=self.cabinet, audition="legacy")
        self.assertEqual(replay["heard"], record["heard"])
        self.assertEqual(replay["mix"], 1)

    def test_receipt_pagination_ignores_lexical_identity(self):
        self.install()
        one = self.listen(audition="last-by-name", levels={"side": 2})
        two = self.listen(audition="first-by-name", levels={"ref": 2})
        resumed = self.act("audition-history", cabinet=self.cabinet, after=one["seq"], limit=1)
        self.assertEqual([item["audition"] for item in resumed], [two["audition"]])
        self.assertEqual(resumed[0]["seq"], 2)
        self.assertEqual(self.act("excursion", cabinet=self.cabinet, after=1)["excursion"],
                         {"ref": {"min": 2, "max": 2, "plays": 1, "limited": 0}})
        with self.assertRaisesRegex(Fault, "no auditions"):
            self.act("excursion", cabinet=self.cabinet, after=2)

    def test_verification_reads_the_immutable_image_from_old_generation(self):
        image = self.install()
        original = self.listen()
        self.install({"ref": 2, "side": 4, "far": 6})
        from trimcab.studio.actions import assemble

        with self.journal.snapshot() as data:
            archived = assemble(data).banks.at_generation(self.cabinet, original["generation"])
        self.assertEqual(archived["image_id"], image["image_id"])
        self.assertEqual(archived["image"], image["image"])
        replay = self.act("verify-hearing", cabinet=self.cabinet, audition="tone")
        self.assertEqual(replay["heard"], original["heard"])
