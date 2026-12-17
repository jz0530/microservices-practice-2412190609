"""Verify a campus handoff through the gateway using fresh business records."""
from datetime import datetime, timedelta, timezone
import importlib
import time
import uuid

auth = importlib.import_module("auth-test")


def request(method, path, expected, label, body=None, token=None):
    status, data = auth.call(method, path, body=body, token=token)
    auth.expect(status, expected, label)
    return data


def main():
    admin, _ = auth.login("admin", "ADMIN_PASSWORD")
    buyer, profile = auth.login("buyer", "BUYER_PASSWORD")
    other, _ = auth.login("buyer2", "BUYER2_PASSWORD")

    def fresh_order():
        product = request(
            "POST", "/api/products", 201, "create fresh product",
            {"title": "Handoff lab " + uuid.uuid4().hex[:8], "description": "Campus handoff test", "price": 25},
            admin,
        )
        return request(
            "POST", "/api/orders", 201, "place order",
            {"buyerId": profile["buyerId"], "productId": product["id"]}, buyer,
        )

    order = fresh_order()
    url = "/api/handoffs/" + order["id"]
    request("GET", url, 401, "login required")
    appointment = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(seconds=20)
    body = {"location": "LIBRARY_GATE", "scheduledAt": appointment.isoformat()}
    request("PUT", url, 403, "other buyer cannot book the order", body, other)
    booked = request("PUT", url, 200, "buyer books a campus location", body, buyer)
    assert booked["orderId"] == order["id"] and booked["status"] == "BOOKED"
    assert booked == request("PUT", url, 200, "same booking is idempotent", body, buyer)
    request("GET", url, 403, "other buyer cannot read the handoff", token=other)
    request("POST", url + "/complete", 403, "buyer cannot approve handoff", token=buyer)
    request("POST", url + "/complete", 409, "coordinator cannot skip check-in", token=admin)
    request("POST", url + "/check-in", 409, "early check-in is denied", token=buyer)
    time.sleep(max(0, (appointment - datetime.now(timezone.utc)).total_seconds()) + 0.3)
    checked_in = request("POST", url + "/check-in", 200, "buyer checks in", token=buyer)
    assert checked_in["status"] == "CHECKED_IN"
    completed = request("POST", url + "/complete", 200, "coordinator confirms handoff", token=admin)
    assert completed["status"] == "COMPLETED" and completed["orderId"] == order["id"]
    assert completed == request("GET", url, 200, "buyer reads saved result", token=buyer)
    request("POST", url + "/cancel", 409, "completed handoff cannot be cancelled", token=buyer)
    current_order = request("GET", "/api/orders/" + order["id"], 200, "read original order", token=buyer)
    # Fulfillment completion and order payment are separate states.
    assert order["status"] == "PENDING_PAYMENT"
    auth.expect(current_order["status"], "PENDING_PAYMENT", "completed handoff leaves order payment pending")

    cancelled_url = "/api/handoffs/" + fresh_order()["id"]
    body["scheduledAt"] = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    request("PUT", cancelled_url, 200, "book second appointment", body, buyer)
    cancelled = request("POST", cancelled_url + "/cancel", 200, "cancel before arrival", token=buyer)
    assert cancelled["status"] == "CANCELLED"
    assert cancelled == request("POST", cancelled_url + "/cancel", 200, "cancel retry is idempotent", token=buyer)
    print("PASS ALL: campus booking, ownership, check-in, completion and cancellation", flush=True)


if __name__ == "__main__":
    main()
