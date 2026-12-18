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

# Private record fields (encrypted). type: text | textarea | number | select
RECORD_FIELDS: dict[Category, list[dict[str, Any]]] = {
    Category.professional: [
        {"key": "employers", "label": "Employers and dates", "type": "textarea", "required": True},
        {"key": "current_role", "label": "Current role", "type": "text"},
        {"key": "years_experience", "label": "Years of experience", "type": "number"},
        {"key": "skills", "label": "Key skills", "type": "text"},
        {"key": "notes", "label": "Notes", "type": "textarea"},
    ],
    Category.financial: [
        {"key": "entries", "label": "Entries (one per line, e.g. 2023: 54,000)", "type": "textarea", "required": True},
        {"key": "currency", "label": "Currency", "type": "select", "options": ["GBP", "USD", "EUR", "INR"]},
        {"key": "employer", "label": "Employer or source", "type": "text"},
        {"key": "notes", "label": "Notes", "type": "textarea"},
    ],
    Category.education: [
        {"key": "institution", "label": "Institution", "type": "text", "required": True},
        {"key": "qualification", "label": "Qualification", "type": "text", "required": True},
        {"key": "field_of_study", "label": "Field of study", "type": "text"},
        {"key": "year_completed", "label": "Year completed", "type": "number"},
        {"key": "grade", "label": "Grade", "type": "text"},
    ],
}

# Public summary: fixed fields per category (in addition to title + country).
SUMMARY_FIELDS: dict[Category, list[dict[str, Any]]] = {
    Category.professional: [
        {"key": "industry", "label": "Industry", "type": "select", "options": INDUSTRIES},
        {"key": "seniority", "label": "Seniority", "type": "select", "options": SENIORITY},
        {"key": "years", "label": "Years covered", "type": "number"},
    ],
    Category.financial: [
        {"key": "industry", "label": "Industry", "type": "select", "options": INDUSTRIES},
        {"key": "years", "label": "Years covered", "type": "number"},
    ],
    Category.education: [
        {"key": "level", "label": "Level", "type": "select", "options": EDU_LEVELS},
        {"key": "field", "label": "Field", "type": "text"},
        {"key": "years", "label": "Years covered", "type": "number"},
    ],
}


def catalog_payload() -> dict[str, Any]:
    return {
        "categories": [
            {
                "key": c.value,
                "label": c.value.capitalize(),
                "record_fields": RECORD_FIELDS[c],
                "summary_fields": SUMMARY_FIELDS[c],
            }
            for c in Category
        ],
        "purposes": [{"key": p.value, "label": PURPOSE_LABELS[p]} for p in Purpose],
        "countries": COUNTRIES,
        "industries": INDUSTRIES,
    }
