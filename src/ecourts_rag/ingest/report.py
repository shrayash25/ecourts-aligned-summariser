"""Validation report (R1). Every problem found in a case package becomes one Issue."""

from dataclasses import asdict, dataclass, field
from typing import Literal

Severity = Literal["error", "warning"]


@dataclass(frozen=True)
class Issue:
    case_id: str
    severity: Severity
    field: str
    message: str


@dataclass
class Report:
    issues: list[Issue] = field(default_factory=list)

    def add(self, case_id: str, severity: Severity, field_name: str, message: str) -> None:
        self.issues.append(Issue(case_id, severity, field_name, message))

    def errors_for(self, case_id: str) -> list[Issue]:
        return [i for i in self.issues if i.case_id == case_id and i.severity == "error"]

    def has_errors(self, case_id: str) -> bool:
        return bool(self.errors_for(case_id))

    def extend(self, other: "Report") -> None:
        self.issues.extend(other.issues)

    def to_dict(self) -> dict[str, list[dict[str, str]]]:
        return {"issues": [asdict(i) for i in self.issues]}
