import json
from pathlib import Path
from time import monotonic, sleep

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


def finish(result, seconds):
    deadline = monotonic() + seconds
    while result.get("status") in {"running", "blocked_by_dialog"}:
        if monotonic() > deadline:
            record("Unfinished job", result)
            raise SystemExit("INCONCLUSIVE: GUI job did not finish")
        if result["status"] == "blocked_by_dialog":
            dialogs = result.get("dialogs") or client.call("app_state").get("dialogs") or []
            record("Dialog", dialogs)
            if not dialogs:
                sleep(1)
                continue
            modal = dialogs[-1]
            title = modal.get("title", "")
            message = modal.get("message", "").lower()
            if title in {"Load 3MF", "Newer 3MF version"} or "unrecognized" in message:
                button = "ok"
            elif title == "Customized Preset" and all(
                name in message for name in ("bambu lab a1 mini 0.4 nozzle", "generic pla @bbl a1m")
            ):
                # This runner only previews a known fixture. It has no printer attached.
                button = "ok"
            elif "automatically fix this by clearing the rotation template" in message:
                button = "no"
            else:
                raise SystemExit("INCONCLUSIVE: unexpected GUI dialog")
            client.call("dialog_answer", dialog={"title": title}, button=button)
        result = client.call("app_wait", **{"for": "job", "job": result["job"], "timeout_s": 5})
    return result


def verify_toggle(value):
    sliced = finish(client.call("plate_slice", plates="all", preview=True), 75)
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
opened = finish(client.call("project_open", path=str(root / "multi.3mf"), discard_changes=True), 45)
record("Opened", opened)
verify_toggle(True)
verify_toggle(False)
record("Result", "PASS: both previews invalidated in both directions in the same GUI process")
