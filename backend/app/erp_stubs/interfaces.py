from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any
from uuid import UUID


class ErpExtensionModule(ABC):
    """Base contract for future CampusCore ERP modules."""

    code: str
    name: str
    version: str = "0.1.0"

    @abstractmethod
    def get_capabilities(self) -> list[str]:
        raise NotImplementedError

    @abstractmethod
    def health_check(self) -> dict[str, Any]:
        raise NotImplementedError


class AttendanceEligibilityProvider(ErpExtensionModule):
    code = "attendance"
    name = "Attendance Management"

    def get_capabilities(self) -> list[str]:
        return ["daily_attendance", "exam_eligibility_percentage"]

    def health_check(self) -> dict[str, Any]:
        return {"code": self.code, "status": "PLANNED_EXTENSION"}

    def get_student_attendance_percentage(
        self, student_id: UUID, course_offering_id: UUID
    ) -> float | None:
        return None


class AdmissionOnboardingProvider(ErpExtensionModule):
    code = "admission"
    name = "Admissions & Onboarding"

    def get_capabilities(self) -> list[str]:
        return ["application_intake", "student_conversion"]

    def health_check(self) -> dict[str, Any]:
        return {"code": self.code, "status": "PLANNED_EXTENSION"}


class FeeBillingProvider(ErpExtensionModule):
    code = "fee"
    name = "Fee & Billing Management"

    def get_capabilities(self) -> list[str]:
        return ["exam_fee_clearance", "revaluation_fee_ledger"]

    def health_check(self) -> dict[str, Any]:
        return {"code": self.code, "status": "PLANNED_EXTENSION"}
