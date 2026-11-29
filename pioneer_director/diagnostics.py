"""Compact worker error messages; full tracebacks remain in the log."""
import re


def worker_error_summary(output: str) -> str:
    clean = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", output)
    lines = [line.strip() for line in clean.splitlines() if line.strip()]
    if not lines:
        return "Worker produced no output."
    detail = next((line for line in reversed(lines) if line.startswith("error:")), lines[-1])
    if len(detail) > 350:
        detail = detail[:140] + " … " + detail[-200:]
    return detail
