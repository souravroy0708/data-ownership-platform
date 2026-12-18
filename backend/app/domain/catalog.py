"""Categories, record fields and public summary fields.

The SOW says the client supplies the final categories and fields. They live in this one
module so they can be changed without touching the vault, search or access code.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any


class Category(StrEnum):
    professional = "professional"
    financial = "financial"
    education = "education"


class Purpose(StrEnum):
    research = "research"
    hiring = "hiring"
    lending = "lending"
    insurance = "insurance"
    ai_training = "ai_training"
    marketing = "marketing"


PURPOSE_LABELS = {
    Purpose.research: "Research",
    Purpose.hiring: "Hiring",
    Purpose.lending: "Lending",
    Purpose.insurance: "Insurance",
    Purpose.ai_training: "AI training",
    Purpose.marketing: "Marketing",
}

COUNTRIES = [
    "UK",
    "US",
    "India",
    "Ireland",
    "Germany",
    "France",
    "Netherlands",
    "Canada",
    "Australia",
    "Singapore",
    "UAE",
    "Other",
]
INDUSTRIES = [
    "Software",
    "Finance",
    "Healthcare",
    "Education",
    "Retail",
    "Manufacturing",
    "Government",
    "Consulting",
    "Media",
    "Other",
]
SENIORITY = ["Entry", "Mid", "Senior", "Lead", "Executive"]
EDU_LEVELS = ["Secondary", "Diploma", "Bachelor", "Master", "Doctorate", "Certificate"]
EDU_FIELDS = [
    "Business",
    "Cloud",
    "Computer science",
    "Economics",
    "Electrical engineering",
    "Engineering",
    "Finance",
    "Arts",
    "Law",
    "Mathematics",
    "Medicine",
    "Nursing",
    "Science",
    "Other",
]

# Public summary titles are chosen from these lists, never typed. A blocklist cannot catch every
# script, spelling or disguise of a name or phone number; an allowlist can (SOW: fixed fields).
SUMMARY_TITLES: dict[str, list[str]] = {
    "professional": [
        "Work experience",
        "Career history",
        "Clinical work experience",
        "Consulting projects",
        "Employment references",
        "Project portfolio",
        "Freelance work",
    ],
    "financial": [
        "Salary history",
        "Salary and bonus history",
        "Bonus history",
        "Income tax records",
        "Freelance income",
        "Rent payment history",
        "Bank statements",
        "Pension contributions",
    ],
    "education": [
        "Degree certificates",
        "Bachelor degree",
        "Master degree",
        "MBA certificate",
        "Doctorate",
        "Professional certificates",
        "School certificates",
        "Transcripts",
    ],
}

# Private record fields (encrypted). type: text | textarea | number | select
# Optional: min / max for numbers ("current_year" resolves at runtime); format for text checks.
RECORD_FIELDS: dict[Category, list[dict[str, Any]]] = {
    Category.professional: [
        {"key": "employers", "label": "Employers and dates", "type": "textarea", "required": True},
        {"key": "current_role", "label": "Current role", "type": "text"},
        {"key": "years_experience", "label": "Years of experience", "type": "number", "min": 0, "max": 70},
        {"key": "skills", "label": "Key skills", "type": "text"},
        {"key": "notes", "label": "Notes", "type": "textarea"},
    ],
    Category.financial: [
        {
            "key": "entries",
            "label": "Entries (one per line, e.g. 2023: 54,000)",
            "type": "textarea",
            "required": True,
            "format": "year_amount_lines",
        },
        {"key": "currency", "label": "Currency", "type": "select", "options": ["GBP", "USD", "EUR", "INR"]},
        {"key": "employer", "label": "Employer or source", "type": "text"},
        {"key": "notes", "label": "Notes", "type": "textarea"},
    ],
    Category.education: [
        {"key": "institution", "label": "Institution", "type": "text", "required": True},
        {"key": "qualification", "label": "Qualification", "type": "text", "required": True},
        {"key": "field_of_study", "label": "Field of study", "type": "text"},
        {"key": "year_completed", "label": "Year completed", "type": "number", "min": 1950, "max": "current_year"},
        {"key": "grade", "label": "Grade", "type": "text"},
    ],
}

# Public summary: fixed fields per category, in addition to the title and country.
SUMMARY_FIELDS: dict[Category, list[dict[str, Any]]] = {
    Category.professional: [
        {"key": "industry", "label": "Industry", "type": "select", "options": INDUSTRIES, "required": True},
        {"key": "seniority", "label": "Seniority", "type": "select", "options": SENIORITY, "required": True},
        {"key": "years", "label": "Years covered", "type": "number", "required": True, "min": 1, "max": 60},
    ],
    Category.financial: [
        {"key": "industry", "label": "Industry", "type": "select", "options": INDUSTRIES, "required": True},
        {"key": "years", "label": "Years covered", "type": "number", "required": True, "min": 1, "max": 60},
    ],
    Category.education: [
        {"key": "level", "label": "Level", "type": "select", "options": EDU_LEVELS, "required": True},
        {"key": "field", "label": "Field", "type": "select", "options": EDU_FIELDS, "required": True},
        {"key": "years", "label": "Years covered", "type": "number", "min": 1, "max": 60},
    ],
}


def current_year() -> int:
    from datetime import UTC, datetime

    return datetime.now(UTC).year


def _resolve(field: dict[str, Any]) -> dict[str, Any]:
    """Replace symbolic limits (max: "current_year") with numbers."""
    return {k: (current_year() if v == "current_year" else v) for k, v in field.items()}


def record_field_spec(category: Category) -> dict[str, dict[str, Any]]:
    return {f["key"]: _resolve(f) for f in RECORD_FIELDS[category]}


def catalog_payload() -> dict[str, Any]:
    from app.core.config import get_settings

    return {
        "categories": [
            {
                "key": c.value,
                "label": c.value.capitalize(),
                "record_fields": [_resolve(f) for f in RECORD_FIELDS[c]],
                "summary_fields": SUMMARY_FIELDS[c],
                "summary_titles": SUMMARY_TITLES[c.value],
            }
            for c in Category
        ],
        "purposes": [{"key": p.value, "label": PURPOSE_LABELS[p]} for p in Purpose],
        "countries": COUNTRIES,
        "industries": INDUSTRIES,
        "max_upload_mb": get_settings().max_upload_mb,
    }
