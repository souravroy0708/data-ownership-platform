"""Load made-up sample data (Phase 1 uses test data only). Safe to run more than once.

    python -m scripts.seed

Creates 10 owners with 15 records (14 published summaries, 1 draft), 3 requesters, an admin,
sample files, and requests in every state (negotiating, waiting for approval, approved and
viewed, declined, access stopped) so every screen has something to show.
All people, companies and numbers are fictional.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal

from sqlalchemy import select, text

from app.core.security import hash_password
from app.db.session import dispose_engine, session_factory
from app.domain.catalog import Category, Purpose
from app.models.request import RequestScope
from app.models.user import OwnerLimits, User
from app.schemas.market import OwnerCounterIn, RequestCreate
from app.schemas.vault import RecordIn, SummaryIn
from app.services import access as access_svc
from app.services import requests as req_svc
from app.services import summaries as summary_svc
from app.services import vault as vault_svc
from app.services.codes import unique_code
from app.services.storage import S3Storage, get_storage

PASSWORD = "Demo12345!"

# (email, name, limits(min, target, purposes, max_days), records)
# record: (category, private label, private fields, public title, country, summary fields, published, file)
OWNERS = [
    (
        "owner@example.com",
        "Priya Raman",
        (40, 50, ["research", "hiring"], 30),
        [
            (
                "financial",
                "Salary history",
                {
                    "entries": "2020: 41,000\n2021: 45,500\n2022: 52,000\n2023: 58,000\n2024: 61,250",
                    "currency": "GBP",
                    "employer": "Acme Software Ltd",
                    "notes": "Base salary only, before tax.",
                },
                "Salary history",
                "UK",
                {"industry": "Software", "years": 5},
                True,
                (
                    "salary-summary.csv",
                    "text/csv",
                    b"year,base_salary_gbp,employer\n2020,41000,Acme Software\n2021,45500,Acme Software\n"
                    b"2022,52000,Acme Software\n2023,58000,Acme Software\n2024,61250,Acme Software\n",
                ),
            ),
            (
                "professional",
                "Work experience",
                {
                    "employers": "Acme Software, 2019 to now, Senior Engineer\nBeta Labs, 2016-2019, Engineer\n"
                    "Gamma Systems, 2014-2016, Graduate Engineer\nDelta Digital, 2012-2014, Intern",
                    "current_role": "Senior Software Engineer",
                    "years_experience": 12,
                    "skills": "Python, data platforms, team leadership",
                },
                "Work experience",
                "UK",
                {"industry": "Software", "seniority": "Senior", "years": 12},
                True,
                (
                    "reference-letter.txt",
                    "text/plain",
                    b"To whom it may concern,\n\nThis confirms the holder worked at Beta Labs from 2016 to 2019 "
                    b"as a Software Engineer.\n\nHR Team, Beta Labs (fictional sample)\n",
                ),
            ),
            (
                "education",
                "Degree certificates",
                {
                    "institution": "University of Leeds",
                    "qualification": "MSc",
                    "field_of_study": "Computer Science",
                    "year_completed": 2012,
                    "grade": "Distinction",
                },
                "Degree certificates",
                "UK",
                {"level": "Master", "field": "Computer science"},
                True,
                None,
            ),
        ],
    ),
    (
        "arjun@example.com",
        "Arjun Mehta",
        (35, 45, ["research", "hiring", "lending"], 45),
        [
            (
                "financial",
                "Salary and bonus",
                {
                    "entries": "2017: 14,00,000\n2018: 15,50,000\n2019: 17,00,000\n2020: 18,20,000\n2021: 21,00,000\n"
                    "2022: 24,50,000\n2023: 27,00,000\n2024: 30,00,000",
                    "currency": "INR",
                    "employer": "Lotus Fintech",
                },
                "Salary and bonus history",
                "India",
                {"industry": "Finance", "years": 8},
                True,
                None,
            ),
            (
                "professional",
                "Career history",
                {
                    "employers": "Lotus Fintech, 2019 to now\nIndus Bank Tech, 2015-2019",
                    "current_role": "Engineering Lead",
                    "years_experience": 10,
                    "skills": "Payments, Java, cloud",
                },
                "Career history",
                "India",
                {"industry": "Finance", "seniority": "Lead", "years": 10},
                True,
                None,
            ),
        ],
    ),
    (
        "sara@example.com",
        "Sara Lindqvist",
        (50, 65, ["research"], 30),
        [
            (
                "financial",
                "Income tax returns",
                {
                    "entries": "2022: 48,300\n2023: 51,900\n2024: 55,100",
                    "currency": "EUR",
                    "employer": "Self-employed designer",
                },
                "Income tax records",
                "Ireland",
                {"industry": "Media", "years": 3},
                True,
                None,
            ),
        ],
    ),
    (
        "tom@example.com",
        "Tom Becker",
        (45, 60, ["research", "hiring"], 60),
        [
            (
                "professional",
                "Engineering roles",
                {
                    "employers": "Rhein Motoren, 2009 to now\nSüd Maschinen, 2004-2009",
                    "current_role": "Plant Engineering Lead",
                    "years_experience": 20,
                    "skills": "Manufacturing systems, Lean, PLC",
                },
                "Work experience",
                "Germany",
                {"industry": "Manufacturing", "seniority": "Lead", "years": 20},
                True,
                None,
            ),
        ],
    ),
    (
        "maya@example.com",
        "Maya Okafor",
        (30, 40, ["research", "hiring"], 30),
        [
            (
                "education",
                "Bachelor degree",
                {
                    "institution": "University of Lagos",
                    "qualification": "BSc",
                    "field_of_study": "Electrical Engineering",
                    "year_completed": 2016,
                },
                "Bachelor degree",
                "Other",
                {"level": "Bachelor", "field": "Electrical engineering"},
                True,
                None,
            ),
            (
                "professional",
                "Consulting work",
                {
                    "employers": "Northbridge Consulting, 2018 to now",
                    "current_role": "Consultant",
                    "years_experience": 6,
                },
                "Consulting projects",
                "UK",
                {"industry": "Consulting", "seniority": "Mid", "years": 6},
                True,
                None,
            ),
        ],
    ),
    (
        "liam@example.com",
        "Liam Carter",
        (25, 35, ["research", "marketing"], 30),
        [
            (
                "financial",
                "Freelance income",
                {
                    "entries": "2021: 38,000\n2022: 44,500\n2023: 47,000\n2024: 52,300",
                    "currency": "USD",
                    "employer": "Various clients",
                },
                "Freelance income",
                "US",
                {"industry": "Media", "years": 4},
                True,
                None,
            ),
        ],
    ),
    (
        "ananya@example.com",
        "Ananya Iyer",
        (40, 55, ["research", "hiring", "insurance"], 30),
        [
            (
                "professional",
                "Hospital experience",
                {"employers": "City Care Hospital, 2015 to now", "current_role": "Senior Nurse", "years_experience": 9},
                "Clinical work experience",
                "India",
                {"industry": "Healthcare", "seniority": "Senior", "years": 9},
                True,
                None,
            ),
        ],
    ),
    (
        "noah@example.com",
        "Noah Tan",
        (30, 40, ["research", "hiring"], 30),
        [
            (
                "education",
                "Cloud certificates",
                {"institution": "Online", "qualification": "Cloud architect certificates", "year_completed": 2023},
                "Professional certificates",
                "Singapore",
                {"level": "Certificate", "field": "Cloud"},
                True,
                None,
            ),
            (
                "professional",
                "Software jobs",
                {
                    "employers": "Merlion Apps, 2020 to now\nStraits Tech, 2017-2020",
                    "current_role": "Backend Developer",
                    "years_experience": 7,
                    "skills": "Go, Kubernetes",
                },
                "Work experience",
                "Singapore",
                {"industry": "Software", "seniority": "Mid", "years": 7},
                True,
                None,
            ),
        ],
    ),
    (
        "emma@example.com",
        "Emma Dubois",
        (60, 80, ["research"], 14),
        [
            (
                "financial",
                "Rent payment history",
                {"entries": "2022: 14,400\n2023: 15,000\n2024: 15,600", "currency": "EUR", "employer": "Tenant record"},
                "Rent payment history",
                "France",
                {"industry": "Other", "years": 3},
                True,
                None,
            ),
        ],
    ),
    (
        "both@example.com",
        "Sam Rivera",
        (40, 50, ["research", "hiring"], 30),
        [
            (
                "education",
                "Master degree",
                {"institution": "University of Toronto", "qualification": "MBA", "year_completed": 2019},
                "MBA certificate",
                "Canada",
                {"level": "Master", "field": "Business"},
                False,
                None,
            ),  # draft on purpose
        ],
    ),
]

REQUESTERS = [
    ("buyer@example.com", "Northwind Research", "research company"),
    ("hiring@example.com", "Bluepeak Talent", "recruitment agency"),
    ("lender@example.com", "Harbour Lending", "lender"),
]


async def _user(db, email, name, *, owner=True, requester=False, org=None, admin=False, limits=None) -> User:
    user = await db.scalar(select(User).where(User.email == email))
    if user:
        return user
    user = User(
        email=email,
        password_hash=hash_password(PASSWORD),
        display_name=name,
        organisation=org,
        is_owner=owner,
        is_requester=requester,
        is_admin=admin,
        owner_code=await unique_code(db, "P"),
        requester_code=await unique_code(db, "R"),
        limits=None,
    )
    db.add(user)
    await db.flush()
    if limits:
        mn, tg, purposes, days = limits
        user.limits = OwnerLimits(
            user_id=user.id,
            min_price=Decimal(mn),
            target_price=Decimal(tg),
            allowed_purposes=purposes,
            max_days=days,
            currency="GBP",
        )
        db.add(user.limits)
        await db.flush()
    return user


async def _backdate(db, request_id, hours: float) -> None:
    """Spread sample activity over the past days so the history looks real."""
    shift = f"interval '{int(hours * 60)} minutes'"  # numeric literal built here, not user input
    for table, key in (
        ("access_requests", "id"),
        ("negotiation_messages", "request_id"),
        ("activity_events", "request_id"),
        ("access_grants", "request_id"),
    ):
        cols = ["created_at"] + (["updated_at", "decided_at"] if table == "access_requests" else [])
        sets = ", ".join(f"{c} = {c} - {shift}" for c in cols)
        await db.execute(text(f"UPDATE {table} SET {sets} WHERE {key} = :id"), {"id": request_id})  # noqa: S608


async def main() -> None:
    storage = get_storage()
    if isinstance(storage, S3Storage):
        await storage.ensure_bucket()

    async with session_factory()() as db:
        if await db.scalar(select(User.id).where(User.email == "owner@example.com")):
            print("Sample data already loaded.")
            return

        owners: dict[str, User] = {}
        summaries: dict[tuple[str, str], str] = {}  # (owner email, public title) -> summary id
        records = 0
        for email, name, limits, recs in OWNERS:
            is_both = email == "both@example.com"
            owner = await _user(
                db, email, name, requester=is_both, org="recruitment agency" if is_both else None, limits=limits
            )
            owners[email] = owner
            for category, label, fields, title, country, sfields, publish, file in recs:
                rec = await vault_svc.create_record(
                    db, owner, RecordIn(category=Category(category), label=label, fields=fields)
                )
                if file:
                    fname, ctype, data = file
                    await vault_svc.add_file(db, owner, rec, filename=fname, content_type=ctype, data=data)
                s = await summary_svc.save_draft(
                    db, owner, rec, SummaryIn(title=title, country=country, fields=sfields)
                )
                if publish:
                    await summary_svc.publish(db, owner, s)
                summaries[(email, title)] = str(s.id)
                records += 1
        await db.flush()
        # Vault activity happened "a few days ago".
        await db.execute(text("UPDATE activity_events SET created_at = created_at - interval '4 days'"))

        req = {}
        for email, name, org in REQUESTERS:
            req[email] = await _user(db, email, name, owner=False, requester=True, org=org)
        await _user(db, "admin@example.com", "Platform Admin", owner=False, admin=True)
        north, blue, harbour = req["buyer@example.com"], req["hiring@example.com"], req["lender@example.com"]
        priya = owners["owner@example.com"]

        def ask(owner_email, title, purpose, days, offer, note=None, scope=RequestScope.record):
            return RequestCreate(
                summary_id=summaries[(owner_email, title)],
                scope=scope,
                purpose=Purpose(purpose),
                requested_days=days,
                offered_price=offer,
                purpose_note=note,
            )

        # 1. Approved, and the requester has viewed it (Priya: Salary history).
        r1 = await req_svc.create_request(
            db,
            north,
            ask(
                "owner@example.com",
                "Salary history",
                "research",
                60,
                30,
                "Pay progression study for UK software roles.",
            ),
        )
        await req_svc.post_message(db, north, r1, "30 days at £45 works.")
        await req_svc.accept_terms(db, north, r1)
        await req_svc.approve(db, priya, r1)
        await db.flush()
        await access_svc.view_record(db, north, r1.record_id)
        await _backdate(db, r1.id, 26)

        # 2. Waiting for Priya's approval (Work experience, hiring).
        r2 = await req_svc.create_request(
            db,
            blue,
            ask(
                "owner@example.com",
                "Work experience",
                "hiring",
                30,
                50,
                "Background check for a senior engineering role.",
            ),
        )
        await req_svc.accept_terms(db, blue, r2)
        await _backdate(db, r2.id, 3)

        # 3. Still negotiating (Priya: Degree certificates).
        r3 = await req_svc.create_request(
            db, north, ask("owner@example.com", "Degree certificates", "research", 20, 25)
        )
        await req_svc.post_message(db, north, r3, "Could you do £35 for 20 days?")
        await _backdate(db, r3.id, 1)

        # 4. Lending is not allowed by Priya: the agent refuses; requester withdraws.
        r4 = await req_svc.create_request(db, harbour, ask("owner@example.com", "Salary history", "lending", 30, 80))
        await req_svc.withdraw(db, harbour, r4)
        await _backdate(db, r4.id, 50)

        # 5. Owner counter-offer, then approved (Arjun: Salary and bonus, lending is allowed).
        arjun = owners["arjun@example.com"]
        r5 = await req_svc.create_request(
            db,
            harbour,
            ask(
                "arjun@example.com",
                "Salary and bonus history",
                "lending",
                45,
                35,
                "Income check for a loan application.",
            ),
        )
        await req_svc.owner_counter(
            db, arjun, r5, OwnerCounterIn(price=42, days=30, message="30 days is enough for a loan check.")
        )
        await req_svc.accept_terms(db, harbour, r5)
        await req_svc.approve(db, arjun, r5)
        await _backdate(db, r5.id, 30)

        # 6. Declined (Sara: Income tax records).
        sara = owners["sara@example.com"]
        r6 = await req_svc.create_request(db, blue, ask("sara@example.com", "Income tax records", "research", 30, 50))
        await req_svc.accept_terms(db, blue, r6)
        await req_svc.decline(db, sara, r6, "I only share this with academic researchers.")
        await _backdate(db, r6.id, 72)

        # 7. Approved, viewed, then access stopped by the owner (Tom: Work experience).
        tom = owners["tom@example.com"]
        r7 = await req_svc.create_request(db, north, ask("tom@example.com", "Work experience", "research", 30, 60))
        await req_svc.accept_terms(db, north, r7)
        await req_svc.approve(db, tom, r7)
        await db.flush()
        await access_svc.view_record(db, north, r7.grants[0].record_id)
        await req_svc.stop_request(db, tom, r7)
        await _backdate(db, r7.id, 96)

        # 8. Sam (owner AND requester) asks Maya for a whole category.
        sam = owners["both@example.com"]
        r8 = await req_svc.create_request(
            db, sam, ask("maya@example.com", "Consulting projects", "hiring", 14, 40, scope=RequestScope.category)
        )
        await _backdate(db, r8.id, 5)

        await db.commit()

    await dispose_engine()
    print(f"Sample data loaded: {len(OWNERS)} owners, {records} records, {len(REQUESTERS)} requesters, 8 requests.")
    print(f"Password for every sample account: {PASSWORD}")
    print("  owner@example.com   owner: approve, stop access, history")
    print("  buyer@example.com   requester: search, negotiate, view granted data")
    print("  hiring@example.com  requester    lender@example.com  requester")
    print("  both@example.com    owner and requester    admin@example.com  admin")


if __name__ == "__main__":
    asyncio.run(main())
