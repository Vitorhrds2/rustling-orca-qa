import json
from pathlib import Path
from time import sleep

from orca_mcp import session_client


PREFERENCE = "global_disable_interference_travel"
root = Path.cwd()
client, _ = session_client()


def plates():
    return [
        {key: plate[key] for key in ("index", "current", "objects", "sliced")}
        for plate in client.call("plate_list")["items"]
    ]


def set_preference(value):
    return client.call("preferences_set", values={PREFERENCE: value})["changed"]


def record(label, value):
    line = f"{label} {json.dumps(value, sort_keys=True)}"
    print(line, flush=True)
    with (root / "preview-evidence" / "states.log").open("a") as log:
        log.write(line + "\n")


def verify_toggle(value):
    sliced = client.await_job(client.call("plate_slice", plates="all", preview=True), timeout=100)
    record("Slice", sliced)
    before = plates()
    record("Before", before)
    if [p["index"] for p in before] != [0, 1] or not all(p["sliced"] and p["objects"] for p in before):
        raise SystemExit("INCONCLUSIVE: two populated previews were not valid before toggling")
    change = set_preference(value)
    record("Preference change", change)
    if not any(c["key"] == PREFERENCE and c["before"] is (not value) and c["after"] is value for c in change):
        raise SystemExit("INCONCLUSIVE: preference failed to change")
    after = plates()
    record("Immediately after", after)
    sleep(2)
    stable = plates()
    record("After 2 seconds", stable)
    if any([p["index"] for p in states] != [0, 1] for states in (after, stable)):
        raise SystemExit("INCONCLUSIVE: expected the same two plates after changing the preference")
    if any(p["sliced"] for p in after + stable):
        raise SystemExit("FAIL: at least one preview remained valid when the preference changed")


set_preference(False)
opened = client.await_job(client.call("project_open", path=str(root / "multi.3mf"), discard_changes=True), timeout=45)
record("Opened", opened)
verify_toggle(True)
verify_toggle(False)
record("Result", "PASS: both previews invalidated in both directions in the same GUI process")
