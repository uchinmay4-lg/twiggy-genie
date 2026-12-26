"""Unit checks for the explicit conversational order and reference grammar."""
import unittest
import time
from app import conversation as c

class ConversationTests(unittest.TestCase):
    def test_reference(self):
        self.assertEqual(c.add_reference("Add the first dish to my cart and show me the total."),(1,None))
        self.assertEqual(c.add_reference("add two servings of the second option"),(2,2))
        self.assertEqual(c.add_reference("Add option 3"),(3,None))
        self.assertIsNone(c.add_reference("don't add the first dish"))
        self.assertIsNone(c.add_reference("add the first dish and place the order"))
    def test_order_commands(self):
        self.assertEqual(c.order_request("Track my order"),("track",None))
        self.assertEqual(c.order_request("cancel order #abcd1234"),("cancel","abcd1234"))
        self.assertEqual(c.order_request("confirm cancellation"),("confirm_cancel",None))
        self.assertIsNone(c.order_request("don't cancel my order"))
        self.assertIsNone(c.order_request("yes"))
    def test_order_selection(self):
        one={"id":"12345678"+"0"*16,"status":"PLACED"}
        two={"id":"12345678"+"1"*16,"status":"ACCEPTED"}
        self.assertIsNone(c.selected_order([one,two],"12345678")[0])
        self.assertIsNone(c.selected_order([one,two],None,True)[0])
        self.assertEqual(c.selected_order([one,two],one["id"],True)[0],one)
        self.assertIsNone(c.selected_order([one],"00000000")[0])
    def test_cancellation_expiry(self):
        self.assertFalse(c.cancellation_valid(None))
        self.assertFalse(c.cancellation_valid({"order_id":"x","expires_at":time.time()-1}))
        self.assertTrue(c.cancellation_valid({"order_id":"x","expires_at":time.time()+60}))

    def test_hinglish(self):
        self.assertEqual(c.translate_common_hinglish("Mujhe 300 rupaye ke andar veg khana chahiye"),("a veg meal under 300",True))
        self.assertEqual(c.translate_common_hinglish("pehla option add karo"),("add the first option",True))
        self.assertEqual(c.translate_common_hinglish("300 ke andar veg khana without peanuts"),("300 ke andar veg khana without peanuts",False))
