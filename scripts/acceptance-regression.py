"""Run isolated campus-trade acceptance checks through the real gateway."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib
from threading import Barrier
import time
from uuid import UUID, uuid4

from test_stack import HANDOFF_GATEWAY, HANDOFF_PROJECT, container, docker, stopped, verify_endpoint

fixtures = importlib.import_module("compensation-test")
api = fixtures.auth
sql = fixtures.sql


def wait_for(check, label, timeout=65):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        result = check()
        if result:
            return result
        time.sleep(1)
    raise AssertionError(f"Timed out: {label}")


def new_product(admin, name):
    code, product = api.call("POST", "/api/products", {
        "title": f"{name} {uuid4().hex[:8]}", "description": "Isolated acceptance test", "price": 31,
    }, token=admin)
    api.expect(code, 201, "fresh product created")
    return str(UUID(product["id"]))


def place(product, token, profile):
    return api.call("POST", "/api/orders", {"buyerId": profile["buyerId"], "productId": product}, token=token)


def assert_state(product, state, owner):
    api.expect(sql("product-mysql", f"SELECT CONCAT(status, ':', COALESCE(reservation_id,'')) "
                   f"FROM products WHERE id='{product}';"), f"{state}:{owner}", "reservation state and owner")


def due_attempt(product, attempt):
    sql("order-mysql", f"INSERT INTO order_attempts(id, product_id, recover_after) "
        f"VALUES ('{attempt}','{product}','2020-01-01 00:00:00');")


def attempt_count(attempt):
    return sql("order-mysql", f"SELECT COUNT(*) FROM order_attempts WHERE id='{attempt}';")


def cancellation_count(product, attempt):
    return sql("product-mysql", f"SELECT COUNT(*) FROM cancelled_reservations WHERE id='{product}:{attempt}';")


def concurrency(admin, buyer):
    other = api.login("buyer2", "BUYER2_PASSWORD")
    product = new_product(admin, "Race demo")
    barrier = Barrier(2)

    def submit(account):
        barrier.wait(timeout=10)
        token, profile = account
        status, order = place(product, token, profile)
        return token, status, order

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, (buyer, other)))
    api.expect(sorted(status for _, status, _ in results), [201, 409], "only one of two buyers wins")
    token, _, order = next(result for result in results if result[1] == 201)
    order_id = str(UUID(order["id"]))
    api.expect(sql("order-mysql", f"SELECT id FROM trade_orders WHERE product_id='{product}';"),
               order_id, "one persisted order for this product")
    assert_state(product, "RESERVED", order_id)

    def lookup_notice():
        code, result = api.call("GET", f"/api/notifications/orders/{order_id}", token=token)
        api.expect(code, 200, "winning buyer can read notification")
        return result or None

    notice = wait_for(lookup_notice, "winning order notification")
    assert len(notice) == 1 and notice[0]["buyerId"] == order["buyerId"]
    api.expect(sql("notification-mysql", f"SELECT COUNT(*) FROM order_notifications WHERE order_id='{order_id}';"),
               "1", "one notification persisted for winning order")
    print("PASS ALL: concurrency")


def replay(admin, buyer):
    product = new_product(admin, "Replay demo")
    trigger = f"replay_demo_{uuid4().hex[:10]}"
    try:
        sql("order-mysql", f"""DELIMITER //
CREATE TRIGGER {trigger} BEFORE INSERT ON trade_orders FOR EACH ROW
BEGIN
  IF NEW.product_id = '{product}' THEN
    SIGNAL SQLSTATE '23000' SET MESSAGE_TEXT = 'Replay demo: forced order write failure';
  END IF;
END//
DELIMITER ;
""")
        api.expect(place(product, *buyer)[0], 409, "initial order fails after product reservation")
        assert_state(product, "AVAILABLE", "")
        old = str(UUID(sql("product-mysql", "SELECT SUBSTRING_INDEX(id, ':', -1) "
                           f"FROM cancelled_reservations WHERE id LIKE '{product}:%';")))
    finally:
        sql("order-mysql", f"DROP TRIGGER IF EXISTS {trigger};")

    code, order = place(product, *buyer)
    api.expect(code, 201, "new order reserves the product")
    new = str(UUID(order["id"]))
    assert_state(product, "RESERVED", new)
    due_attempt(product, old)
    wait_for(lambda: attempt_count(old) == "0", "scheduled replay completed")
    assert_state(product, "RESERVED", new)
    api.expect(cancellation_count(product, old), "1", "replay preserves one cancellation record")
    print("PASS ALL: old compensation replay")


def retry(admin, buyer):
    product = new_product(admin, "Retry demo")
    attempt = str(uuid4())
    order_container = container(HANDOFF_PROJECT, "order-service")
    with stopped(HANDOFF_PROJECT, "product-service"):
        sql("product-mysql", f"UPDATE products SET status='RESERVED', reservation_id='{attempt}' "
            f"WHERE id='{product}';")
        due_attempt(product, attempt)
        wait_for(lambda: f"Order compensation deferred attemptId={attempt}" in
                 docker("logs", "--since", "5m", order_container), "failed compensation logged", 45)
        api.expect(attempt_count(attempt), "1", "attempt survives failed compensation")
        api.expect(sql("order-mysql", f"SELECT recover_after > UTC_TIMESTAMP() FROM order_attempts "
                       f"WHERE id='{attempt}';"), "1", "attempt deferred to a later retry")

    wait_for(lambda: attempt_count(attempt) == "0", "automatic retry after product recovery", 100)
    assert_state(product, "AVAILABLE", "")
    api.expect(cancellation_count(product, attempt), "1", "automatic retry records cancellation")
    token, _ = buyer
    code, data = api.call("GET", f"/api/products/{product}", token=token)
    api.expect(code, 200, "product readable through restored gateway route")
    api.expect(data["status"], "AVAILABLE", "product returned to sale")
    print("PASS ALL: automatic compensation retry")


def main():
    cases = {"concurrency": concurrency, "replay": replay, "retry": retry}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=cases)
    args = parser.parse_args()
    verify_endpoint(HANDOFF_PROJECT, "gateway-service", 8080, HANDOFF_GATEWAY, 8088)
    admin, _ = api.login("admin", "ADMIN_PASSWORD")
    buyer = api.login("buyer", "BUYER_PASSWORD")
    cases[args.case](admin, buyer)


if __name__ == "__main__":
    main()
