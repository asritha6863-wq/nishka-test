"""CV reading and automatic scoring against a job.

Score = skills + experience + projects + education, each out of its weight (default 40 / 25 / 20 / 15 = 100).
The weights live on the job (`scoring_weights`), so HR can change them per job later. The scoring is deliberately simple and explainable:
every part returns what it found, so a recruiter can see why a CV got its mark."""
import io
import re
import zipfile
from datetime import date
from typing import Dict, List, Optional, Tuple

MAX_CV_BYTES = 5 * 1024 * 1024
DEFAULT_WEIGHTS = {"skills": 40, "experience": 25, "projects": 20, "education": 15}
TEXT_LIMIT = 60000


class CvError(ValueError):
    """The file cannot be accepted (message is shown to the applicant as it is)."""


def sniff(data: bytes) -> Optional[str]:
    """'pdf' or 'docx' from the file content itself (the file name and the browser's content type are not trusted)."""
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if "word/document.xml" in z.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            return None
    return None


_CID = re.compile(r"\(cid:\d+\)")


def clean_cv_text(text: str) -> str:
    """PDF text as people read it: '(cid:127)' and similar marks (bullets and symbols the PDF font does not name) become a bullet."""
    t = _CID.sub("•", text or "")
    return re.sub(r"•\s*•+", "•", t)


def extract_text(data: bytes, kind: str) -> str:
    try:
        if kind == "pdf":
            import pdfplumber
            out: List[str] = []
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                for page in pdf.pages[:25]:
                    out.append(page.extract_text() or "")
            return clean_cv_text("\n".join(out))[:TEXT_LIMIT]
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > 60 * 1024 * 1024:          # zip bomb guard
                raise CvError("This file could not be read. Upload a normal PDF or DOCX.")
            xml = z.read("word/document.xml").decode("utf-8", "ignore")
        xml = re.sub(r"</w:p>", "\n", xml)
        return re.sub(r"<[^>]+>", "", xml)[:TEXT_LIMIT]
    except CvError:
        raise
    except Exception:  # noqa: BLE001  (scanned or damaged files still go into the bank, they just get no text score)
        return ""


# --------------------------------------------------------------------------- scoring
_EDU_LEVELS: List[Tuple[int, str, re.Pattern]] = [
    (5, "Doctorate", re.compile(r"\b(ph\.?d|doctorate|doctoral)\b", re.I)),
    (4, "Master's", re.compile(r"\b(master'?s?|m\.?sc|m\.?b\.?a|m\.?a\.?|m\.?eng|m\.?tech|postgraduate)\b", re.I)),
    (3, "Bachelor's", re.compile(r"\b(bachelor'?s?|b\.?sc|b\.?a\.?|b\.?eng|b\.?tech|b\.?com|b\.?b\.?a|undergraduate|degree)\b", re.I)),
    (2, "Diploma", re.compile(r"\b(diploma|associate degree|certificate)\b", re.I)),
    (1, "High school", re.compile(r"\b(high school|secondary school|hsc|ssc|a-levels?|o-levels?)\b", re.I)),
]


def education_level(text: str) -> Tuple[int, str]:
    for lvl, name, rx in _EDU_LEVELS:
        if rx.search(text or ""):
            return lvl, name
    return 0, ""


def _has_term(text: str, term: str) -> bool:
    t = term.strip().lower()
    if not t:
        return False
    return re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", text) is not None


def years_of_experience(text: str, today: Optional[date] = None) -> float:
    """The larger of: an explicit 'N years' statement, or the total span covered by year ranges (2015 - 2020, 2019 - present)."""
    today = today or date.today()
    best = 0.0
    for m in re.finditer(r"(\d{1,2})(?:\.\d)?\s*\+?\s*(?:years?|yrs?)\b", text, re.I):
        n = float(m.group(1))
        if n <= 45:
            best = max(best, n)
    spans: List[Tuple[int, int]] = []
    for m in re.finditer(r"\b((?:19|20)\d{2})\s*(?:-|–|—|to)\s*((?:19|20)\d{2}|present|current|now|date)\b", text, re.I):
        a = int(m.group(1))
        b = today.year if m.group(2).isalpha() else int(m.group(2))
        if a <= b <= today.year + 1 and b - a <= 45:
            spans.append((a, b))
    spans.sort()
    total, cur_a, cur_b = 0, None, None
    for a, b in spans:
        if cur_a is None:
            cur_a, cur_b = a, b
        elif a <= cur_b:
            cur_b = max(cur_b, b)
        else:
            total += cur_b - cur_a
            cur_a, cur_b = a, b
    if cur_a is not None:
        total += cur_b - cur_a
    return float(min(max(best, total), 45))


def score_cv(text: str, job: dict) -> Dict:
    """Returns {"total", "skills", "experience", "projects", "education", "weights", "details"}. All marks are out of the job's weights."""
    w = {**DEFAULT_WEIGHTS, **(job.get("scoring_weights") or {})}
    low = (text or "").lower()
    req = job.get("requirements") or {}
    details: Dict = {}

    # skills: how many of the listed technical skills appear in the CV
    wanted = [s for s in (req.get("technical_skills") or []) if s.strip()]
    if not wanted:                                           # nothing listed: use the words of the job title
        wanted = [t for t in re.findall(r"[A-Za-z][A-Za-z+#.]{2,}", job.get("title") or "") if t.lower() not in {"the", "and", "for", "senior", "junior", "lead"}]
    found = [s for s in wanted if _has_term(low, s)]
    skills_ratio = (len(found) / len(wanted)) if wanted else 0.0
    details["skills"] = {"wanted": wanted, "found": found}

    # experience: years found against the minimum asked
    years = years_of_experience(text or "")
    need = float(job.get("min_years") or req.get("min_years") or 0)
    exp_ratio = (min(1.0, years / need) if need > 0 else (1.0 if years > 0 else 0.5))
    details["experience"] = {"years_found": years, "years_needed": need}

    # projects: a projects section or project mentions
    n_proj = len(re.findall(r"\bprojects?\b", low))
    has_section = re.search(r"^\s*(key |major |personal |academic )?projects?\b", text or "", re.I | re.M) is not None
    proj_ratio = min(1.0, (n_proj + (2 if has_section else 0)) / 4)
    details["projects"] = {"mentions": n_proj, "has_section": has_section}

    # education: highest level in the CV against the level the job asks for
    cv_lvl, cv_name = education_level(text or "")
    req_lvl, req_name = education_level(req.get("education") or "")
    if req_lvl:
        edu_ratio = min(1.0, cv_lvl / req_lvl) if cv_lvl else 0.0
    else:
        edu_ratio = 1.0 if cv_lvl else 0.5
    details["education"] = {"cv_level": cv_name or None, "required_level": req_name or None}

    parts = {"skills": skills_ratio, "experience": exp_ratio, "projects": proj_ratio, "education": edu_ratio}
    marks = {k: round(parts[k] * float(w[k]), 1) for k in parts}
    return {"total": round(sum(marks.values()), 1), **marks, "weights": w, "details": details}
