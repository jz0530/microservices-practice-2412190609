"""Verify Docker Compose ownership and loopback bindings before tests mutate a stack."""
import json
import subprocess
from contextlib import contextmanager
from urllib.parse import urlsplit

HANDOFF_PROJECT = "cyy-trade-handoff-check"
HANDOFF_GATEWAY = "http://127.0.0.1:8088"


def docker(*args, timeout=40):
    result = subprocess.run(["docker", *args], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=timeout)
    if result.returncode:
        raise RuntimeError(f"Docker {args[0]} failed (exit {result.returncode})")
    return result.stdout


def container(project, service):
    ids = docker("ps", "-q", "--filter", f"label=com.docker.compose.project={project}",
                 "--filter", f"label=com.docker.compose.service={service}").split()
    if len(ids) != 1:
        raise RuntimeError(f"Expected one running {service} container in {project}, found {len(ids)}")
    return ids[0]


def is_running(container_id):
    return docker("inspect", "--format", "{{.State.Running}}", container_id).strip() == "true"


def verify_endpoint(project, service, container_port, url, expected_port):
    target = urlsplit(url)
    if (target.scheme != "http" or target.hostname not in ("127.0.0.1", "localhost")
            or target.username is not None or target.password is not None
            or target.path not in ("", "/") or target.query or target.fragment
            or target.port != expected_port):
        raise RuntimeError(f"{service} requires a local HTTP URL on port {expected_port}")
    instance = container(project, service)
    bindings = json.loads(docker("inspect", "--format", "{{json .NetworkSettings.Ports}}", instance))
    published = bindings.get(f"{container_port}/tcp") or []
    if not any(binding["HostIp"] in ("127.0.0.1", "0.0.0.0")
               and int(binding["HostPort"]) == expected_port for binding in published):
        raise RuntimeError(f"{service} in {project} does not publish the expected port {expected_port}")
    return instance


@contextmanager
def stopped(project, service):
    instance = container(project, service)
    try:
        docker("stop", instance)
        if is_running(instance):
            raise RuntimeError(f"{service} was not stopped")
        yield
    finally:
        # Restart the exact container selected before stop, even if the stop command itself failed.
        if not is_running(instance):
            docker("start", instance)
        if not is_running(instance):
            raise RuntimeError(f"{service} did not resume in {project}")
        print(f"PASS {service} running again in {project}", flush=True)
