"""Builders for the audit tests: each returns a step or run that grades `valid`. `over` overrides top-level keys."""
import copy


def clean_ui_step(**over):
    step = {
        "id": "2.1", "layer": "ui", "status": "pass", "method": "asserted",
        "started": "2026-11-01T15:21:03Z", "ms": 5000,
        "checks": [{"what": "Total", "expected": "600000", "actual": "600000", "ok": True}],
        "shots": [{"src": "evidence/r1/2.1.png", "at": "2026-11-01T15:21:06Z"}],
        "http": [{"method": "POST", "url": "/api/journals", "status": 201, "ms": 80, "req": "{}", "res": "{\"id\": 4}"}],
        "contractChecked": True,
        "records": [{"label": "Journal AT-J4", "kind": "created"}],
    }
    step.update(copy.deepcopy(over))
    return step


def clean_api_step(**over):
    step = {
        "id": "1.1", "layer": "api", "status": "pass", "method": "asserted",
        "checks": [{"what": "Status", "expected": "201", "actual": "201", "ok": True}],
        "http": [{"method": "POST", "url": "/api/journals", "status": 201, "ms": 80, "req": "{}", "res": "{\"id\": 4}"}],
        "records": [{"label": "Journal AT-J4", "kind": "created"}],
    }
    step.update(copy.deepcopy(over))
    return step


def run(**over):
    r = {"id": "r1", "started": "2026-11-01T15:20:00Z"}
    r.update(copy.deepcopy(over))
    return r
