import tempfile
import unittest
from unittest.mock import patch
from app import domain as d


class ConfirmationExpiryTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)

        db = patch.object(d, "DB", tmp.name + "/expiry.db")
        db.start()
        self.addCleanup(db.stop)

        d.init()

        profile = d.Profile(city="Bengaluru", budget=500)
        self.uid = d.authenticate(d.create_user(profile))

        d.modify(self.uid, "D0001", 1)

    def test_expired_confirmation(self):

        preview = d.preview(self.uid)
        cart_before = d.view(self.uid)

        with patch.object(
            d.time,
            "time",
            return_value=preview.expires_at + 1
        ):
            with self.assertRaises(d.RuleError):
                d.place(
                    self.uid,
                    preview.confirmation_id,
                    None
                )

        self.assertEqual(len(d.past_orders(self.uid)), 0)
        self.assertEqual(d.view(self.uid), cart_before)

    def test_fresh_confirmation(self):

        preview = d.preview(self.uid)

        with patch.object(
            d.time,
            "time",
            return_value=preview.expires_at + 1
        ):
            with self.assertRaises(d.RuleError):
                d.place(
                    self.uid,
                    preview.confirmation_id,
                    None
                )

        fresh_preview = d.preview(self.uid)

        order = d.place(
            self.uid,
            fresh_preview.confirmation_id,
            None
        )

        self.assertEqual(order.total, 343)
        self.assertEqual(len(d.past_orders(self.uid)), 1)


if __name__ == "__main__":
    unittest.main()
