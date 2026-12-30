"""Deterministic synthetic sample data. Not real people, companies, or results."""

from __future__ import annotations

import csv
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path


AS_OF = datetime(2026, 12, 15, 18, 0, tzinfo=timezone.utc)

ACCOUNTS = [
    ("ACC-001", "Northwind Analytics", "northwind-analytics.example", "Software", "1001-5000", "250M-1B", "NA", "Enterprise", "Tier 1", "yes"),
    ("ACC-002", "Helios Freight", "helios-freight.example", "Logistics", "1001-5000", "1B+", "NA", "Enterprise", "Tier 1", "yes"),
    ("ACC-003", "Pinnacle Health Systems", "pinnacle-health.example", "Healthcare", "5000+", "1B+", "NA", "Enterprise", "Tier 1", "no"),
    ("ACC-004", "Cobalt Ledger", "cobalt-ledger.example", "Financial Services", "201-1000", "50-250M", "NA", "Mid-Market", "Tier 2", "yes"),
    ("ACC-005", "Atlas Manufacturing", "atlas-mfg.example", "Manufacturing", "1001-5000", "250M-1B", "NA", "Enterprise", "Tier 2", "no"),
    ("ACC-006", "Brightline Retail", "brightline-retail.example", "Retail", "201-1000", "50-250M", "NA", "Mid-Market", "Tier 3", "no"),
    ("ACC-007", "Kepler Software", "kepler-software.example", "Software", "201-1000", "50-250M", "EMEA", "Mid-Market", "Tier 2", "yes"),
    ("ACC-008", "Sable Bank", "sable-bank.example", "Financial Services", "5000+", "1B+", "EMEA", "Enterprise", "Tier 1", "no"),
    ("ACC-009", "Orchid Clinics", "orchid-clinics.example", "Healthcare", "51-200", "10-50M", "EMEA", "Mid-Market", "Tier 3", "unknown"),
    ("ACC-010", "Nimbus Logistics", "nimbus-logistics.example", "Logistics", "201-1000", "50-250M", "APAC", "Mid-Market", "Tier 2", "yes"),
    ("ACC-011", "Redwood Industrial", "redwood-industrial.example", "Manufacturing", "1001-5000", "250M-1B", "APAC", "Enterprise", "Tier 2", "no"),
    ("ACC-012", "Lumen Education Group", "lumen-edu.example", "Education", "201-1000", "10-50M", "NA", "Mid-Market", "", "no"),
    ("ACC-013", "Vesper Payments", "vesper-payments.example", "Financial Services", "51-200", "10-50M", "NA", "Mid-Market", "Tier 2", "no"),
    ("ACC-014", "Quarry Cloud", "quarry-cloud.example", "Software", "51-200", "10-50M", "LATAM", "Mid-Market", "", "unknown"),
    ("ACC-015", "Harbor Mutual", "harbor-mutual.example", "Financial Services", "1001-5000", "1B+", "NA", "Enterprise", "Tier 1", "yes"),
    ("ACC-016", "Fieldstone Foods", "fieldstone-foods.example", "Manufacturing", "201-1000", "50-250M", "NA", "Mid-Market", "Tier 3", "no"),
    ("ACC-017", "Aperture Devices", "aperture-devices.example", "Software", "201-1000", "50-250M", "EMEA", "Enterprise", "Tier 2", "no"),
    ("ACC-018", "Summit Care Network", "summit-care.example", "Healthcare", "1001-5000", "250M-1B", "NA", "Enterprise", "Tier 2", "yes"),
]

FIRST = ["Ava", "Noah", "Mia", "Liam", "Zoe", "Ethan", "Ivy", "Owen", "Nina", "Leo", "Ruby", "Joel"]
LAST = ["Brooks", "Patel", "Nguyen", "Khan", "Silva", "Murphy", "Adler", "Cho", "Bennett", "Rossi"]
TITLES = [
    ("Chief Revenue Officer", "C-Level", "Economic Buyer"),
    ("VP Marketing", "VP", "Economic Buyer"),
    ("Director of Demand Generation", "Director", "Champion"),
    ("Marketing Operations Manager", "Manager", "Technical Evaluator"),
    ("Campaign Specialist", "Individual Contributor", "End User"),
    ("Solutions Architect", "Individual Contributor", "Technical Evaluator"),
    ("Procurement Lead", "Manager", "Influencer"),
]
ACTIVITY_TYPES = ["web_visit", "content_download", "webinar_attend", "event_attend", "demo_request"]


