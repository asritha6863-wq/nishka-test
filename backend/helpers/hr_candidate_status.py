"""Recruitment: what the candidate may see about their own application, and the e-mail they get on every status change.

Candidates never see internal notes, scores, interview marks or the rejection reason HR picked. Everything here is written for them.
  public_status(c)          -> {"code", "label", "message"} for the careers site and the candidate portal
  mail_status(c, event)     -> fire-and-forget e-mail for a status change (see EVENTS)
  REJECT_REASONS            -> the reasons HR picks from when rejecting (kept for the reports; never shown to the candidate)
"""
import html
from typing import Optional

from helpers.hr_hiring import queue_mail

REJECT_REASONS = {
    "skills": "Skills do not match the role",
    "experience": "Not enough experience",
    "salary": "Salary expectations do not fit",
    "fit": "Not the right fit for the team",
    "interview": "Did not pass the interview",
    "documents": "Documents not in order",
    "no_response": "No response from the candidate",
    "position_filled": "Position already filled",
    "other": "Other",
}

# stages from which HR may still put a candidate on hold or reject them
ACTIVE_STAGES = ("applied", "shortlisted", "invited", "interviewing", "offered")


def public_status(c: dict) -> dict:
    """The candidate's own status in plain words. Never internal remarks."""
    st = c.get("stage")
    off = c.get("offer") or {}
    if st == "applied":
        code, label, msg = "under_review", "Under review", "HR is reviewing your application."
    elif st == "shortlisted":
        code, label, msg = "shortlisted", "Shortlisted", "You are shortlisted. We will invite you to the next step soon."
    elif st == "invited":
        if c.get("application_submitted_at"):
            code, label, msg = "details_submitted", "Details submitted", "Thank you. HR is checking your details and documents."
        else:
            code, label, msg = "invited", "Invited", "Please open the private link we e-mailed you and complete your details and documents."
    elif st == "interviewing":
        if c.get("interview_complete"):
            code, label, msg = "interviews_done", "Interviews completed", "Your interviews are done. HR will contact you about the next step."
        else:
            code, label, msg = "interview", "Interview", "You are in the interview stage. Your candidate page shows the times."
    elif st == "offered":
        if off.get("status") in ("signed_uploaded", "signed"):
            code, label, msg = "offer_accepted", "Offer accepted", "Thank you for accepting. HR will confirm your joining."
        else:
            code, label, msg = "offer", "Offer sent", "We have sent you an offer. Please see your candidate page."
    elif st == "joined":
        code, label, msg = "hired", "Hired", "Welcome to Nishka Jewellery."
    elif st == "on_hold":
        code, label, msg = "on_hold", "On hold", "Your application is on hold for now. We will contact you."
    elif st == "rejected":
        code, label, msg = "not_selected", "Not selected", "Thank you for your interest. We will not take this application further."
    elif st == "withdrawn":
        code, label, msg = "withdrawn", "Withdrawn", "This application was withdrawn."
    else:
        code, label, msg = "under_review", "Under review", "HR is reviewing your application."
    return {"code": code, "label": label, "message": msg, "updated_at": c.get("updated_at")}


EVENTS = {
    # event: (subject, paragraph). {title} is the job title.
    "under_review": ("Your application for {title}", "Your application for <b>{title}</b> is being reviewed again by our HR team."),
    "shortlisted": ("You are shortlisted: {title}", "Good news: you are shortlisted for <b>{title}</b>. We will send you an invitation for the next step soon."),
    "on_hold": ("Update on your application: {title}", "Your application for <b>{title}</b> is on hold for the moment. We will contact you as soon as we can continue."),
    "resumed": ("Your application is active again: {title}", "Your application for <b>{title}</b> is active again. We will be in touch with the next step."),
    "rejected": ("Your application for {title}", "Thank you for your interest in <b>{title}</b> and for the time you gave us. After careful review, we will not take your application further this time. We wish you every success."),
    "interviews_started": ("Next step: interviews for {title}", "Your application for <b>{title}</b> has moved to the interview stage. We will e-mail you each interview time, and you can see them on your candidate page."),
    "interviews_done": ("Interviews completed: {title}", "Thank you for attending your interviews for <b>{title}</b>. HR will contact you about the next step."),
    "offer_accepted": ("We received your signed offer: {title}", "Thank you for accepting our offer for <b>{title}</b>. HR will check it and confirm your joining."),
    "offer_declined": ("You declined the offer: {title}", "We have noted that you declined our offer for <b>{title}</b>. Thank you for letting us know."),
    "joined": ("Welcome to Nishka Jewellery", "Welcome to Nishka Jewellery! Your joining for <b>{title}</b> is confirmed. HR will contact you about your first day and onboarding."),
    "withdrawn": ("Your application was withdrawn: {title}", "Your application for <b>{title}</b> has been withdrawn as you asked. You are welcome to apply again in future."),
}


def mail_status(c: dict, event: str, title: Optional[str] = None):
    """Tell the candidate about a status change. A mail problem never blocks the step (queue_mail is fire-and-forget)."""
    if event not in EVENTS or not c.get("email"):
        return
    t = html.escape(title or c.get("job_title") or "the position")
    first = html.escape((c.get("full_name") or "").split()[0] if (c.get("full_name") or "").split() else "there")
    subject, para = EVENTS[event]
    queue_mail(c["email"], subject.format(title=title or c.get("job_title") or "the position"),
               f"<p>Hi {first},</p><p>{para.format(title=t)}</p><p>You can always see your current status on our careers site.</p>")
