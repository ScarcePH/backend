import unittest
from unittest.mock import patch

from flask import Flask
from flask_jwt_extended import JWTManager, create_access_token

from api.orders import orders_bp
from db.database import db
from db.models import Customers, Inventory, InventoryVariation, Order, OrderItem, Payment
from db.repository.order import update_order


class OrderStatusPaymentTestCase(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            SQLALCHEMY_DATABASE_URI="sqlite://",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
            JWT_SECRET_KEY="test-secret-that-is-at-least-thirty-two-bytes",
            TESTING=True,
        )
        db.init_app(self.app)
        JWTManager(self.app)
        self.app.register_blueprint(orders_bp, url_prefix="/api")
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()

        variation = InventoryVariation(
            condition="New",
            price=100,
            size="9",
            status="sold",
            stock=0,
        )
        inventory = Inventory(
            name="Test shoe",
            category="janoski",
            variations=[variation],
        )
        customer = Customers(sender_id="test-sender", name="Test customer")
        self.order = Order(
            customer=customer,
            total_price=100,
            status="confirmed",
            items=[
                OrderItem(
                    inventory=inventory,
                    variation=variation,
                    quantity=1,
                    price_at_purchase=100,
                )
            ],
        )
        self.payment = Payment(
            order=self.order,
            received_amount=25,
            total_amount=100,
        )
        db.session.add(self.order)
        db.session.commit()

        token = create_access_token(
            identity="admin",
            additional_claims={"role": "super_admin"},
        )
        self.client = self.app.test_client()
        self.headers = {"Authorization": f"Bearer {token}"}

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def test_admin_can_edit_received_payment(self):
        response = self.client.post(
            "/api/orders/update-payment",
            json={"order_id": self.order.id, "received_amount": 42.5},
            headers=self.headers,
        )

        self.assertEqual(200, response.status_code)
        self.assertEqual(42.5, response.json["payment"]["received_amount"])
        self.assertEqual(100.0, response.json["payment"]["total_amount"])
        self.assertEqual(42.5, Payment.query.filter_by(order_id=self.order.id).one().received_amount)

    def test_admin_payment_edit_creates_payment_when_missing(self):
        db.session.delete(self.payment)
        db.session.commit()

        response = self.client.post(
            "/api/orders/update-payment",
            json={"order_id": self.order.id, "received_amount": 10},
            headers=self.headers,
        )

        self.assertEqual(200, response.status_code)
        payment = Payment.query.filter_by(order_id=self.order.id).one()
        self.assertEqual(10, payment.received_amount)
        self.assertEqual(100, payment.total_amount)

    def test_admin_payment_edit_rejects_negative_or_fractional_cent_values(self):
        for amount in ("-1", "1.001", "NaN"):
            with self.subTest(amount=amount):
                response = self.client.post(
                    "/api/orders/update-payment",
                    json={"order_id": self.order.id, "received_amount": amount},
                    headers=self.headers,
                )
                self.assertEqual(422, response.status_code)

        self.assertEqual(25, Payment.query.filter_by(order_id=self.order.id).one().received_amount)

    def test_admin_payment_edit_rejects_fractional_order_ids(self):
        response = self.client.post(
            "/api/orders/update-payment",
            json={"order_id": 1.5, "received_amount": 10},
            headers=self.headers,
        )

        self.assertEqual(422, response.status_code)

    def test_fulfillment_status_updates_preserve_received_payment(self):
        with patch("db.repository.order.send_carousel"), patch("db.repository.order.reply"):
            for status in ("to_ship", "shipped"):
                update_order(self.order.id, status, None, None, None)
                self.assertEqual(status, self.order.status)
                self.assertEqual(
                    25,
                    Payment.query.filter_by(order_id=self.order.id).one().received_amount,
                )


if __name__ == "__main__":
    unittest.main()
