"""Idempotent seeding of the verified Nobeth Analytics official LMS course catalog."""

from typing import Dict, List
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Course

# Verified directly from Nobeth LMS codebase (scripts/migrate_official_courses.py)
OFFICIAL_NOBETH_COURSES: List[Dict] = [
    {
        "title": "Advanced Excel & VBA",
        "slug": "advanced-excel-vba",
        "duration_text": "4 weeks",
        "level": "beginner",
        "description": (
            "Master Excel from basics to advanced analytics, including data manipulation, "
            "statistical analysis, VBA automation and business intelligence dashboards."
        ),
        "display_order": 1,
    },
    {
        "title": "SQL & Relational Databases",
        "slug": "sql-relational-databases",
        "duration_text": "6 weeks",
        "level": "beginner",
        "description": (
            "Master SQL fundamentals through advanced techniques, including database design, "
            "joins, window functions, stored procedures and query optimization."
        ),
        "display_order": 2,
    },
    {
        "title": "Data Visualization & Storytelling",
        "slug": "data-visualization-storytelling",
        "duration_text": "8 weeks",
        "level": "beginner",
        "description": (
            "Master Power BI to build data-driven narratives, dashboards and business intelligence solutions."
        ),
        "display_order": 3,
    },
    {
        "title": "Python for Data Analyst",
        "slug": "python-for-data-analyst",
        "duration_text": "12 weeks",
        "level": "beginner",
        "description": (
            "Transform into a data analyst using Python for data manipulation, analysis, "
            "visualization, statistics and end-to-end projects."
        ),
        "display_order": 4,
    },
    {
        "title": "Machine Learning with Python",
        "slug": "machine-learning-with-python",
        "duration_text": "14 weeks",
        "level": "intermediate",
        "description": (
            "Deep dive into AI and machine learning algorithms, model building, evaluation, "
            "deep learning and production deployment."
        ),
        "display_order": 5,
    },
    {
        "title": "R Programming & Statistics",
        "slug": "r-programming-statistics",
        "duration_text": "10 weeks",
        "level": "intermediate",
        "description": (
            "Statistical computing, data science fundamentals, advanced statistics, "
            "machine learning and visualization using R."
        ),
        "display_order": 6,
    },
]


def seed_official_courses(db: Session) -> int:
    """Insert verified official Nobeth courses only if missing; never overwrite admin edits."""
    existing_courses = db.execute(select(Course)).scalars().all()
    if existing_courses:
        return 0

    inserted = 0
    for item in OFFICIAL_NOBETH_COURSES:
        course = Course(
            title=item["title"],
            slug=item["slug"],
            duration_text=item["duration_text"],
            level=item["level"],
            description=item["description"],
            is_active=True,
            display_order=item["display_order"],
        )
        db.add(course)
        inserted += 1
    db.commit()
    return inserted

