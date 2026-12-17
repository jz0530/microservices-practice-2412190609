"""Week11: verify real RabbitMQ delivery and saved notification. No credential output."""
import base64, importlib, json, os, sys, time, uuid
from urllib.request import Request,urlopen
from test_stack import HANDOFF_PROJECT, container, docker, stopped, verify_endpoint

api = importlib.import_module("auth-test")
QUEUE = "trade.notification.order-created"


def settings():
    projects = {"dev": "cyy-trade-week07", "test": "cyy-trade-test", "handoff": HANDOFF_PROJECT}
    mode = os.environ.get("MESSAGE_TEST_ENV")
    explicit = os.environ.get("COMPOSE_PROJECT")
    if mode is not None and mode not in projects:
        raise RuntimeError("MESSAGE_TEST_ENV must be dev, test or handoff")
    project = explicit or projects[mode or "dev"]
    if project not in projects.values() or (mode == "handoff" and project != HANDOFF_PROJECT):
        raise RuntimeError("Unknown or conflicting message-test Compose project")
    if explicit and mode == "dev" and project != projects["dev"]:
        raise RuntimeError("MESSAGE_TEST_ENV=dev conflicts with COMPOSE_PROJECT")
    if explicit and mode == "test" and project == projects["dev"]:
        raise RuntimeError("MESSAGE_TEST_ENV=test conflicts with COMPOSE_PROJECT")
    dev = project == projects["dev"]
    gateway_port = int(api.env.get("GATEWAY_PORT", "8080")) if dev else 8088
    broker_port = int(api.env.get("RABBITMQ_MANAGEMENT_PORT", "15672")) if dev else 15682
    api.BASE = os.environ.get("GATEWAY_URL", f"http://127.0.0.1:{gateway_port}").rstrip("/")
    broker = os.environ.get("RABBITMQ_API_URL", f"http://127.0.0.1:{broker_port}").rstrip("/")
    verify_endpoint(project, "gateway-service", 8080, api.BASE, gateway_port)
    verify_endpoint(project, "rabbitmq", 15672, broker, broker_port)
    return project, broker


def rabbit(broker,method,path,body=None):
    credentials=(api.env["RABBITMQ_USER"]+":"+api.env["RABBITMQ_PASSWORD"]).encode()
    headers={"Authorization":"Basic "+base64.b64encode(credentials).decode(),"Content-Type":"application/json"}
    req=Request(broker+"/api/"+path,data=json.dumps(body).encode() if body is not None else None,headers=headers,method=method)
    with urlopen(req,timeout=10) as response:return json.load(response)
def poll(check,label,seconds=100):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        result=check()
        if result:return result
        time.sleep(1)
    raise AssertionError("Timed out: "+label)
