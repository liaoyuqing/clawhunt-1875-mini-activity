"""Stub of the S2-CRM service.

Real integration point: the CRM core objects. This panel reads them read-only:

* s2_crm_member_company      member enterprises of a site
* s2_crm_contact             contacts bound to a company, verified_at marks verification
* s2_crm_interaction         interaction records, types visit / call / meeting count
* s2_crm_event               offline events
* s2_crm_event_registration  sign-up and attendance of those events
"""
from __future__ import annotations

UPSTREAM = "S2-CRM"
TABLES = (
    "s2_crm_member_company",
    "s2_crm_contact",
    "s2_crm_interaction",
    "s2_crm_event",
    "s2_crm_event_registration",
)
VALID_INTERACTION_TYPES = ("visit", "call", "meeting")
