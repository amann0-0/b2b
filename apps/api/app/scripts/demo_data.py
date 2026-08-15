"""Deterministic demo data generator — realistic, no real PII.

Produces records covering: valid business, invalid website, duplicates, free
service, paid service, uncertain business, high-risk example, missing fields,
and malformed records — mirroring a BPO qualification workload.
"""
from __future__ import annotations

import random
from typing import Any

SAMPLE_COMPANIES = [
    ("Acme Cloud Services", "acmecloud.io", "SaaS", "We provide enterprise cloud hosting, SaaS platform with subscription plans and monthly pricing. Checkout available. Our clients include banks and retailers.", "b2b"),
    ("GreenLeaf Nonprofit", "greenleafnonprofit.org", "Healthcare", "Nonprofit charity focused on community health. We accept donations. Volunteer program.", "donate"),
    ("BrightPath Academy", "brightpath.academy", "Education", "Online courses and tutoring for students. Free trial for new learners. Premium subscription for full catalog.", "education"),
    ("Metro Logistics", "metrologistics.com", "Logistics", "Freight and shipping services. Get a quote for delivery. B2B logistics solutions for retailers.", "services"),
    ("Aurora Marketing Agency", "auroramarketing.co", "Marketing", "Digital marketing agency offering SEO, advertising, and content marketing packages. Book a call for a quote.", "services"),
    ("Nova Retail Store", "novastore.example", "E-commerce", "Shop electronics online. Add to cart and checkout. Prices in USD. Free shipping over $50.", "shop"),
    ("Zenith Consulting", "zenithconsult.com", "Professional Services", "Management consulting for enterprises. Our clients include Fortune 500 companies. Request a consultation.", "services"),
    ("Harbor Insurance", "harborinsure.com", "Finance", "Insurance policies for businesses and families. Get a quote online. Annual and monthly plans.", "insurance"),
    ("Pinewood Clinic", "pinewoodclinic.com", "Healthcare", "Medical clinic offering primary care. Book an appointment. Insurance accepted.", "healthcare"),
    ("Stellar Software", "stellarcorp.dev", "Technology", "Custom software development and IT services. Managed IT, cybersecurity consulting. Enterprise solutions.", "b2b"),
]

FREE_COMPANY = ("OpenDocs Foundation", "opendocs.dev", "Technology", "Open source document tools. Free to use forever. No charge. Community supported.", "open source")
HIGH_RISK_COMPANY = ("LuckySpin Casino", "luckyspin-casino.example", "Other", "Online gambling and betting. Casino games, sportsbook, slots. Sign up and play now.", "gambling")
MALFORMED_COMPANY = ("", "", "", "", "")

DOMAINS_POOL = [
    "marketly.com", "quickcart.io", "datadrive.net", "finpeak.com", "healthplus.co",
    "techbridge.dev", "urbanloft.com", "crispmedia.net", "globaltrade.io", "orbitmovers.com",
]

PAID_TEXT = [
    "Choose a plan that fits your business. Monthly billing starting at $29. Subscribe and get access to all features.",
    "Our pricing page lists three packages. Checkout securely with Stripe. Cancel anytime.",
    "Sign up for a free trial, then upgrade to a paid subscription. Purchase add-ons in your cart.",
]
FREE_TEXT = [
    "Free to use for everyone. No charge, ever. Open source project.",
    "Our tools are free. No hidden fees. Just download and go.",
    "No subscription required. Completely free service for all users.",
]
UNKNOWN_TEXT = [
    "Welcome to our site. More details coming soon.",
    "We are building something new. Stay tuned.",
    "Contact us for more information about our offerings.",
]


def _rng(seed: int) -> random.Random:
    return random.Random(seed)


def _website_ok(name: str) -> str:
    slug = name.lower().replace(" ", "").replace(".", "")
    return f"https://www.{slug}.com"


