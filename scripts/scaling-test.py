"""Exercise the personal Compose stack via its existing gateway."""
import importlib.util
import json
import os
import subprocess
import time
import uuid
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import URLError

root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("auth_test", root / "scripts/auth-test.py")
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)
api.BASE = os.environ.get("GATEWAY_URL", "http://127.0.0.1:" + api.env.get("GATEWAY_PORT", "8080"))
compose = ("docker", "compose", "-f", "compose.yaml")


def run(*args):
    return subprocess.check_output(args, cwd=root, encoding="utf-8", errors="replace").strip()


def ids():
    return run(*compose, "ps", "-q", "product-service").splitlines()


def scale(count):
    args = (*compose, "up", "-d", "--no-deps", "--no-build", "--scale", f"product-service={count}", "product-service")
    print("$ " + " ".join(args), flush=True)
    run(*args)


def wait(label, check):
    end = time.monotonic() + 100
    attempt = 0
    while time.monotonic() < end:
        attempt += 1
        try:
            value = check()
            if value:
                print(f"READY {label}; attempts={attempt}", flush=True)
                return value
        except (URLError, TimeoutError):
            pass
        except AssertionError as error:
            if not isinstance(error.__cause__, (URLError, TimeoutError)):
                raise
        if attempt == 1 or attempt % 5 == 0:
            print(f"WAIT {label}; attempt={attempt}", flush=True)
        time.sleep(2)
    raise RuntimeError("Timed out: " + label)


def nacos():
    auth = "http://127.0.0.1:" + api.env.get("NACOS_HTTP_PORT", "8848")
    data = urlencode(dict(username="nacos", password=api.env["NACOS_PASSWORD"])).encode()
    with urlopen(Request(auth + "/nacos/v3/auth/user/login", data), timeout=6) as response:
        token = json.load(response)["accessToken"]
    return token


def registered(containers, token):
    console = "http://127.0.0.1:" + api.env.get("NACOS_CONSOLE_PORT", "18080")
    query = urlencode(dict(serviceName="product-service", groupName="PERSONAL_GROUP", namespaceId="public", pageNo=1, pageSize=100))
    with urlopen(Request(console + "/v3/console/ns/instance/list?" + query, headers={"accessToken": token}), timeout=6) as response:
        rows = json.load(response)["data"]["pageItems"]
    ips = {run("docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", cid) for cid in containers}
    healthy = [row for row in rows if row["healthy"] and row["enabled"]]
    return healthy if {row["ip"] for row in healthy} == ips else None


def main():
    if not ids():
        raise RuntimeError("Start the personal dev stack first")
    print("GATEWAY " + api.BASE, flush=True)
    admin, _ = api.login("admin", "ADMIN_PASSWORD")
    registry_token = nacos()
    tag = uuid.uuid4().hex[:8]
    scale(1)
    original, = ids()
    print("ORIGINAL CONTAINER " + original, flush=True)
    wait("original healthy registration", lambda: registered([original], registry_token))

    def read(product):
        status, data = api.call("GET", "/api/products/" + product["id"], token=admin)
        if status in (500, 502, 503, 504):
            return None
        if status != 200 or data != product:
            raise RuntimeError("Product ID or fields differ from creation response")
        return data

    def create(stage):
        body = dict(title=f"W12-{tag}-{stage}", description=f"Scaling experiment {tag}", price=25.50)
        status, data = api.call("POST", "/api/products", body, token=admin)
        if status != 201 or not data.get("id") or any(data.get(k) != v for k, v in body.items()) or data.get("status") != "AVAILABLE":
            raise RuntimeError("Product creation did not return expected data")
        print(stage + " " + json.dumps(data), flush=True)
        return data

    wait("gateway product route", lambda: api.call("GET", "/api/products", token=admin)[0] == 200)
    before = create("BASELINE")
    wait("baseline read", lambda: read(before))
    stopped = False
    try:
        scale(2)
        both = ids()
        if len(both) != 2 or original not in both:
            raise RuntimeError("Expected original and one new container")
        new, = set(both) - {original}
        rows = wait("two healthy Nacos instances", lambda: registered(both, registry_token))
        print(run(*compose, "ps", "product-service"), flush=True)
        for row in rows:
            print(f"NACOS product-service {row['ip']}:{row['port']} healthy=True enabled=True", flush=True)
        path = "/api/products/" + before["id"]
        # Use a second unique query suffix to distinguish these calls from the single-instance check.
        path += "?scaleRun=" + tag
        def double_read():
            status, data = api.call("GET", path, token=admin)
            if status in (500, 502, 503, 504):
                return None
            if status != 200 or data != before:
                raise RuntimeError("Dual-instance read mismatch")
            evidence = {}
            for cid in both:
                for line in subprocess.check_output(("docker", "logs", "--since", "10m", cid), cwd=root, encoding="utf-8", errors="replace", stderr=subprocess.DEVNULL).splitlines():
                    if 'GET "' + path + '"' in line:
                        evidence[cid] = line
            return evidence if len(evidence) == 2 else None
        for cid, line in wait("gateway GET handled by both containers", double_read).items():
            print(f"INSTANCE {cid[:12]} {line}", flush=True)
        print("$ docker stop " + original, flush=True)
        run("docker", "stop", original)
        stopped = True
        if ids() != [new]:
            raise RuntimeError("New container must be the sole running instance")
        wait("only new instance registered", lambda: registered([new], registry_token))
        print("ORIGINAL STOPPED; NEW RUNNING " + new, flush=True)
        # A single read can hit the survivor while the gateway still has stale addresses.
        stopped_at = time.monotonic()
        good_reads = 0
        def refreshed():
            nonlocal good_reads
            try:
                result = read(before)
            except AssertionError as error:
                if not isinstance(error.__cause__, (URLError, TimeoutError)):
                    raise
                result = None
            good_reads = good_reads + 1 if result else 0
            return result if good_reads >= 3 and time.monotonic() - stopped_at >= 40 else None
        print("FAILOVER READ " + json.dumps(wait("gateway refreshed (40s window, 3 consecutive successful reads)", refreshed)), flush=True)
        after = create("FAILOVER WRITE")
        wait("new instance reads its write", lambda: read(after))
        print("$ docker start " + original, flush=True)
        run("docker", "start", original)
        stopped = False
        wait("original restored and both healthy", lambda: registered(both, registry_token))
    finally:
        if stopped:
            run("docker", "start", original)
        scale(1)
    survivor, = ids()
    wait("single healthy instance", lambda: registered([survivor], registry_token))
    print(run(*compose, "ps", "product-service"), flush=True)
    for product in (before, after):
        print("SCALE-IN READ " + json.dumps(wait("read after scale-in", lambda: read(product))), flush=True)
    print("PASS ALL: dual routing, shared data, remaining-instance read/write, both records after scale-in", flush=True)


if __name__ == "__main__":
    main()
