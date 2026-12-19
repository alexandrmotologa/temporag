"""Realistic multi-year (2024 to 2026) versioned enterprise policy seed archive."""

from __future__ import annotations

from typing import Any

SEED_DOCUMENTS: list[dict[str, Any]] = [
    {
        "doc_slug": "enterprise-sla",
        "title": "Enterprise SLA and Uptime Credits",
        "category": "Legal & SLA",
        "owner_team": "Platform Reliability",
        "versions": [
            {
                "valid_from": "2024-01-01",
                "summary": "Baseline 2024 enterprise availability commitment and incident response targets.",
                "change_note": "Initial archived SLA schedule for FY2024 contracts.",
                "author_name": "Elena Marin",
                "body_markdown": """# Enterprise SLA and Uptime Credits (2024)

## Monthly Availability Commitment
Enterprise Production plans carry a guaranteed 99.5% monthly uptime commitment measured across primary API regions. Scheduled maintenance windows up to 6 hours per month are excluded from downtime calculations.

## Incident Response Targets
Severity 1 critical outage initial engineer response time is 60 minutes during business days and 90 minutes on weekends. Severity 2 degraded performance response time is 4 hours.

## Service Credits
- 99.0% to 99.49% monthly uptime: 10% credit on affected monthly base fee.
- 98.0% to 98.99% monthly uptime: 20% credit on affected monthly base fee.
- Below 98.0% monthly uptime: 30% credit maximum, claimed within 30 calendar days.
""",
            },
            {
                "valid_from": "2025-01-01",
                "summary": "Raised uptime target to 99.9% and halved Sev-1 response time.",
                "change_note": "Added multi-region active-active failover coverage for FY2025 renewals.",
                "author_name": "David Chen",
                "body_markdown": """# Enterprise SLA and Uptime Credits (2025)

## Monthly Availability Commitment
Enterprise Production plans carry a guaranteed 99.9% monthly uptime commitment measured across primary and failover API regions. Scheduled maintenance windows up to 4 hours per month are excluded from downtime calculations.

## Incident Response Targets
Severity 1 critical outage initial engineer response time is 30 minutes 24x7 with dedicated incident bridge activation. Severity 2 degraded performance response time is 2 hours.

## Service Credits
- 99.5% to 99.89% monthly uptime: 10% credit on affected monthly base fee.
- 99.0% to 99.49% monthly uptime: 25% credit on affected monthly base fee.
- Below 99.0% monthly uptime: 40% credit maximum, claimed within 45 calendar days.
""",
            },
            {
                "valid_from": "2026-01-01",
                "summary": "99.95% uptime SLA, 15-minute Sev-1 response, and automatic credit issuance.",
                "change_note": "Replaced manual claim workflow with automatic invoice credit notes for FY2026.",
                "author_name": "Alexandr Motologa",
                "body_markdown": """# Enterprise SLA and Uptime Credits (2026)

## Monthly Availability Commitment
Enterprise Production plans carry a guaranteed 99.95% monthly uptime commitment measured across global edge and multi-region compute clusters. Scheduled maintenance windows up to 2 hours per month are excluded from downtime calculations.

## Incident Response Targets
Severity 1 critical outage initial engineer response time is 15 minutes 24x7 with automated status page notification and executive liaison. Severity 2 degraded performance response time is 60 minutes.

## Service Credits
- 99.90% to 99.94% monthly uptime: 10% automatic credit on the next invoice.
- 99.50% to 99.89% monthly uptime: 25% automatic credit on the next invoice.
- Below 99.50% monthly uptime: 50% credit maximum, issued automatically with no claim ticket required.
""",
            },
        ],
    },
    {
        "doc_slug": "api-limits-warranty",
        "title": "API Rate Caps and Hardware Warranty",
        "category": "Product & Hardware",
        "owner_team": "Infrastructure Engineering",
        "versions": [
            {
                "valid_from": "2024-02-01",
                "summary": "Initial FY2024 API throughput limits and 12-month hardware warranty terms.",
                "change_note": "Original gateway cap before burst token buckets were deployed.",
                "author_name": "Marcus Vance",
                "body_markdown": """# API Rate Caps and Hardware Warranty (2024)

## Standard API Rate Cap
Standard tier API keys are capped at 60 requests per minute (RPM) with no burst allowance. Enterprise API keys are capped at 600 RPM per workspace. HTTP 429 responses require a fixed 30-second client backoff.

## Standard Hardware Warranty
Edge telemetry gateways and sensor kits include a 12-month limited hardware warranty covering manufacturing defects. Replacement units ship within 10 business days via standard ground freight after defective unit return.

## Out-of-Warranty Repairs
Post-warranty depot repairs carry a flat $180 diagnostics and refurbishment fee per appliance.
""",
            },
            {
                "valid_from": "2025-02-01",
                "summary": "Doubled standard API caps to 180 RPM and extended hardware warranty to 24 months.",
                "change_note": "Introduced sliding token buckets and advance RMA replacement.",
                "author_name": "Priya Nair",
                "body_markdown": """# API Rate Caps and Hardware Warranty (2025)

## Standard API Rate Cap
Standard tier API keys are capped at 180 requests per minute (RPM) with a 30-second burst ceiling of 300 RPM. Enterprise API keys are capped at 2,400 RPM per workspace. HTTP 429 responses return Retry-After headers.

## Standard Hardware Warranty
Edge telemetry gateways and sensor kits include a 24-month limited hardware warranty covering manufacturing defects and power module failures. Advance RMA replacement units ship within 5 business days.

## Out-of-Warranty Repairs
Post-warranty depot repairs carry a flat $140 diagnostics and refurbishment fee per appliance.
""",
            },
            {
                "valid_from": "2026-03-01",
                "summary": "600 RPM standard API cap, 6,000 RPM enterprise cap, and 36-month hardware warranty.",
                "change_note": "FY2026 edge hardware refresh and adaptive rate limiter upgrade.",
                "author_name": "Alexandr Motologa",
                "body_markdown": """# API Rate Caps and Hardware Warranty (2026)

## Standard API Rate Cap
Standard tier API keys are capped at 600 requests per minute (RPM) with adaptive burst allowance up to 1,200 RPM. Enterprise API keys are capped at 6,000 RPM per workspace with dedicated regional pools and Retry-After backoff headers.

## Standard Hardware Warranty
Edge telemetry gateways and sensor kits include a 36-month limited hardware warranty covering manufacturing defects, thermal wear, and power module failures. Advance RMA replacement units ship overnight within 24 hours.

## Out-of-Warranty Repairs
Post-warranty depot repairs carry a flat $95 diagnostics fee, waived if upgraded under a trade-in credit agreement.
""",
            },
        ],
    },
    {
        "doc_slug": "saas-pricing-tiers",
        "title": "SaaS Pricing Tiers and Refund Window",
        "category": "Commercial & Pricing",
        "owner_team": "Revenue Operations",
        "versions": [
            {
                "valid_from": "2024-01-01",
                "summary": "FY2024 per-seat pricing list and 14-day refund window.",
                "change_note": "Legacy pricing schedule retired upon usage-tier migration.",
                "author_name": "Hannah Brooks",
                "body_markdown": """# SaaS Pricing Tiers and Refund Window (2024)

## Tiered Monthly Seat Pricing
- Starter: $19 per seat per month (up to 10 seats, email support only).
- Growth: $49 per seat per month (up to 50 seats, SSO not included).
- Enterprise: $129 per seat per month (annual commitment minimum 25 seats).

## Refund Window and Cancellation
New annual subscriptions qualify for a full refund within 14 calendar days of initial invoice payment. Monthly plans are non-refundable after charge settlement and remain active through the billing cycle.

## Annual Prepayment Discount
Customers prepaying annually receive a 10% discount off standard monthly list pricing.
""",
            },
            {
                "valid_from": "2025-03-01",
                "summary": "Adjusted Growth and Enterprise tiers and extended refund window to 30 days.",
                "change_note": "Bundled SAML SSO into Growth tier and standardized refund policy.",
                "author_name": "Hannah Brooks",
                "body_markdown": """# SaaS Pricing Tiers and Refund Window (2025)

## Tiered Monthly Seat Pricing
- Starter: $24 per seat per month (up to 15 seats, email and community support).
- Growth: $59 per seat per month (up to 100 seats, SAML SSO included).
- Enterprise: $149 per seat per month (annual commitment minimum 20 seats).

## Refund Window and Cancellation
New annual subscriptions qualify for a full refund within 30 calendar days of initial invoice payment. Monthly plans receive prorated credit only for verified platform outages or duplicate billing.

## Annual Prepayment Discount
Customers prepaying annually receive a 15% discount off standard monthly list pricing.
""",
            },
            {
                "valid_from": "2026-02-01",
                "summary": "Introduced hybrid Starter flat fee, updated seat rates, and 45-day money-back guarantee.",
                "change_note": "FY2026 pricing revision with self-serve cancellation guarantee.",
                "author_name": "Sophia Lindholm",
                "body_markdown": """# SaaS Pricing Tiers and Refund Window (2026)

## Tiered Monthly Seat Pricing
- Starter: $29 per seat per month (includes 5 free viewer seats and chat support).
- Growth: $69 per seat per month (unlimited viewer seats, SAML SSO, and SCIM provisioning).
- Enterprise: $165 per seat per month (custom data residency, dedicated VPC, minimum 15 seats).

## Refund Window and Cancellation
New annual subscriptions qualify for a full no-questions-asked refund within 45 calendar days of initial invoice payment. Monthly plans can be canceled self-serve and include a prorated credit when downgraded within 7 days of renewal.

## Annual Prepayment Discount
Customers prepaying annually receive an 18% discount off standard monthly list pricing.
""",
            },
        ],
    },
    {
        "doc_slug": "remote-expense-cap",
        "title": "Remote Work and Travel Expense Cap",
        "category": "HR & Finance",
        "owner_team": "People Operations",
        "versions": [
            {
                "valid_from": "2024-01-01",
                "summary": "FY2024 home office stipend and nightly hotel caps.",
                "change_note": "Baseline remote reimbursement schedule.",
                "author_name": "Clara Okafor",
                "body_markdown": """# Remote Work and Travel Expense Cap (2024)

## Home Office Setup Stipend
Full-time remote employees receive a one-time $500 home office equipment stipend covering desk, chair, or monitor purchases submitted within 90 days of start date.

## Domestic and International Lodging
Standard business travel hotel lodging is capped at $190 per night in domestic markets and $250 per night in international hubs (excluding taxes).

## Meal Per Diem
Daily meal reimbursement is capped at $55 per day with itemized receipts required for any single charge above $20.
""",
            },
            {
                "valid_from": "2025-01-01",
                "summary": "Increased home office stipend to $850 and added annual refresh allowance.",
                "change_note": "Inflation adjustment for lodging and ergonomic equipment.",
                "author_name": "Clara Okafor",
                "body_markdown": """# Remote Work and Travel Expense Cap (2025)

## Home Office Setup Stipend
Full-time remote employees receive a one-time $850 home office equipment stipend plus a $200 annual peripheral refresh allowance covering ergonomic seating, monitors, and lighting.

## Domestic and International Lodging
Standard business travel hotel lodging is capped at $230 per night in domestic markets and $310 per night in international hubs (excluding taxes).

## Meal Per Diem
Daily meal reimbursement is capped at $70 per day with itemized receipts required for any single charge above $25.
""",
            },
            {
                "valid_from": "2026-01-01",
                "summary": "$1,200 setup stipend, $400 annual workspace credit, and updated travel caps.",
                "change_note": "Consolidated coworking membership into annual remote allowance.",
                "author_name": "Daniel Park",
                "body_markdown": """# Remote Work and Travel Expense Cap (2026)

## Home Office Setup Stipend
Full-time remote employees receive a $1,200 home office setup stipend plus a $400 annual workspace refresh allowance usable for ergonomic equipment, acoustics, or approved coworking passes.

## Domestic and International Lodging
Standard business travel hotel lodging is capped at $260 per night in domestic markets and $350 per night in international hubs (excluding taxes). High-cost summit exceptions require VP sign-off.

## Meal Per Diem
Daily meal reimbursement is capped at $85 per day with itemized receipts required for any single charge above $35.
""",
            },
        ],
    },
    {
        "doc_slug": "data-retention-rules",
        "title": "Data Retention and Erasure Policy",
        "category": "Security & Privacy",
        "owner_team": "Trust and Compliance",
        "versions": [
            {
                "valid_from": "2024-01-01",
                "summary": "FY2024 log retention windows and 45-day customer deletion SLA.",
                "change_note": "Initial SOC 2 retention schedule.",
                "author_name": "Nora Petrov",
                "body_markdown": """# Data Retention and Erasure Policy (2024)

## Audit and Telemetry Log Retention
Application security audit logs are retained for 180 days in hot storage and archived for 12 months in cold object storage. Raw telemetry events are purged after 90 days.

## Customer Erasure SLA
Verified GDPR and CCPA deletion requests are completed across primary databases within 45 calendar days. Encrypted backup snapshots rotate out within 90 days.

## Encryption Standards
Stored customer payloads are encrypted at rest using AES-256 and transmitted over TLS 1.2 or higher.
""",
            },
            {
                "valid_from": "2025-06-01",
                "summary": "Extended security audit log retention to 24 months and cut deletion SLA to 30 days.",
                "change_note": "Aligned retention policy with ISO 27001 surveillance audit.",
                "author_name": "Nora Petrov",
                "body_markdown": """# Data Retention and Erasure Policy (2025)

## Audit and Telemetry Log Retention
Application security audit logs are retained for 365 days in hot storage and archived for 24 months in immutable WORM object storage. Raw telemetry events are purged after 60 days.

## Customer Erasure SLA
Verified GDPR and CCPA deletion requests are completed across primary databases within 30 calendar days. Encrypted backup snapshots rotate out within 60 days.

## Encryption Standards
Stored customer payloads are encrypted at rest using AES-256-GCM and transmitted over TLS 1.3 only.
""",
            },
            {
                "valid_from": "2026-04-01",
                "summary": "36-month immutable audit trail, 14-day erasure SLA, and customer-managed keys.",
                "change_note": "Added cryptographic erasure for backup snapshots and EU residency option.",
                "author_name": "Alexandr Motologa",
                "body_markdown": """# Data Retention and Erasure Policy (2026)

## Audit and Telemetry Log Retention
Application security audit logs are retained for 365 days in hot storage and archived for 36 months in immutable WORM object storage. Raw telemetry events are aggregated and purged after 30 days.

## Customer Erasure SLA
Verified GDPR and CCPA deletion requests are completed across primary databases within 14 calendar days using automated tombstone propagation. Backup snapshots execute cryptographic key shredding within 30 days.

## Encryption Standards
Stored customer payloads are encrypted at rest using AES-256-GCM with optional customer-managed KMS keys and transmitted strictly over TLS 1.3 with HSTS enforcement.
""",
            },
        ],
    },
]
