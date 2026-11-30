import unittest
from unittest.mock import Mock, patch

from flask import Flask

import api.customers as customers_api


class MessengerCustomerPaginationTestCase(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.context = self.app.app_context()
        self.context.push()

    def tearDown(self):
        self.context.pop()

    @patch.dict("os.environ", {
        "APP_SENDER_ID": "page-id",
        "PAGE_ACCESS_TOKEN": "page-token",
    })
    @patch("api.customers.requests.get")
    def test_returns_customer_page_and_next_cursor(self, get):
        get.return_value = Mock(
            status_code=200,
            json=lambda: {
                "data": [
                    {"participants": {"data": [{"id": "customer-id", "name": "Customer"}]}}
                ],
                "paging": {
                    "cursors": {"after": "next-page-cursor"},
                    "next": "https://graph.facebook.com/next",
                },
            },
        )

        with self.app.test_request_context(
            "/customer/get-messenger-customer?after=previous-page-cursor"
        ):
            response = customers_api.get_messenger_customer.__wrapped__()

        self.assertEqual({
            "customers": [{"id": "customer-id", "name": "Customer"}],
            "next_cursor": "next-page-cursor",
        }, response.get_json())
        self.assertEqual("previous-page-cursor", get.call_args.kwargs["params"]["after"])

    @patch.dict("os.environ", {
        "APP_SENDER_ID": "page-id",
        "PAGE_ACCESS_TOKEN": "page-token",
    })
    @patch("api.customers.requests.get")
    def test_omits_next_cursor_on_last_page(self, get):
        get.return_value = Mock(
            status_code=200,
            json=lambda: {
                "data": [
                    {"participants": {"data": []}},
                    {"participants": None},
                    {"participants": {"data": [{"id": "customer-id", "name": "Customer"}]}}
                ],
            },
        )

        with self.app.test_request_context("/customer/get-messenger-customer"):
            response = customers_api.get_messenger_customer.__wrapped__()

        self.assertIsNone(response.get_json()["next_cursor"])
        self.assertEqual(
            [{"id": "customer-id", "name": "Customer"}],
            response.get_json()["customers"],
        )


if __name__ == "__main__":
    unittest.main()
