"""Run fault injection only against the dedicated local handoff Compose test stack."""
import importlib
import os
import subprocess
import time
from uuid import uuid4

PROJECT = "cyy-trade-handoff-check"
os.environ["GATEWAY_URL"] = "http://127.0.0.1:8088"
auth = importlib.import_module("auth-test")


def container(service):
    name = f"{PROJECT}-{service}-1"
    label = subprocess.check_output(
        ["docker", "inspect", "--format", '{{index .Config.Labels "com.docker.compose.project"}}', name],
        text=True,
    ).strip()
    if label != PROJECT:
        raise RuntimeError(f"Unexpected Compose project for {service}")
    return name


def sql(service, statement):
    return subprocess.run(
        ["docker", "exec", "-i", container(service), "sh", "-c",
         'export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"; exec mysql -uroot -N "$MYSQL_DATABASE"'],
        input=statement, text=True, check=True, capture_output=True,
    ).stdout.strip()


def main():
    admin, _ = auth.login("admin", "ADMIN_PASSWORD")
    buyer, user = auth.login("buyer", "BUYER_PASSWORD")

    def product():
        code, result = auth.call("POST", "/api/products",
            {"title": f"Compensation lab {uuid4().hex[:8]}", "description": "Isolated fault test", "price": 28}, admin)
        auth.expect(code, 201, "create product")
        return result["id"]

    def place(product_id):
        return auth.call("POST", "/api/orders", {"buyerId": user["buyerId"], "productId": product_id}, buyer)

    def assert_product(product_id, expected):
        code, data = auth.call("GET", f"/api/products/{product_id}", token=buyer)
        auth.expect(code, 200, "read product through gateway")
        auth.expect(data["status"], expected, f"product {expected}")

    product_id = product()
    trigger = "compensation_demo_" + uuid4().hex[:10]
    sql("order-mysql", f"""DELIMITER //
CREATE TRIGGER {trigger} BEFORE INSERT ON trade_orders FOR EACH ROW
BEGIN
  IF NEW.product_id = '{product_id}' THEN
    SIGNAL SQLSTATE '23000' SET MESSAGE_TEXT = 'Compensation demo: forced order write failure';
  END IF;
END//
DELIMITER ;
""")
    try:
        code, _ = place(product_id)
        auth.expect(code, 409, "forced order write failure reached gateway")
        assert_product(product_id, "AVAILABLE")
        auth.expect(sql("order-mysql", f"SELECT COUNT(*) FROM trade_orders WHERE product_id='{product_id}';"),
                    "0", "no committed order after failure")
        cancelled_id = sql("product-mysql",
            f"SELECT SUBSTRING_INDEX(id, ':', -1) FROM cancelled_reservations WHERE id LIKE '{product_id}:%';")
        assert len(cancelled_id) == 36
        logs = subprocess.check_output(["docker", "logs", "--tail", "180", container("order-service")],
                                       stderr=subprocess.STDOUT, encoding="utf8", errors="replace")
        assert "Compensation demo: forced order write failure" in logs and f"attemptId={cancelled_id}" in logs
        print(f"PASS  SQL trigger and compensation log match test product {product_id}, attempt {cancelled_id}")
    finally:
        sql("order-mysql", f"DROP TRIGGER IF EXISTS {trigger};")

    code, order = place(product_id)
    auth.expect(code, 201, "same product can be ordered after compensation")
    assert_product(product_id, "RESERVED")
    del_code, _ = auth.call("DELETE", f"/api/products/{product_id}/reservations", token=admin,
                            headers={"X-Reservation-Id": order["id"]})
    auth.expect(del_code, 403, "gateway blocks the internal release endpoint")

    stale_product = product()
    stale_id = str(uuid4())
    sql("product-mysql", f"UPDATE products SET status='RESERVED', reservation_id='{stale_id}' WHERE id='{stale_product}';")
    assert_product(stale_product, "RESERVED")
    sql("order-mysql", f"""INSERT INTO order_attempts(id, product_id, recover_after)
VALUES ('{stale_id}', '{stale_product}', '2020-01-01 00:00:00');""")
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if sql("order-mysql", f"SELECT COUNT(*) FROM order_attempts WHERE id='{stale_id}';") == "0":
            break
        time.sleep(1)
    else:
        raise AssertionError("scheduled compensation did not finish")
    assert_product(stale_product, "AVAILABLE")
    auth.expect(sql("product-mysql", f"SELECT COUNT(*) FROM cancelled_reservations WHERE id='{stale_product}:{stale_id}';"),
                "1", "scheduled recovery recorded the cancelled reservation")
    print("PASS ALL: SQL failure compensated, same product reordered, stale reservation recovered")


if __name__ == "__main__":
    main()
