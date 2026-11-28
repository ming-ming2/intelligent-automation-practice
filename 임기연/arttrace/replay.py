"""Project recorded LangGraph checkpoints into read-only investigation steps."""


def build_replay(history):
    by_length = {}
    for snapshot in history:
        state = snapshot.values
        trace = state.get("trace", [])
        if trace:
            # History is newest first. Retain the earliest checkpoint for each trace entry.
            by_length[len(trace)] = {
                "entry": trace[-1],
                "version": state["result_version"],
                "groups": state.get("groups", []),
                "events": state.get("events", {}),
                "selected": state.get("selected"),
                "record_keys": list(state.get("records", {})),
            }

    frames = []
    prior_events = {}
    for index in sorted(by_length):
        frame = by_length[index]
        events = frame["events"]
        frame["changes"] = {
            "added": [key for key in events if key not in prior_events],
            "updated": [
                key for key, event in events.items() if key in prior_events
                and any(value != prior_events[key].get(field) for field, value in event.items() if field != "group_revision")
            ],
            "removed": [key for key in prior_events if key not in events],
        }
        frames.append(frame)
        prior_events = events
    return frames
