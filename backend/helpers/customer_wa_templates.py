"""pt.490 — WhatsApp templates for messages to CUSTOMERS (scheme reminders, CRM wishes / offers / follow-ups / lead replies).
Each is a Meta-approved e& Nexus template; only the variables change per customer."""

SCHEME_OVERDUE = "nishka_scheme_overdue_call"
SCHEME_DUE_SOON = "nishka_scheme_due_soon"
CRM = {
    "birthday": "nishka_crm_birthday", "birthday_priority": "nishka_crm_birthday_vip",
    "anniversary": "nishka_crm_anniversary", "anniversary_priority": "nishka_crm_anniversary_vip",
    "offer": "nishka_crm_vip_offer", "milestone": "nishka_crm_milestone", "followup": "nishka_crm_followup", "lead": "nishka_crm_lead_reply",
}

_PAID = "If you have already paid, please ignore this message.\n\nThank you for saving with Nishka Jewellery."


def _t(name, category, purpose, text, example):
    return {"name": name, "category": category, "config_key": None, "purpose": purpose,
            "components": [{"type": "BODY", "text": text, "example": {"body_text": [example]}}]}


CUSTOMER_TEMPLATES = [
    _t(SCHEME_OVERDUE, "UTILITY", "Scheme overdue reminder with the store phone (Scheme Customers → WhatsApp / Remind all overdue)",
       "Dear {{1}},\n\nYour {{2}} instalment of AED {{3}} was due on {{4}}. Please pay at Nishka {{5}} at your earliest convenience, or call the store on {{6}}.\n\n" + _PAID,
       ["Sumesh", "Golden Future", "1,000", "01/10/2026", "Karama", "04 123 4567"]),
    _t(SCHEME_DUE_SOON, "UTILITY", "Scheme 'instalment due on' reminder for customers who are not overdue (Scheme Customers → WhatsApp)",
       "Dear {{1}},\n\nA friendly reminder that your {{2}} instalment of AED {{3}} is due on {{4}}. You can pay at Nishka {{5}} or call the store on {{6}}.\n\n" + _PAID,
       ["Javeed", "Golden Future", "200", "25/12/2026", "Karama", "04 123 4567"]),
    _t(CRM["birthday"], "MARKETING", "CRM birthday wish (Wish / Bulk Wish)",
       "Dear {{1}}, warmest birthday wishes from all of us at Nishka Jewellery! 🎉 May your day sparkle as bright as you do. We'd love to welcome you to Nishka {{2}} for a special treat.",
       ["Ms Priya", "Karama"]),
    _t(CRM["birthday_priority"], "MARKETING", "CRM birthday wish for VIP / Elite customers",
       "Dear {{1}}, a very happy birthday from your family at Nishka Jewellery! 🎉✨ As one of our most cherished customers, we've reserved a little something special just for you. Do visit us at Nishka {{2}} — we'd be delighted to celebrate your day in style.",
       ["Mr Rajesh", "Barsha"]),
    _t(CRM["anniversary"], "MARKETING", "CRM anniversary wish (Wish / Bulk Wish)",
       "Dear {{1}}, happy anniversary from Nishka Jewellery! 💛 Wishing you many more years of togetherness — come celebrate with us at Nishka {{2}}, where something special awaits you.",
       ["Ms Priya", "Karama"]),
    _t(CRM["anniversary_priority"], "MARKETING", "CRM anniversary wish for VIP / Elite customers",
       "Dear {{1}}, heartfelt anniversary wishes from all of us at Nishka Jewellery! 💛✨ It's an honour to be part of your journey. As one of our most valued customers, we'd love to welcome you at Nishka {{2}} to mark this milestone with something truly special.",
       ["Mr Rajesh", "Barsha"]),
    _t(CRM["offer"], "MARKETING", "CRM VIP offer (VIP outreach → Send & next)",
       "Dear {{1}}, as one of our most valued customers at Nishka Jewellery we'd love to share an exclusive offer with you. Please visit us at Nishka {{2}} — we have something special reserved just for you. 💛",
       ["Mr Rajesh", "Hamdan"]),
    _t(CRM["milestone"], "MARKETING", "CRM spend-milestone nudge (customers near the next VIP tier)",
       "Dear {{1}}, thank you for being a valued Nishka Jewellery customer. Our new collections have just arrived at Nishka {{2}} and we'd love to show them to you — do visit us soon. 💛",
       ["Ms Priya", "Musaffah"]),
    _t(CRM["followup"], "MARKETING", "CRM follow-up reminder message",
       "Dear {{1}}, greetings from Nishka Jewellery! We'd love to welcome you back — do visit us at Nishka {{2}} whenever it suits you, and our team will be happy to help.",
       ["Mr Rajesh", "Safari Mall"]),
    _t(CRM["lead"], "MARKETING", "CRM lead reply (when no 24-hour WhatsApp chat is open)",
       "Dear {{1}}, thank you for your interest in Nishka Jewellery. Our team at Nishka {{2}} will contact you shortly to help with your enquiry. We look forward to welcoming you.",
       ["Ms Priya", "Barsha"]),
]


def fill(name: str, values: list) -> str:
    """The text the customer sees (for the send log)."""
    t = next((c["components"][0]["text"] for c in CUSTOMER_TEMPLATES if c["name"] == name), "")
    for i, v in enumerate(values, 1):
        t = t.replace("{{%d}}" % i, str(v))
    return t
