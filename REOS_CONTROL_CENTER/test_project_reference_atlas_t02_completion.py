import unittest

from REOS_CONTROL_CENTER.context import (
    project_reference_atlas_t01_completion as t01,
)
from REOS_CONTROL_CENTER.context.project_reference_atlas_t02_completion import (
    check_t02_state,
    validate_t02_source_state,
)


def make_state(completed=False):
    if completed:
        t02_status = "DONE"
        t03_status = "CURRENT"
        current_subtask = "ATLAS-001-T03"
        event = {
            "type": "SUBTASK_COMPLETED",
            "payload": {"id": "ATLAS-001-T02"},
        }
    else:
        t02_status = "CURRENT"
        t03_status = "PENDING"
        current_subtask = "ATLAS-001-T02"
        event = None

    subtasks = [
        {"id": "ATLAS-001-T01", "status": "DONE"},
        {"id": "ATLAS-001-T02", "status": t02_status},
        {"id": "ATLAS-001-T03", "status": t03_status},
    ]

    gate = {
        "status": "CURRENT",
        "current_subtask": current_subtask,
        "subtasks": subtasks,
        "criteria_state": [
            {"status": "PENDING"}
            for _ in range(16)
        ],
    }

    state = {
        "execution": {
            "current_gate": "ATLAS-001",
            "current_subtask": current_subtask,
        },
        "gate_plans": {
            "ATLAS-001": gate,
        },
        "events": [],
    }

    if event is not None:
        state["events"].append(event)

    return state


class AtlasT02GuardTests(unittest.TestCase):

    def test_current_t02_state_is_accepted(self):
        check_t02_state(make_state())

    def test_t02_source_guard_does_not_reuse_t01_current_task_guard(self):
        state = make_state()

        with self.assertRaises(SystemExit) as raised:
            t01.check_state(state)

        self.assertIn(
            "ATLAS-001-T01 is no longer the current authorized subtask",
            str(raised.exception),
        )

        validate_t02_source_state(state)

    def test_t02_source_guard_rejects_t01_not_done(self):
        state = make_state()
        state["gate_plans"]["ATLAS-001"]["subtasks"][0]["status"] = "CURRENT"

        with self.assertRaises(SystemExit):
            validate_t02_source_state(state)

    def test_t02_completion_advances_to_t03(self):
        check_t02_state(
            make_state(completed=True),
            completed=True,
        )

    def test_premature_t03_activation_is_rejected(self):
        state = make_state()
        state["gate_plans"]["ATLAS-001"]["subtasks"][2]["status"] = "CURRENT"

        with self.assertRaises(SystemExit):
            check_t02_state(state)

    def test_missing_completion_event_is_rejected(self):
        state = make_state(completed=True)
        state["events"] = []

        with self.assertRaises(SystemExit):
            check_t02_state(state, completed=True)

    def test_gate_criteria_must_remain_pending(self):
        state = make_state()
        state["gate_plans"]["ATLAS-001"]["criteria_state"][0]["status"] = "VERIFIED"

        with self.assertRaises(SystemExit):
            check_t02_state(state)

    def test_t01_must_remain_done(self):
        state = make_state()
        state["gate_plans"]["ATLAS-001"]["subtasks"][0]["status"] = "CURRENT"

        with self.assertRaises(SystemExit):
            check_t02_state(state)


if __name__ == "__main__":
    unittest.main()
