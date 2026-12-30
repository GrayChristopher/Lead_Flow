from lead_engine.matching import match_lead_to_account, normalize_domain

ACCOUNTS = [
    {"account_id": "ACC-1", "account_name": "Cobalt Ledger", "domain": "cobalt-ledger.example"},
    {"account_id": "ACC-2", "account_name": "Cobalt Ledger Holdings", "domain": "other.example"},
]


def test_www_and_path_are_stripped_from_domain():
    assert normalize_domain("https://www.cobalt-ledger.example/pricing") == "cobalt-ledger.example"


def test_unmatched_domain_stays_unmatched():
    result = match_lead_to_account(
        {"email": "a@unrelated.example", "website": "", "company_name": "Unrelated LLC"},
        ACCOUNTS,
    )
    assert result["match_method"] == "unmatched"
    assert result["account_id"] == ""


def test_personal_email_does_not_match_by_domain():
    result = match_lead_to_account(
        {"email": "a@gmail.com", "website": "", "company_name": "No Match Co"},
        ACCOUNTS,
    )
    assert result["account_id"] == ""


def test_ambiguous_domain_is_left_unmatched():
    accounts = [
        {"account_id": "ACC-1", "account_name": "One", "domain": "shared.example"},
        {"account_id": "ACC-2", "account_name": "Two", "domain": "shared.example"},
    ]
    result = match_lead_to_account(
        {"email": "a@shared.example", "website": "", "company_name": "One"},
        accounts,
    )
    assert result["match_method"] == "unmatched"
    assert "ambiguous domain" in result["match_detail"]


def test_fuzzy_tie_is_left_unmatched():
    accounts = [
        {"account_id": "ACC-1", "account_name": "Northwind Analytics", "domain": "a.example"},
        {"account_id": "ACC-2", "account_name": "Northwind Analytics", "domain": "b.example"},
    ]
    result = match_lead_to_account(
        {"email": "a@gmail.com", "website": "", "company_name": "Northwind Analytics"},
        accounts,
        fuzzy_threshold=0.88,
    )
    assert result["account_id"] == ""
    assert "ambiguous fuzzy" in result["match_detail"]


def test_missing_company_and_domain_does_not_invent_account():
    result = match_lead_to_account({"email": "", "website": "", "company_name": ""}, ACCOUNTS)
    assert result["account_id"] == ""
    assert "unknown" in result["match_detail"]
