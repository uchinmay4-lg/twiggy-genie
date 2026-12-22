import tempfile
import unittest
from unittest.mock import patch
from app import domain as d


class SecurityTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)

        db = patch.object(d, "DB", tmp.name + "/security.db")
        db.start()
        self.addCleanup(db.stop)
        d.init()

        profile = d.Profile(city="Bengaluru", budget=10000)

        self.user_a = d.authenticate(d.create_user(profile))
        self.user_b = d.authenticate(d.create_user(profile))

        self.assertNotEqual(self.user_a, self.user_b)

        hits = d.menu_filter(self.user_a, max_price=500)
        self.dish = hits[0].matching_dishes[0]

    def test_cart_isolation(self):
        before = d.view(self.user_b)

        d.modify(self.user_a, self.dish.id, 1)

        self.assertEqual(d.view(self.user_b), before)

    def test_order_history_isolation(self):
        d.modify(self.user_a, self.dish.id, 1)
        preview = d.preview(self.user_a)

        d.place(
            self.user_a,
            preview.confirmation_id,
            None
        )

        self.assertEqual(len(d.past_orders(self.user_a)), 1)
        self.assertEqual(len(d.past_orders(self.user_b)), 0)

    def test_cross_user_confirmation(self):
        d.modify(self.user_a, self.dish.id, 1)
        d.modify(self.user_b, self.dish.id, 1)
        preview = d.preview(self.user_a)

        with self.assertRaises(d.RuleError):
            d.place(
                self.user_b,
                preview.confirmation_id,
                None
            )

        self.assertEqual(len(d.past_orders(self.user_b)), 0)

    def test_duplicate_order_prevention(self):
        d.modify(self.user_a, self.dish.id, 1)
        preview = d.preview(self.user_a)

        d.place(
            self.user_a,
            preview.confirmation_id,
            None
        )

        with self.assertRaises(d.RuleError):
            d.place(
                self.user_a,
                preview.confirmation_id,
                None
            )

        self.assertEqual(len(d.past_orders(self.user_a)), 1)

    def test_stale_confirmation(self):
        d.modify(self.user_a, self.dish.id, 1)
        preview = d.preview(self.user_a)

        d.modify(self.user_a, self.dish.id, 2)

        with self.assertRaises(d.RuleError):
            d.place(
                self.user_a,
                preview.confirmation_id,
                None
            )

        self.assertEqual(len(d.past_orders(self.user_a)), 0)

    def test_unauthorized_reorder(self):
        d.modify(self.user_a, self.dish.id, 1)
        preview = d.preview(self.user_a)

        order = d.place(
            self.user_a,
            preview.confirmation_id,
            None
        )

        with self.assertRaises(d.RuleError):
            d.reorder(self.user_b, order.id)


if __name__ == "__main__":
    unittest.main()
