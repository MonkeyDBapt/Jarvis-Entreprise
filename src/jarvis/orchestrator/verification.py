"""Deterministic verification of orchestration step results."""
from __future__ import annotations
from jarvis.verification.models import VerificationCheck, VerificationReport, VerificationSeverity, VerificationStatus

class OrchestrationVerifier:
    def verify(self, step_id: str, result: str, expected: tuple[str, ...] = ()) -> VerificationReport:
        checks = [VerificationCheck(id=f"{step_id}:non-empty", name="non-empty-result", target=step_id, category="execution", status=VerificationStatus.PASSED if result.strip() else VerificationStatus.FAILED, severity=VerificationSeverity.ERROR, expected="non-empty", observed=result)]
        for index, expected_value in enumerate(expected, 1):
            checks.append(VerificationCheck(id=f"{step_id}:contains:{index}", name="contains-expected-fragment", target=step_id, category="content", status=VerificationStatus.PASSED if expected_value in result else VerificationStatus.FAILED, severity=VerificationSeverity.ERROR, expected=expected_value, observed=result))
        return VerificationReport(id=f"verification:{step_id}", scope=step_id, checks=tuple(checks))
