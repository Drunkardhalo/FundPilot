from __future__ import annotations

from copy import deepcopy
from typing import Any, MutableMapping


FORM_STATE_KEY = "form_state"
UNDO_STACK_KEY = "undo_stack"
SUBMIT_LOCK_KEY = "submit_lock"


class StateManager:
    def __init__(self, state: MutableMapping[str, Any]):
        self.state = state
        self.state.setdefault(FORM_STATE_KEY, {})
        self.state.setdefault(UNDO_STACK_KEY, [])
        self.state.setdefault(SUBMIT_LOCK_KEY, False)

    @property
    def form_state(self) -> dict[str, Any]:
        return self.state.setdefault(FORM_STATE_KEY, {})

    def snapshot_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        current = deepcopy(payload)
        self.state["last_submit_payload"] = current
        return current

    def validate_submit_payload(self, payload: dict[str, Any]) -> tuple[bool, str]:
        code = str(payload.get("code") or "").strip()
        if not code:
            return False, "请填写基金代码或从OCR选择"
        return True, ""

    def acquire_submit_lock(self) -> bool:
        if self.state.get(SUBMIT_LOCK_KEY):
            return False
        self.state[SUBMIT_LOCK_KEY] = True
        return True

    def release_submit_lock(self) -> None:
        self.state[SUBMIT_LOCK_KEY] = False

    def clear_form_state(self, prefixes: tuple[str, ...] = ("confirm_",)) -> None:
        self.state[FORM_STATE_KEY] = {}
        for key in list(self.state.keys()):
            if any(str(key).startswith(prefix) for prefix in prefixes):
                self.state.pop(key, None)

    def push_undo(self, key: str, value: Any, *, limit: int = 20) -> None:
        stack = self.state.setdefault(UNDO_STACK_KEY, [])
        stack.append({"key": key, "value": deepcopy(value)})
        if len(stack) > limit:
            del stack[:-limit]

    def pop_undo(self) -> dict[str, Any] | None:
        stack = self.state.setdefault(UNDO_STACK_KEY, [])
        if not stack:
            return None
        return stack.pop()

    def reset_after_submit(self) -> None:
        self.clear_form_state()
        self.state["confirm_form_blank_mode"] = True
        self.state["force_blank_confirm_form"] = True
        self.release_submit_lock()


def get_state_manager(state: MutableMapping[str, Any]) -> StateManager:
    return StateManager(state)