def generate_demo_records(count: int = 10000, seed: int = 42) -> list[dict[str, Any]]:
    rng = _rng(seed)
    records: list[dict[str, Any]] = []

    # Guaranteed interesting cases first (deterministic, always present)
    interesting: list[dict[str, Any]] = [
        # valid paid business
        {
            "company_name": "Acme Cloud Services",
            "website": "https://www.acmecloudservices.com",
            "email": "sales@acmecloudservices.com",
            "phone": "+1 415 555 0134",
            "country": "USA",
            "industry": "SaaS",
            "description": "Enterprise cloud hosting. Subscription plans with monthly pricing. Checkout and buy now. Our clients include banks.",
        },
        # invalid website
        {
            "company_name": "Broken Link Ltd",
            "website": "not-a-valid-website",
            "email": "contact@brokenlinkltd.com",
            "phone": "+44 20 5555 0111",
            "country": "United Kingdom",
            "industry": "IT Services",
            "description": "IT services company.",
        },
        # duplicate of the first (same email + website)
        {
            "company_name": "Acme Cloud Services",
            "website": "https://www.acmecloudservices.com",
            "email": "sales@acmecloudservices.com",
            "phone": "+1 415 555 0134",
            "country": "USA",
            "industry": "SaaS",
            "description": "Duplicate entry.",
        },
        # free service
        {
            "company_name": "OpenDocs Foundation",
            "website": "https://opendocs.dev",
            "email": "hello@opendocs.dev",
            "phone": "",
            "country": "Germany",
            "industry": "Technology",
            "description": "Open source document tools. Free to use forever. No charge. Community supported.",
        },
        # uncertain business
        {
            "company_name": "Mystery Startup",
            "website": "https://mysterystartup.io",
            "email": "info@mysterystartup.io",
            "phone": "",
            "country": "India",
            "industry": "",
            "description": "Welcome to our site. More details coming soon.",
        },
        # high-risk example
        {
            "company_name": "LuckySpin Casino",
            "website": "https://luckyspin-casino.example",
            "email": "support@luckyspin.example",
            "phone": "+1 702 555 0199",
            "country": "USA",
            "industry": "Other",
            "description": "Online gambling and betting. Casino games, sportsbook, slots. Sign up and play now.",
        },
        # missing required fields
        {
            "company_name": "Missing Fields Co",
            "website": "",
            "email": "",
            "phone": "",
            "country": "",
            "industry": "",
            "description": "",
        },
        # malformed email
        {
            "company_name": "Format Errors Inc",
            "website": "https://formaterrors.example",
            "email": "not-an-email",
            "phone": "abc",
            "country": "unknown place",
            "industry": "Technology",
            "description": "A company with formatting problems in its data.",
        },
        # nonprofit
        {
            "company_name": "GreenLeaf Nonprofit",
            "website": "https://greenleafnonprofit.org",
            "email": "donate@greenleafnonprofit.org",
            "phone": "+1 202 555 0177",
            "country": "USA",
            "industry": "Healthcare",
            "description": "Nonprofit charity focused on community health. We accept donations. Volunteer program.",
        },
        # government
        {
            "company_name": "State Data Bureau",
            "website": "https://data.state.gov.example",
            "email": "info@statedata.example",
            "phone": "+1 512 555 0100",
            "country": "USA",
            "industry": "Government",
            "description": "Official government department publishing public data. Municipal records.",
        },
    ]
    records.extend(interesting)

    while len(records) < count:
        roll = rng.random()
        if roll < 0.5:
            company, domain, industry, desc, flavor = rng.choice(SAMPLE_COMPANIES)
            desc = rng.choice(PAID_TEXT) if flavor == "services" else desc
            website = f"https://{domain}"
            email = f"contact@{domain}"
        elif roll < 0.6:
            company, domain, industry, desc, flavor = FREE_COMPANY
            desc = rng.choice(FREE_TEXT)
            website = f"https://{domain}"
            email = f"info@{domain}"
        elif roll < 0.72:
            # unknown/uncertain
            company = f"{rng.choice(['Next','Prime','Core','Swift','North'])}{rng.choice(['Wave','Logic','Edge','Field','Axis'])} {rng.choice(['Labs','Co','Group'])}"
            domain = _website_ok(company)
            website = f"https://{domain}"
            email = f"hello@{domain}"
            industry = rng.choice(["Technology", "", "Finance", ""])
            desc = rng.choice(UNKNOWN_TEXT)
        elif roll < 0.82:
            # duplicate of a random earlier record (email collision)
            template = rng.choice(records[: max(1, len(records) // 2)])
            company = template["company_name"]
            website = template["website"]
            email = template["email"]
            industry = template["industry"]
            desc = "Duplicate entry."
        elif roll < 0.9:
            # malformed / missing fields
            company = rng.choice(["N/A", "", "Unnamed", "---"])
            website = "" if rng.random() < 0.6 else "not a url"
            email = "" if rng.random() < 0.6 else "bad@"
            industry = ""
            desc = ""
        else:
            # valid business with normalized variations
            company, domain, industry, desc, flavor = rng.choice(SAMPLE_COMPANIES)
            website = f"https://www.{domain}"
            email = f"sales@{domain}"
            desc = rng.choice(PAID_TEXT)

        country = rng.choice(["USA", "India", "United Kingdom", "Germany", "Singapore", "Canada", "Australia", ""])
        phone = f"+{rng.choice([1, 44, 91, 49, 65])} {rng.randint(200, 999)} {rng.randint(100, 999)} {rng.randint(1000, 9999)}"
        records.append(
            {
                "company_name": company,
                "website": website,
                "email": email,
                "phone": phone,
                "country": country,
                "industry": industry,
                "description": desc,
            }
        )

    return records


def demo_dataset_columns() -> list[str]:
    return ["company_name", "website", "email", "phone", "country", "industry", "description"]
