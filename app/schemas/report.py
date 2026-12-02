"""Reporting schemas."""

from typing import List, Optional
from pydantic import BaseModel


class CourseBreakdownItem(BaseModel):
    course_id: int
    course_title: str
    total_leads: int
    enrolled_leads: int
    conversion_rate: float


class SourceBreakdownItem(BaseModel):
    source: str
    total_leads: int
    enrolled_leads: int
    conversion_rate: float


class ReportSummaryResponse(BaseModel):
    period: str
    period_label: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    total_leads: int
    new_leads: int
    contacted_leads: int
    interested_leads: int
    enrolled_leads: int
    lost_leads: int
    archived_leads: int
    followups_due: int
    conversion_rate: float
    conversion_formula_note: str
    by_course: List[CourseBreakdownItem]
    by_source: List[SourceBreakdownItem]

