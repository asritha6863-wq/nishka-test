"""pt.631 — the QR code on every training certificate. Anyone scans it and sees, without signing in, whether the paper is genuine —
with everything printed on it, read from the records at that moment (the owner's choice). The link carries a code only the server can
make, so a certificate that was never issued cannot be made up; one whose attendance was taken back, or whose training was cancelled,
reads 'No longer valid'."""
import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from html import escape

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

router = APIRouter(prefix="/api/cert", tags=["Training module"])
SAMPLE = ("SAMPLE", "000")   # the layout sample of the admin portal


def code_for(ticket_id: str, employee_id: str) -> str:
    from helpers.session_auth import JWT_SECRET
    return hmac.new(JWT_SECRET.encode(), f"tcert:{ticket_id}:{employee_id}".encode(), hashlib.sha256).hexdigest()[:20]


def check_url(ticket_id: str, employee_id: str) -> str:
    from routes.procurement_alerts import _base_url
    base = _base_url()
    return f"{base}/api/cert/{ticket_id}/{employee_id}/{code_for(ticket_id, employee_id)}" if base else ""


_DOC = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><meta name="referrer" content="no-referrer"><title>__TITLE__ · Nishka Jewellery</title>
<style>
:root{--plum:#36121B;--rose:#C04365;--gold:#B8893A;--soft:#6B5560;--ok:#1B6B4A;--bad:#A3262E}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;padding:26px 14px 44px;background:#F1E6DD;background-image:radial-gradient(circle at 1px 1px,rgba(54,18,27,.08) 1px,transparent 0);background-size:14px 14px;
color:var(--plum);font-family:Georgia,"Times New Roman",serif}
.sheet{position:relative;max-width:560px;margin:0 auto;padding:30px 26px 28px;background:#FFFDF9;border:2px solid var(--plum);box-shadow:0 20px 44px rgba(54,18,27,.18)}
.sheet:before{content:"";position:absolute;inset:6px;border:1px solid var(--gold);pointer-events:none}
.sheet>*{animation:rise .5s ease-out both}
.sheet>*:nth-child(2){animation-delay:.08s}.sheet>*:nth-child(n+3){animation-delay:.16s}.sheet>*:nth-child(n+8){animation-delay:.24s}
@keyframes rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
@media (prefers-reduced-motion:reduce){.sheet>*{animation:none}}
.brand{display:flex;align-items:center;gap:12px}
.brand img{width:42px;height:42px;object-fit:contain}
.brand b{display:block;font-size:15px;letter-spacing:.4em}
.brand span{display:block;font:500 8px/1.7 Helvetica,Arial,sans-serif;letter-spacing:.22em;white-space:nowrap}
.brand em{margin-left:auto;font:700 8px/1 Helvetica,Arial,sans-serif;letter-spacing:.12em;text-transform:uppercase;font-style:normal;color:var(--soft);white-space:nowrap}
.state{display:flex;align-items:center;gap:14px;margin:22px 0 24px;padding:14px 16px;border-left:5px solid var(--ok);background:rgba(27,107,74,.09)}
.state.bad{border-color:var(--bad);background:rgba(163,38,46,.08)}
.state.plain{border-color:var(--gold);background:rgba(184,137,58,.12)}
.state svg{flex:none;width:38px;height:38px}
.state strong{display:block;font-size:21px;line-height:1.15;color:var(--ok)}
.state.bad strong{color:var(--bad)}.state.plain strong{color:var(--plum)}
.state span{display:block;margin-top:3px;font:400 12px/1.45 Helvetica,Arial,sans-serif;color:var(--soft)}
.kind{margin:0 0 12px;font:700 11px/1 Helvetica,Arial,sans-serif;letter-spacing:.2em;text-transform:uppercase;color:var(--gold)}
.lead{margin:0;font-style:italic;font-size:14px;color:var(--soft)}
h1{margin:4px 0 2px;font-size:30px;line-height:1.15;color:var(--rose);overflow-wrap:anywhere}
.eid{margin:0 0 14px;font:400 12px/1.4 Helvetica,Arial,sans-serif;color:var(--soft)}
h2{margin:4px 0 6px;font-size:18px;line-height:1.3;overflow-wrap:anywhere}
.when{margin:0;font:400 13px/1.5 Helvetica,Arial,sans-serif}
h3{margin:22px 0 6px;padding-top:14px;border-top:1px solid rgba(184,137,58,.5);font:700 10px/1 Helvetica,Arial,sans-serif;letter-spacing:.18em;text-transform:uppercase;color:var(--soft)}
.covered{margin:0;font-size:14px;line-height:1.55;white-space:pre-line;overflow-wrap:anywhere}
.signers{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px 16px}
.signers b{display:block;font:700 12px/1.35 Helvetica,Arial,sans-serif}
.signers span{font:400 11px/1.4 Helvetica,Arial,sans-serif;color:var(--soft)}
.no{margin:22px 0 0;padding-top:14px;border-top:1px solid rgba(184,137,58,.5);font:400 11px/1.55 Helvetica,Arial,sans-serif;color:var(--soft);overflow-wrap:anywhere}
.hint{margin:12px 0 0;font:400 12px/1.55 Helvetica,Arial,sans-serif;color:var(--plum)}
</style></head><body><main class="sheet" data-testid="cert-check-page">
<header class="brand"><img src="/api/portal-assets/img/nishka_emblem.png" alt=""><div><b>NISHKA</b><span>MOMENTOUS JEWELLERY</span></div><em>Certificate check</em></header>
__BODY__
</main></body></html>"""
_TICK = '<svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="18" fill="none" stroke="#1B6B4A" stroke-width="2.5"/><path d="M12 20.5l5.5 5.5L28.5 14" fill="none" stroke="#1B6B4A" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
_CROSS = '<svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="18" fill="none" stroke="#A3262E" stroke-width="2.5"/><path d="M14 14l12 12M26 14L14 26" fill="none" stroke="#A3262E" stroke-width="3.2" stroke-linecap="round"/></svg>'


def _page(title: str, body: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(_DOC.replace("__TITLE__", escape(title)).replace("__BODY__", body), status_code=status,
                        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex"})


def _state(kind: str, head: str, text: str) -> str:
    icon = _TICK if kind == "ok" else _CROSS if kind == "bad" else ""
    return f'<section class="state {kind}">{icon}<div><strong data-testid="cert-check-result">{escape(head)}</strong><span data-testid="cert-check-note">{escape(text)}</span></div></section>'


def _genuine(c: dict) -> str:
    from routes import ticket_training_cert as CERT
    held = c["kind"] == "held"
    now = (datetime.now(timezone.utc) + timedelta(hours=4)).strftime("%d/%m/%Y at %H:%M")
    covered = f'<h3>What the training covered</h3><p class="covered" data-testid="cert-check-covered">{escape(c["covered"])}</p>' if (c.get("covered") or "").strip() else ""
    signers = "".join(f'<li><b>{escape(s["name"])}</b><span>{escape(s["label"])}</span></li>' for s in c["signers"])
    return (_state("ok", "Genuine certificate", f"On record at Nishka Jewellery — checked on {now} (UAE time)")
            + f'<p class="kind" data-testid="cert-check-kind">Certificate of {"Conducting" if held else "Attendance"}</p>'
            + '<p class="lead">This is to certify that</p>'
            + f'<h1 data-testid="cert-check-name">{escape(c["name"])}</h1>'
            + f'<p class="eid" data-testid="cert-check-employee-id">Employee ID {escape(c["employee_id"])}</p>'
            + f'<p class="lead">{"conducted" if held else "attended"} the training</p>'
            + f'<h2 data-testid="cert-check-title">{escape(c["title"])}</h2>'
            + f'<p class="when" data-testid="cert-check-when">{escape(CERT.when_line(c))}</p>'
            + covered
            + f'<h3>Signed by</h3><ul class="signers" data-testid="cert-check-signers">{signers}</ul>'
            + f'<p class="no" data-testid="cert-check-number">{escape(CERT.foot_line(c))}</p>'
            + '<p class="hint" data-testid="cert-check-hint">Compare these details with the certificate in your hand. If it shows a different name, training or date, it has been altered and is not genuine.</p>')


@router.get("/{ticket_id}/{employee_id}/{code}", response_class=HTMLResponse)
async def check(ticket_id: str, employee_id: str, code: str):
    """The page behind the QR code — open to anyone who holds the certificate; nothing is shown for a code the server did not make."""
    from routes import ticket_training_cert as CERT
    if not hmac.compare_digest(code.encode(), code_for(ticket_id, employee_id).encode()):
        return _page("Not a Nishka certificate", _state("bad", "Not a Nishka certificate", "This code does not belong to any certificate issued through Nishka One.")
                     + '<p class="hint">The QR code may have been copied wrongly or made up. A genuine certificate opens this page with the name of the person and the training.</p>', 404)
    if (ticket_id, employee_id) == SAMPLE:
        return _page("Sample certificate", _state("plain", "Sample certificate", "This is the layout sample from the admin portal — it certifies nothing.")
                     + '<p class="hint">A real certificate opens this page with the name of the person, the training and who signed it.</p>')
    try:
        cert = await CERT.cert_for(await CERT._ticket(ticket_id), employee_id, images=False)
    except HTTPException:
        cert = None
    if not cert:
        return _page("No longer valid", _state("bad", "No longer valid", "This certificate is not on record any more — the attendance was corrected or the training was cancelled.")
                     + '<p class="hint">Please ask Nishka Jewellery HR for a current certificate.</p>', 410)
    return _page("Genuine certificate", _genuine(cert))
