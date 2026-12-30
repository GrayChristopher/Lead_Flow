"""Mock CRM payloads. This module never calls a live API."""

from __future__ import annotations

from lead_engine.io_utils import load_yaml


def build_mock_payloads(leads: list[dict], accounts: list[dict], mapping_path: str) -> dict:
    """Build mock CRM payloads. No live API call is made."""
    mapping = load_yaml(mapping_path)
    marketo = mapping.get("marketo", {})
    salesforce = mapping.get("salesforce", {})
    lead_payloads = []
    for lead in leads[:8]:
        lead_payloads.append(
            {
                "system": "salesforce",
                "object": "Lead",
                "external_id": lead.get("lead_id"),
                "fields": {
                    salesforce.get("lead_score", "Lead_Score__c"): lead.get("person_score"),
                    salesforce.get("fit_score", "Fit_Score__c"): lead.get("fit_score"),
                    salesforce.get("engagement_score", "Engagement_Score__c"): lead.get(
                        "engagement_score"
                    ),
                    salesforce.get("lifecycle_stage", "Status"): lead.get("lifecycle_stage"),
                    salesforce.get("routing_audit", "Routing_Audit__c"): lead.get("routing_audit"),
                    salesforce.get("sla_status", "SLA_Status__c"): lead.get("sla_status"),
                    "Email": lead.get("email"),
                    "Company": lead.get("company_name"),
                },
                "marketo_fields": {
                    marketo.get("person_score", "leadScore"): lead.get("person_score"),
                    marketo.get("lifecycle_stage", "leadStatus"): lead.get("lifecycle_stage"),
                },
                "note": "Mock payload only. No API call is made.",
            }
        )
    account_payloads = []
    for account in accounts[:5]:
        account_payloads.append(
            {
                "system": "salesforce",
                "object": "Account",
                "external_id": account.get("account_id"),
                "fields": {
                    salesforce.get("account_score", "Account_Score__c"): account.get("account_score"),
                    salesforce.get("account_stage", "ABM_Stage__c"): account.get("account_stage"),
                    "Name": account.get("account_name"),
                    "Website": account.get("domain"),
                },
                "note": "Mock payload only. No API call is made.",
            }
        )
    return {
        "synthetic": True,
        "disclaimer": "Mock CRM payloads for field-mapping demonstration. No live sync.",
        "leads": lead_payloads,
        "accounts": account_payloads,
    }
