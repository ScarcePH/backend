from db.models import Order
from db.database import db
from db.models import Customers, Inventory, InventoryVariation, Payment, Shipment, CheckoutSession, OrderItem
from flask import jsonify
from bot.services.messenger import send_carousel, reply
import re
from datetime import datetime
from bot.utils.date import parse_date




def save_order(checkout_session_id: str):
    session = CheckoutSession.query.get_or_404(checkout_session_id)

    if session.orders:
        return session.orders.to_dict()

    if session.status not in ("approved", "added_by_admin"):
        raise Exception("Checkout session not approved by admin")


    order = Order(
        customer_id=session.customer_id,
        checkout_session_id=session.id,
        total_price=session.total_price,
        status="confirmed"
    )

    db.session.add(order)
    db.session.flush()  

    for item in session.items_json:
        order_item = OrderItem(
            order_id=order.id,
            inventory_id=item["inventory_id"],
            variation_id=item["variation_id"],
            quantity=item["qty"],
            price_at_purchase=item["price"]
        )
        db.session.add(order_item)

        variation = InventoryVariation.query.get(item["variation_id"])
        variation.stock -= item["qty"]

    db.session.commit()

    return order.to_dict()

def get_order(sender_id):
    orders = (
        Order.query
        .join(Customers)
        .filter(Customers.sender_id == sender_id)
        .all()
    )
    result = [Order.to_dict(order) for order in orders]
    return result

def get_order_by_status(status, date_from=None, date_to=None):
    orders = (
        Order.query
        .join(Customers)
    )

    if status != 'all':
        orders = orders.filter(Order.status == status)

    if date_from and date_to:
        orders = orders.filter(
            Order.created_at.between(
                parse_date(date_from),
                parse_date(date_to, end=True)
            )
        )

    orders = orders.order_by(Order.created_at.desc())


    result = [Order.to_dict(order) for order in orders.all()]
    return result



def update_order(order_id, status, received_payment, cancel_reason, release):
    order = Order.query.get_or_404(order_id)
    payment = Payment.query.filter_by(order_id=order.id).first()
    if received_payment is not None:
        if not payment:
            payment = Payment(
                order_id=order.id,
                received_amount=received_payment,
                total_amount=order.total_price
            )
            db.session.add(payment)
        else:
            payment.received_amount = received_payment
    
    item = InventoryVariation.query.get_or_404(order.items[0].variation_id)
    if(status=='confirmed'):
        item.status = "sold"
    if(status=='cancelled' and release):
        item.status = release
    if status == 'completed':
        if not payment:
            payment = Payment(
                order_id=order.id,
                received_amount=order.total_price,
                total_amount=order.total_price,
            )
            db.session.add(payment)
        else:
            payment.received_amount = payment.total_amount

    order.status = status
    db.session.commit()
    
    notif_user = (
        Order.query
        .join(Customers)
        .filter(Order.id == order_id)
        .all()
    )

    result = [Order.to_dict(order) for order in notif_user]
    sender_id = result[0]['customer']['sender_id']
    send_carousel(sender_id, result, is_my_order=True)
    order_msg = f"Your order is scheduled for shipping." if status == 'to_ship' else f"Your order is on its way." if status == 'shipped' else status
    reply(sender_id, f"Order {order_msg}. \n {cancel_reason}")

    return jsonify({
        "message": "Order updated",
        "order_id": order.id,
        "status": order.status,
        "payment": payment.received_amount if payment else None
    })
 

def update_received_payment(order_id, received_amount):
    order = Order.query.get_or_404(order_id)
    payment = Payment.query.filter_by(order_id=order.id).first()
    if not payment:
        payment = Payment(
            order_id=order.id,
            received_amount=received_amount,
            total_amount=order.total_price,
        )
        db.session.add(payment)
    else:
        payment.received_amount = received_amount
        payment.total_amount = order.total_price

    db.session.commit()
    return payment


    
