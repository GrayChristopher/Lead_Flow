"""Lead-to-account matching.

Match order:
1. Normalized website or email domain
2. Fuzzy company-name fallback when domain is missing, personal, or unmatched

Personal email domains never match an account by domain. Ambiguous fuzzy
matches stay unmatched. The engine does not invent an account.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from urllib.parse import urlparse

from lead_engine.io_utils import known

LEGAL_SUFFIXES = {
    "inc",
    "incorporated",
    "llc",
    "ltd",
    "limited",
    "corp",
    "corporation",
    "co",
    "company",
    "plc",
    "gmbh",
    "sa",
    "ag",
    "bv",
    "lp",
    "llp",
    "pc",
    "pllc",
}

PERSONAL_EMAIL_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "hotmail.com",
    "outlook.com",
    "icloud.com",
    "aol.com",
    "proton.me",
    "protonmail.com",
    "live.com",
    "msn.com",
    "me.com",
    "mail.com",
    "gmx.com",
}


def normalize_domain(value: str) -> str:
    """Normalize a website or email host for matching."""
    text = known(value).lower()
    if not text:
        return ""
    if "@" in text and "://" not in text:
        text = text.split("@", 1)[1]
    if "://" not in text:
        text = "http://" + text
    parsed = urlparse(text)
    host = (parsed.netloc or parsed.path).split("/")[0]
    host = host.split(":")[0].strip(".")
    if host.startswith("www."):
        host = host[4:]
    return host


def email_domain(email: str) -> str:
    """Extract a normalized domain from an email address."""
    text = known(email).lower()
    if "@" not in text:
        return ""
    return normalize_domain(text.split("@", 1)[1])


def is_personal_email(email: str, extra_domains: set[str] | None = None) -> bool:
    """Return True when the email uses a personal domain."""
    domain = email_domain(email)
    if not domain:
        return False
    blocked = set(PERSONAL_EMAIL_DOMAINS)
    if extra_domains:
        blocked.update(d.lower() for d in extra_domains)
    return domain in blocked


def normalize_company_name(value: str) -> str:
    """Normalize a company name for fuzzy matching."""
    text = known(value).lower()
    if not text:
        return ""
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    tokens = [tok for tok in text.split() if tok and tok not in LEGAL_SUFFIXES]
    return " ".join(tokens)


def company_similarity(left: str, right: str) -> float:
    """Return a 0 to 1 similarity score between company names."""
    a = normalize_company_name(left)
    b = normalize_company_name(right)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def lead_match_domain(lead: dict, personal_domains: set[str] | None = None) -> str:
    """Choose the domain used to match a lead to an account."""
    website_domain = normalize_domain(lead.get("website", ""))
    if website_domain:
        return website_domain
    mail_domain = email_domain(lead.get("email", ""))
    if not mail_domain:
        return ""
    if is_personal_email(lead.get("email", ""), personal_domains):
        return ""
    return mail_domain


def match_lead_to_account(
    lead: dict,
    accounts: list[dict],
    fuzzy_threshold: float = 0.88,
    personal_domains: set[str] | None = None,
) -> dict:
    """Return match metadata. Unmatched leads keep account_id empty."""
    domain = lead_match_domain(lead, personal_domains)
    domain_hits = []
    if domain:
        for account in accounts:
            account_domain = normalize_domain(account.get("domain", "") or account.get("website", ""))
            if account_domain and account_domain == domain:
                domain_hits.append(account)

    if len(domain_hits) == 1:
        account = domain_hits[0]
        return {
            "account_id": account.get("account_id", ""),
            "account_name": account.get("account_name", ""),
            "match_method": "domain",
            "match_confidence": 1.0,
            "match_detail": f"normalized domain {domain}",
        }
    if len(domain_hits) > 1:
        return {
            "account_id": "",
            "account_name": "",
            "match_method": "unmatched",
            "match_confidence": 0.0,
            "match_detail": f"ambiguous domain {domain} matched {len(domain_hits)} accounts",
        }

    company = known(lead.get("company_name", ""))
    if not company:
        return {
            "account_id": "",
            "account_name": "",
            "match_method": "unmatched",
            "match_confidence": 0.0,
            "match_detail": "no usable domain and company name unknown",
        }

    scored = []
    for account in accounts:
        ratio = company_similarity(company, account.get("account_name", ""))
        if ratio >= fuzzy_threshold:
            scored.append((ratio, account))
    scored.sort(key=lambda item: (-item[0], item[1].get("account_id", "")))

    if not scored:
        reason = "personal email domain; company name below fuzzy threshold" if (
            is_personal_email(lead.get("email", ""), personal_domains) and not normalize_domain(lead.get("website", ""))
        ) else "no domain match and company name below fuzzy threshold"
        if not domain and not is_personal_email(lead.get("email", ""), personal_domains):
            reason = "no domain match and company name below fuzzy threshold"
        return {
            "account_id": "",
            "account_name": "",
            "match_method": "unmatched",
            "match_confidence": 0.0,
            "match_detail": reason,
        }

    best_ratio, best_account = scored[0]
    ties = [item for item in scored if abs(item[0] - best_ratio) < 1e-9]
    if len(ties) > 1:
        return {
            "account_id": "",
            "account_name": "",
            "match_method": "unmatched",
            "match_confidence": round(best_ratio, 4),
            "match_detail": "ambiguous fuzzy company-name match",
        }

    return {
        "account_id": best_account.get("account_id", ""),
        "account_name": best_account.get("account_name", ""),
        "match_method": "fuzzy_name",
        "match_confidence": round(best_ratio, 4),
        "match_detail": (
            f"company name '{company}' matched '{best_account.get('account_name', '')}' "
            f"at {best_ratio:.2f}"
        ),
    }