def main():
    project, broker = settings()
    producer = container(project, "order-service")
    consumer = container(project, "notification-service")
    print(f"Week11 message-test | project={project} | gateway={api.BASE}", flush=True)
    buyer,b=api.login("buyer","BUYER_PASSWORD");admin,_=api.login("admin","ADMIN_PASSWORD")
    buyer2,_=api.login("buyer2","BUYER2_PASSWORD")
    api.expect(api.call("GET","/api/notifications/mine")[0],401,"notification requires login")
    status,before=api.call("GET","/api/notifications/mine",token=buyer)
    api.expect(status,200,"read notifications BEFORE");assert isinstance(before,list)
    before_ids={x["eventId"] for x in before}
    print("BEFORE saved notifications="+str(len(before)),flush=True)
    q=rabbit(broker,"GET","queues/%2F/"+QUEUE)
    assert q["durable"] and q["consumers"]>=1,"Business queue not ready"
    with stopped(project, "notification-service"):
        poll(lambda: rabbit(broker, "GET", "queues/%2F/" + QUEUE)["consumers"] == 0, "consumer disconnect")
        ready_before = rabbit(broker, "GET", "queues/%2F/" + QUEUE)["messages_ready"]
        print("PASS consumer stopped: order creation must not depend on notification HTTP service",flush=True)
        status,p=api.call("POST","/api/products",{"title":"Message-"+uuid.uuid4().hex[:8],"description":"Week11 async test","price":25.5},token=admin)
        api.expect(status,201,"create fresh product")
        status,order=api.call("POST","/api/orders",{"buyerId":b["buyerId"],"productId":p["id"]},token=buyer)
        api.expect(status,201,"order committed while consumer offline")
        assert order["status"]=="PENDING_PAYMENT" and order["buyerId"]==b["buyerId"] and order["productId"]==p["id"] and order["amount"]==25.5
        oid=order["id"]
        queued=poll(lambda:(lambda q:q if q.get("messages_ready",0)>ready_before else None)(rabbit(broker,"GET","queues/%2F/"+QUEUE)),"message ready in broker")
        print("QUEUE "+QUEUE+" messages_ready="+str(queued["messages_ready"]),flush=True)
    path="/api/notifications/orders/"+oid
    def find():
        status,rows=api.call("GET",path,token=buyer)
        if status in (500,502,503,504):return None
        assert status==200 and isinstance(rows,list),"Unexpected notification response"
        assert len(rows)<=1,"More than one notification for the fresh order"
        return rows[0] if rows else None
    notice=poll(find,"consumer persisted notification")
    assert notice["buyerId"]==b["buyerId"] and notice["orderId"]==oid and notice["eventId"] not in before_ids
    assert p["title"] in notice["message"]
    print("AFTER saved notification: "+json.dumps(notice,ensure_ascii=False),flush=True)
    eid=notice["eventId"]
    logs = docker("logs", "--since", "10m", producer) + docker("logs", "--since", "10m", consumer)
    for marker in ("SENT OrderCreated","CONSUMED OrderCreated"):
        lines=[s for s in logs.splitlines() if marker in s and eid in s and oid in s]
        assert lines,"Missing matching "+marker
        print(lines[-1],flush=True)
    print("PASS same eventId and orderId: producer -> RabbitMQ -> consumer -> database",flush=True)
    api.expect(api.call("GET",path,token=buyer2,headers={"X-Buyer-Id":b["buyerId"]})[0],403,"other buyer cannot read notification with forged identity")
    event={"eventId":eid,"eventType":"OrderCreated","schemaVersion":1,"occurredAt":order["createdAt"],"orderId":oid,"buyerId":b["buyerId"],"productId":p["id"],"productTitle":p["title"],"amount":25.5}
    routed=rabbit(broker,"POST","exchanges/%2F/trade.order.events/publish",{"properties":{"delivery_mode":2},"routing_key":"order.created","payload":json.dumps(event),"payload_encoding":"string"})
    assert routed.get("routed") is True
    poll(lambda:"DUPLICATE OrderCreated eventId="+eid in docker("logs", "--since", "5m", consumer),"duplicate consumed")
    status,rows=api.call("GET",path,token=buyer);assert status==200 and len(rows)==1 and rows[0]["eventId"]==eid
    print("PASS duplicate event delivered again; saved notification count remains 1",flush=True)
    # Deliberately malformed message checks bounded failure handling and dead-letter delivery.
    dead="trade.notification.order-created.dead"
    prior=rabbit(broker,"GET","queues/%2F/"+dead).get("messages",0)
    assert rabbit(broker,"POST","exchanges/%2F/trade.order.events/publish",{"properties":{"delivery_mode":2},"routing_key":"order.created","payload":"{}","payload_encoding":"string"})["routed"]
    poll(lambda:rabbit(broker,"GET","queues/%2F/"+dead).get("messages",0)>prior,"failed message moved to dead-letter queue",40)
    print("PASS invalid event rejected; dead-letter queue count increased",flush=True)
    print("PASS ALL: async order notification, correlated logs, ownership, duplicate suppression, dead-letter handling",flush=True)
if __name__=="__main__":
    try:main()
    except Exception as error:
        print("FAIL "+str(error),file=sys.stderr);sys.exit(1)
