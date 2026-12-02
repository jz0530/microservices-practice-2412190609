"""Week11: verify real RabbitMQ delivery and saved notification. No credential output."""
import base64, importlib.util, json, os, subprocess, sys, time, uuid
from pathlib import Path
from urllib.request import Request,urlopen
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("auth",ROOT/"scripts/auth-test.py")
api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)
COMPOSE=["docker","compose"]
if os.environ.get("MESSAGE_TEST_ENV","dev")=="test":
    COMPOSE += ["-p","cyy-trade-test","-f","compose.yaml","-f","compose.test.yaml"]
    api.BASE=os.environ.get("GATEWAY_URL","http://127.0.0.1:8088")
    broker=os.environ.get("RABBITMQ_API_URL","http://127.0.0.1:15682")
else:
    COMPOSE += ["-p","cyy-trade-week07","-f","compose.yaml"]
    broker=os.environ.get("RABBITMQ_API_URL","http://127.0.0.1:"+api.env.get("RABBITMQ_MANAGEMENT_PORT","15672"))
QUEUE="trade.notification.order-created"
def compose(*args):
    return subprocess.run(COMPOSE+list(args),cwd=ROOT,capture_output=True,text=True,encoding="utf-8",errors="replace",check=True).stdout
def rabbit(method,path,body=None):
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
    print("Week11 message-test | gateway="+api.BASE,flush=True)
    buyer,b=api.login("buyer","BUYER_PASSWORD");admin,_=api.login("admin","ADMIN_PASSWORD")
    buyer2,_=api.login("buyer2","BUYER2_PASSWORD")
    api.expect(api.call("GET","/api/notifications/mine")[0],401,"notification requires login")
    status,before=api.call("GET","/api/notifications/mine",token=buyer)
    api.expect(status,200,"read notifications BEFORE");assert isinstance(before,list)
    before_ids={x["eventId"] for x in before}
    print("BEFORE saved notifications="+str(len(before)),flush=True)
    q=rabbit("GET","queues/%2F/"+QUEUE)
    assert q["durable"] and q["consumers"]>=1,"Business queue not ready"
    stopped=False
    try:
        stopped=True
        compose("stop","notification-service")
        assert not compose("ps","--status","running","-q","notification-service").strip()
        print("PASS consumer stopped: order creation must not depend on notification HTTP service",flush=True)
        status,p=api.call("POST","/api/products",{"title":"Message-"+uuid.uuid4().hex[:8],"description":"Week11 async test","price":25.5},token=admin)
        api.expect(status,201,"create fresh product")
        status,order=api.call("POST","/api/orders",{"buyerId":b["buyerId"],"productId":p["id"]},token=buyer)
        api.expect(status,201,"order committed while consumer offline")
        assert order["status"]=="PENDING_PAYMENT" and order["buyerId"]==b["buyerId"] and order["productId"]==p["id"] and order["amount"]==25.5
        oid=order["id"]
        queued=poll(lambda:(lambda q:q if q.get("messages_ready",0)>=1 else None)(rabbit("GET","queues/%2F/"+QUEUE)),"message ready in broker")
        print("QUEUE "+QUEUE+" messages_ready="+str(queued["messages_ready"]),flush=True)
    finally:
        if stopped:compose("start","notification-service")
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
    logs=compose("logs","--no-color","--since","10m","order-service","notification-service")
    for marker in ("SENT OrderCreated","CONSUMED OrderCreated"):
        lines=[s for s in logs.splitlines() if marker in s and eid in s and oid in s]
        assert lines,"Missing matching "+marker
        print(lines[-1],flush=True)
    print("PASS same eventId and orderId: producer -> RabbitMQ -> consumer -> database",flush=True)
    api.expect(api.call("GET",path,token=buyer2,headers={"X-Buyer-Id":b["buyerId"]})[0],403,"other buyer cannot read notification with forged identity")
    event={"eventId":eid,"eventType":"OrderCreated","schemaVersion":1,"occurredAt":order["createdAt"],"orderId":oid,"buyerId":b["buyerId"],"productId":p["id"],"productTitle":p["title"],"amount":25.5}
    routed=rabbit("POST","exchanges/%2F/trade.order.events/publish",{"properties":{"delivery_mode":2},"routing_key":"order.created","payload":json.dumps(event),"payload_encoding":"string"})
    assert routed.get("routed") is True
    poll(lambda:"DUPLICATE OrderCreated eventId="+eid in compose("logs","--no-color","--since","5m","notification-service"),"duplicate consumed")
    status,rows=api.call("GET",path,token=buyer);assert status==200 and len(rows)==1 and rows[0]["eventId"]==eid
    print("PASS duplicate event delivered again; saved notification count remains 1",flush=True)
    # Deliberately malformed message checks bounded failure handling and dead-letter delivery.
    dead="trade.notification.order-created.dead"
    prior=rabbit("GET","queues/%2F/"+dead).get("messages",0)
    assert rabbit("POST","exchanges/%2F/trade.order.events/publish",{"properties":{"delivery_mode":2},"routing_key":"order.created","payload":"{}","payload_encoding":"string"})["routed"]
    poll(lambda:rabbit("GET","queues/%2F/"+dead).get("messages",0)>prior,"failed message moved to dead-letter queue",40)
    print("PASS invalid event rejected; dead-letter queue count increased",flush=True)
    print("PASS ALL: async order notification, correlated logs, ownership, duplicate suppression, dead-letter handling",flush=True)
if __name__=="__main__":
    try:main()
    except Exception as error:
        print("FAIL "+str(error),file=sys.stderr);sys.exit(1)
