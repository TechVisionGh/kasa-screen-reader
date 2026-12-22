"""Payment check: amount in words, number in groups, usual network, warnings; never PINs."""
import unittest

from kasa_sr.apps.payment_guard import (Field, check_payment, is_pay_button, local_number,
                                        looks_like_money_screen, network_of, spoken_groups)


class PaymentCheck(unittest.TestCase):
    def test_momo_send(self):
        check = check_payment([Field("Recipient number", "024 412 3456"), Field("Amount", "150"),
                               Field("Reference", "rent"), Field("PIN", "1234", protected=True)])
        text = check.speech()
        self.assertIn("one hundred and fifty Ghana cedis", text)
        self.assertIn("0 2 4, 4 1 2, 3 4 5 6", text)
        self.assertIn("usually MTN", text)
        self.assertNotIn("1234", text)

    def test_pin_never_read_even_without_protection_flag(self):
        check = check_payment([Field("MoMo PIN", "4321"), Field("Amount", "20")])
        self.assertNotIn("4 3 2 1", check.speech())
        self.assertNotIn("4321", check.speech())

    def test_international_and_networks(self):
        self.assertEqual(local_number("+233 20 123 4567"), "0201234567")
        self.assertEqual(network_of("0501234567"), "Telecel")
        self.assertEqual(network_of("0561234567"), "AT")
        self.assertEqual(network_of("0531234567"), "MTN")

    def test_warnings(self):
        check = check_payment([Field("Phone number", "02441234"), Field("Amount", "1,50.00")])
        text = check.speech()
        self.assertIn("8 digits", text)
        self.assertIn("grouping", text)

    def test_buttons_and_screens(self):
        self.assertTrue(is_pay_button("Send money"))
        self.assertTrue(is_pay_button("Confirm"))
        self.assertFalse(is_pay_button("Sender details"))
        self.assertTrue(looks_like_money_screen(["MTN MoMo - Send money"]))
        self.assertFalse(looks_like_money_screen(["Untitled - Notepad", "Search"]))

    def test_nothing_to_check(self):
        self.assertIsNone(check_payment([Field("Search", "music")]))
        self.assertEqual(spoken_groups("0241234567"), "0 2 4, 1 2 3, 4 5 6 7")


if __name__ == "__main__":
    unittest.main()