def _write(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def generate_sample_data(out_dir: str | Path, seed: int = 42) -> list[str]:
    rng = random.Random(seed)
    out = Path(out_dir)
    accounts = []
    for row in ACCOUNTS:
        intent_as_of = ""
        if row[9] == "yes":
            intent_as_of = (AS_OF - timedelta(days=rng.randint(1, 10))).strftime("%Y-%m-%dT%H:%M:%SZ")
        accounts.append(
            {
                "account_id": row[0],
                "account_name": row[1],
                "domain": row[2],
                "industry": row[3],
                "employee_band": row[4],
                "revenue_band": row[5],
                "region": row[6],
                "segment": row[7],
                "abm_tier": row[8],
                "intent_surge": row[9],
                "intent_as_of": intent_as_of,
            }
        )

    leads = []
    activities = []
    lead_n = 1
    act_n = 1

    def add_lead(**kwargs):
        nonlocal lead_n
        lead_id = f"L-{lead_n:03d}"
        lead_n += 1
        base = {
            "lead_id": lead_id,
            "first_name": rng.choice(FIRST),
            "last_name": rng.choice(LAST),
            "email": "",
            "title": "",
            "seniority": "",
            "persona": "",
            "company_name": "",
            "website": "",
            "industry": "",
            "employee_band": "",
            "revenue_band": "",
            "region": "",
            "segment": "",
            "created_at": "",
            "unsubscribed": "false",
            "email_status": "valid",
        }
        base.update(kwargs)
        leads.append(base)
        return lead_id

    def add_activity(lead_id: str, activity_type: str, days_ago: int) -> None:
        nonlocal act_n
        activities.append(
            {
                "activity_id": f"A-{act_n:04d}",
                "lead_id": lead_id,
                "activity_type": activity_type,
                "activity_at": (AS_OF - timedelta(days=days_ago, hours=rng.randint(0, 12))).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "detail": activity_type.replace("_", " "),
            }
        )
        act_n += 1

    # Core matched leads across accounts, with mixed engagement recency.
    for account in accounts:
        contact_count = 4 if account["account_id"] in {"ACC-001", "ACC-002", "ACC-004", "ACC-015"} else (
            3 if account["account_id"] in {"ACC-003", "ACC-007", "ACC-010", "ACC-018"} else 1
        )
        for _ in range(contact_count):
            title, seniority, persona = rng.choice(TITLES)
            local = f"{rng.choice(FIRST).lower()}.{rng.choice(LAST).lower()}{lead_n}"
            created_days = rng.choice([0, 0, 0, 1, 1, 2])
            lead_id = add_lead(
                email=f"{local}@{account['domain']}",
                title=title,
                seniority=seniority,
                persona=persona,
                company_name=account["account_name"],
                website=f"https://www.{account['domain']}",
                industry=account["industry"] if rng.random() > 0.12 else "",
                employee_band=account["employee_band"] if rng.random() > 0.10 else "",
                revenue_band=account["revenue_band"] if rng.random() > 0.10 else "",
                region=account["region"],
                segment=account["segment"],
                created_at=(AS_OF - timedelta(days=created_days, hours=rng.randint(1, 20))).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
            )
            activity_count = rng.randint(1, 4) if account["abm_tier"] in {"Tier 1", "Tier 2"} else rng.randint(0, 2)
            for _ in range(activity_count):
                add_activity(lead_id, rng.choice(ACTIVITY_TYPES), rng.choice([1, 2, 4, 8, 16, 40, 70]))
            if account["abm_tier"] == "Tier 1" and rng.random() > 0.55:
                add_activity(lead_id, "demo_request", rng.choice([0, 1, 3]))

    # Fuzzy company-name match: personal email, no website, close company name.
    lead_id = add_lead(
        first_name="Hannah",
        last_name="Cole",
        email="hannah.cole@gmail.com",
        title="VP Marketing",
        seniority="VP",
        persona="Champion",
        company_name="Cobalt Ledger Inc",
        industry="Financial Services",
        employee_band="201-1000",
        revenue_band="50-250M",
        region="NA",
        segment="Mid-Market",
        created_at=(AS_OF - timedelta(hours=10)).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    add_activity(lead_id, "content_download", 2)
    add_activity(lead_id, "webinar_attend", 5)

    # Edge cases for quality, negative scoring, unmatched, and missing fields.
    edge_cases = [
        dict(email="dup.one@cobalt-ledger.example", company_name="Cobalt Ledger", website="https://cobalt-ledger.example",
             title="Director of Demand Generation", seniority="Director", persona="Champion",
             industry="Financial Services", employee_band="201-1000", revenue_band="50-250M",
             region="NA", segment="Mid-Market", created_at=(AS_OF - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ")),
        dict(email="dup.one@cobalt-ledger.example", company_name="Cobalt Ledger", website="https://cobalt-ledger.example",
             title="Director of Demand Generation", seniority="Director", persona="Champion",
             industry="Financial Services", employee_band="201-1000", revenue_band="50-250M",
             region="NA", segment="Mid-Market", created_at=(AS_OF - timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M:%SZ")),
        dict(email="alex.student@rivalstack.example", company_name="Rivalstack", website="https://rivalstack.example",
             title="Marketing Intern", seniority="Individual Contributor", persona="Student",
             industry="Software", employee_band="51-200", revenue_band="10-50M",
             region="NA", segment="Mid-Market", created_at=(AS_OF - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")),
        dict(email="pat.lee@yahoo.com", company_name="", website="",
             title="Campaign Specialist", seniority="Individual Contributor", persona="End User",
             industry="", employee_band="", revenue_band="",
             region="NA", segment="Mid-Market", created_at=(AS_OF - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")),
        dict(email="", company_name="Unknown Co", website="",
             title="", seniority="", persona="",
             industry="", employee_band="", revenue_band="",
             region="", segment="", created_at=""),
        dict(email="morgan.unsub@vesper-payments.example", company_name="Vesper Payments",
             website="https://vesper-payments.example", title="VP Marketing", seniority="VP", persona="Economic Buyer",
             industry="Financial Services", employee_band="51-200", revenue_band="10-50M",
             region="NA", segment="Mid-Market", unsubscribed="true",
             created_at=(AS_OF - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")),
        dict(email="bounce.case@brightline-retail.example", company_name="Brightline Retail",
             website="https://brightline-retail.example", title="Marketing Operations Manager",
             seniority="Manager", persona="Technical Evaluator", industry="Retail",
             employee_band="201-1000", revenue_band="50-250M", region="NA", segment="Mid-Market",
             email_status="bounced",
             created_at=(AS_OF - timedelta(days=4)).strftime("%Y-%m-%dT%H:%M:%SZ")),
        dict(email="latam.lead@quarry-cloud.example", company_name="Quarry Cloud",
             website="https://quarry-cloud.example", title="Director of Demand Generation",
             seniority="Director", persona="Champion", industry="Software",
             employee_band="51-200", revenue_band="10-50M", region="LATAM", segment="Mid-Market",
             created_at=(AS_OF - timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M:%SZ")),
        dict(email="fresh.sal@harbor-mutual.example", company_name="Harbor Mutual",
             website="https://www.harbor-mutual.example/about", title="Chief Revenue Officer",
             seniority="C-Level", persona="Economic Buyer", industry="Financial Services",
             employee_band="1001-5000", revenue_band="1B+", region="NA", segment="Enterprise",
             created_at=(AS_OF - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")),
    ]
    for case in edge_cases:
        lead_id = add_lead(**case)
        if case.get("email") == "fresh.sal@harbor-mutual.example":
            add_activity(lead_id, "demo_request", 0)
            add_activity(lead_id, "event_attend", 2)
            add_activity(lead_id, "content_download", 1)
        elif case.get("email") == "latam.lead@quarry-cloud.example":
            add_activity(lead_id, "demo_request", 1)
            add_activity(lead_id, "content_download", 2)
            add_activity(lead_id, "webinar_attend", 3)
        elif case.get("email"):
            add_activity(lead_id, "web_visit", 3)

    account_fields = [
        "account_id", "account_name", "domain", "industry", "employee_band", "revenue_band",
        "region", "segment", "abm_tier", "intent_surge", "intent_as_of",
    ]
    lead_fields = [
        "lead_id", "first_name", "last_name", "email", "title", "seniority", "persona",
        "company_name", "website", "industry", "employee_band", "revenue_band", "region",
        "segment", "created_at", "unsubscribed", "email_status",
    ]
    activity_fields = ["activity_id", "lead_id", "activity_type", "activity_at", "detail"]
    paths = [
        out / "sample_accounts.csv",
        out / "sample_leads.csv",
        out / "sample_activities.csv",
    ]
    _write(paths[0], account_fields, accounts)
    _write(paths[1], lead_fields, leads)
    _write(paths[2], activity_fields, activities)
    (out / "SYNTHETIC.txt").write_text(
        "These files are synthetic sample data generated with a fixed seed.\n"
        "They do not represent real people, companies, pipeline, or business results.\n",
        encoding="utf-8",
    )
    return [str(path) for path in paths]
