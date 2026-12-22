"""Run with python -m unittest discover -s tests -p test_reorder.py."""
import tempfile
import unittest
from unittest.mock import patch
from app import domain as d


class ReorderTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = patch.object(d, "DB", tmp.name + "/orders.db")
        db.start()
        self.addCleanup(db.stop)
        d.init()
        self.profile = d.Profile(city="Bengaluru", budget=10000)
        token = d.create_user(self.profile)
        self.uid = d.authenticate(token)
        hits = d.menu_filter(self.uid, max_price=500)
        self.dishes = [dish for hit in hits for dish in hit.matching_dishes][:2]
        for dish in self.dishes:
            d.modify(self.uid, dish.id, 1)
        review = d.preview(self.uid)
        self.order = d.place(self.uid, review.confirmation_id, None)

    def test_budget_rollback(self):
        d.set_profile(self.uid, self.profile.model_copy(update={"budget": 1}))
        before = d.view(self.uid)
        with self.assertRaises(d.RuleError):
            d.reorder(self.uid, self.order.id)
        self.assertEqual(d.view(self.uid), before)

    def test_reorder_needs_review_and_empty_cart(self):
        cart = d.reorder(self.uid, self.order.id)
        self.assertEqual(cart.items, self.order.items)
        self.assertEqual(len(d.past_orders(self.uid)), 1)
        with self.assertRaises(d.RuleError):
            d.reorder(self.uid, self.order.id)
        self.assertEqual(d.view(self.uid), cart)
