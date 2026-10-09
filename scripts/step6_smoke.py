"""Local smoke test for Step 6 tool/resource infrastructure."""

from __future__ import annotations

import tempfile
from pathlib import Path

from jarvis.core import ExecutionErrorKind, ExecutionStatus
from jarvis.integrations import build_tool_environment


def main() -> None:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        sample = root / "step6.txt"
        sample.write_text("JARVIS STEP 6 OK", encoding="utf-8")

        environment = build_tool_environment(
            filesystem_root=root,
            web_allowed_hosts={"example.com"},
        )
        boundary = environment.boundary

        denied = boundary.execute_result("local-user", "file_read", {"path": "step6.txt"})
        assert denied.status is ExecutionStatus.DENIED, denied
        assert denied.error_kind is ExecutionErrorKind.PERMISSION, denied

        environment.security.allow("local-user", "read", "tool:file_read")
        allowed = boundary.execute_result("local-user", "file_read", {"path": "step6.txt"})
        assert allowed.ok, allowed
        assert allowed.value["content"] == "JARVIS STEP 6 OK", allowed

        assert boundary.can_execute("local-user", "file_read")
        assert boundary.has_adapter("file_read")
        assert boundary.has_adapter("system_info")

    print("STEP 6 SMOKE TEST: PASS")


if __name__ == "__main__":
    main()
