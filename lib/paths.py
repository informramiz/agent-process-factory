"""Walk the QA lane from outcome choices. Used by tests and by humans."""
from .model import by_id


def step(m, stage_id, kind, cause=None, outcome_id=None):
    """Destination id after `kind` at the gate of `stage_id`. KeyError if none."""
    stage = by_id(m["stage"])[stage_id]
    if kind == "next":
        return stage["next"]
    gate = by_id(m["gate"])[stage["gate"]]
    for o in gate.get("outcome", []):
        if o["kind"] != kind:
            continue
        if cause and o.get("cause") != cause:
            continue
        if outcome_id and o["id"] != outcome_id:
            continue
        return o["to"]
    raise KeyError("%s has no %s outcome" % (stage_id, kind))


def walk(m, start, choices):
    """choices: list of kinds or (kind, cause) tuples. Returns the list of stages visited."""
    cur, seen = start, [start]
    for c in choices:
        kind, cause = (c, None) if isinstance(c, str) else c
        stage = by_id(m["stage"]).get(cur)
        if stage is None:
            break
        cur = step(m, cur, kind, cause)
        seen.append(cur)
    return seen
