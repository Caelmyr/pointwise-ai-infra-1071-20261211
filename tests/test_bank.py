from base64 import b64decode, b64encode

from trimcab.values import Fault
from trimcab.workloads import settings
from support import Case


class TestBank(Case):
    def test_binary_signed_bytes_reverse_to_original_slot_order(self):
        manufactured = self.make({"ref": -8, "side": 0, "far": 8})
        image = manufactured["image"]
        readback = self.act("inspect-bank", cabinet=self.cabinet, image=image)
        self.assertEqual(readback, manufactured)
        body = b64decode(image)
        slots = self.act("bank-slots", cabinet=self.cabinet, image=image)
        self.assertEqual([slot["binary"] for slot in slots["slots"]], ["f8", "00", "08"])
        for slot in slots["slots"]:
            left, right = slot["range"]
            self.assertEqual(body[left:right].hex(), slot["binary"])
        self.assertEqual(slots["checksum_range"], [len(body) - 4, len(body)])

    def test_checksum_error_leaves_resident_image_intact(self):
        active = self.install()
        original = bytearray(b64decode(self.make()["image"]))
        original[-5] ^= 1
        bad = b64encode(original).decode("ascii")
        with self.assertRaisesRegex(Fault, "checksum"):
            self.act("install", cabinet=self.cabinet, image=bad, generation=active["generation"])
        self.assertEqual(self.act("resident", cabinet=self.cabinet)["image_id"], active["image_id"])

    def test_other_cabinet_image_with_same_channels_is_rejected(self):
        self.act("register", **settings("shipping-cabinet"))
        image = self.make()["image"]
        with self.assertRaisesRegex(Fault, "wiring"):
            self.act("install", cabinet="shipping-cabinet", image=image)
        self.assertEqual(self.act("bank-history", cabinet="shipping-cabinet"), [])

    def test_generation_precondition_and_exact_retry(self):
        active = self.install(generation=0)
        retry = self.install(generation=0)
        self.assertEqual(active["image_id"], retry["image_id"])
        self.assertTrue(retry["replayed"])
        revised = {"ref": 1, "side": 3, "far": 5}
        with self.assertRaisesRegex(Fault, "generation"):
            self.install(revised, generation=0)
        second = self.install(revised, generation=1)
        self.assertEqual(second["generation"], 2)
        self.assertEqual(len(self.act("bank-history", cabinet=self.cabinet, after=1)), 1)

    def test_range_and_exact_channel_validation(self):
        for table in ({"ref": 0, "side": 2, "far": 9}, {"ref": 0, "side": -9, "far": 4},
                      {"ref": 0, "side": 2}, {"ref": True, "side": 2, "far": 4}):
            with self.subTest(table=table), self.assertRaises(Fault):
                self.make(table)
        with self.assertRaises(Fault):
            self.act("inspect-bank", cabinet=self.cabinet, image="not-base64 AT ALL")

    def test_trial_reports_only_changed_slots_without_install(self):
        active = self.install()
        candidate = self.make({"ref": 0, "side": -2, "far": 4})
        preview = self.act("bank-trial", cabinet=self.cabinet, image=candidate["image"])
        self.assertEqual(preview["new_slots"], {"side": -2})
        self.assertFalse(preview["same_image"])
        verified = self.act("verify-resident", cabinet=self.cabinet)
        self.assertEqual(verified["image_id"], active["image_id"])
        self.assertEqual(verified["generation"], 1)

    def test_normal_trained_image_is_physically_installed(self):
        self.capture()
        model_id = self.act("fit", session="run-a")["model_id"]
        activated = self.act("install-fit", model_id=model_id, generation=0)
        self.assertEqual(activated["values"], {"ref": 0, "side": 2, "far": 4})
        self.assertEqual(activated["model_id"], model_id)
        self.assertEqual(self.act("resident", cabinet=self.cabinet)["image"], activated["image"])

    def test_forged_valid_crc_does_not_bypass_trim_limit(self):
        from struct import pack
        from zlib import crc32

        resident = self.install()
        data = bytearray(b64decode(self.make()["image"]))
        data[-5] = 9
        data[-4:] = pack(">I", crc32(data[:-4]))
        forged = b64encode(data).decode("ascii")
        with self.assertRaisesRegex(Fault, "trim for far"):
            self.act("install", cabinet=self.cabinet, generation=1, image=forged)
        self.assertEqual(len(self.act("bank-history", cabinet=self.cabinet)), 1)
        self.assertEqual(self.act("resident", cabinet=self.cabinet)["image_id"], resident["image_id"])

    def test_truncated_or_trailing_bytes_not_accepted_as_same_bank(self):
        data = b64decode(self.make()["image"])
        for bad in (data[:-1], data + b"\0", data[:16]):
            with self.subTest(bad=bad), self.assertRaises(Fault):
                self.act("inspect-bank", cabinet=self.cabinet, image=b64encode(bad).decode("ascii"))
        a = self.make()
        b = self.make({"ref": -3, "side": 2, "far": 4})
        delta = self.act("compare-banks", cabinet=self.cabinet, first=a["image"], second=b["image"])
        self.assertEqual(delta["changed"], ["ref"])
        self.assertEqual(delta["delta"], {"ref": -3, "side": 0, "far": 0})
