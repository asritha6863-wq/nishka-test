"""Authentication helper functions."""
import bcrypt
import re
import secrets
import string
import hmac


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))


# Sentinel used when an employee has no Date of Birth on record. Kept as the
# legacy default so accounts created before DOB-defaults still work.
DEFAULT_PASSWORD_FALLBACK = "1"


def default_password_from_dob(date_of_birth) -> str:
    """Derive an employee's DEFAULT password from their Date of Birth as
    DDMMYYYY (e.g. '1986-10-25' -> '25101986').

    Accepts an ISO date string (with or without a time component) or a
    date/datetime object. Falls back to ``DEFAULT_PASSWORD_FALLBACK`` ('1')
    when the DOB is missing or unparseable, so every employee always has a
    usable default. This is the single source of truth for the default
    password — used by the admin "reset to default" flow and employee import.
    """
    if not date_of_birth:
        return DEFAULT_PASSWORD_FALLBACK
    s = str(date_of_birth).strip()
    if not s:
        return DEFAULT_PASSWORD_FALLBACK
    # ISO 'YYYY-MM-DD' (optionally followed by 'T...' / ' ...').
    m = re.match(r'^(\d{4})-(\d{2})-(\d{2})', s)
    if m:
        year, month, day = m.group(1), m.group(2), m.group(3)
        return f"{day}{month}{year}"
    # Already DD/MM/YYYY or DD-MM-YYYY.
    m = re.match(r'^(\d{2})[/-](\d{2})[/-](\d{4})$', s)
    if m:
        return f"{m.group(1)}{m.group(2)}{m.group(3)}"
    return DEFAULT_PASSWORD_FALLBACK


def derive_initial_password(date_of_birth, supplied_password=None) -> str:
    """Single default-password policy for every NEW account, regardless of the
    creation path (manual API, full-employee create, Excel import):

    - Date of Birth present  -> DDMMYYYY (via ``default_password_from_dob``)
    - else, a password was supplied -> use it
    - else -> the fallback '1'

    This mirrors the Excel-import behaviour so all creation paths agree on the
    same rule (DOB always wins when on record).
    """
    if date_of_birth:
        return default_password_from_dob(date_of_birth)
    if supplied_password:
        return supplied_password
    return DEFAULT_PASSWORD_FALLBACK


def validate_password_strength(password: str) -> dict:
    """
    Validate password strength - Strong requirements:
    - Minimum 8 characters
    - At least 1 uppercase letter
    - At least 1 lowercase letter
    - At least 1 number
    - At least 1 special character (!@#$%^&*()_+-=[]{}|;:,.<>?)
    """
    errors = []
    
    if len(password) < 8:
        errors.append("Password must be at least 8 characters long")
    if not re.search(r'[A-Z]', password):
        errors.append("Password must contain at least 1 uppercase letter")
    if not re.search(r'[a-z]', password):
        errors.append("Password must contain at least 1 lowercase letter")
    if not re.search(r'\d', password):
        errors.append("Password must contain at least 1 number")
    if not re.search(r'[!@#$%^&*()_+\-=\[\]{}|;:,.<>?]', password):
        errors.append("Password must contain at least 1 special character (!@#$%^&*()_+-=[]{}|;:,.<>?)")
    
    return {
        "is_valid": len(errors) == 0,
        "errors": errors,
        "strength": "strong" if len(errors) == 0 else ("medium" if len(errors) <= 2 else "weak")
    }


def generate_temporary_password() -> str:
    """Generate a secure temporary password that meets all requirements"""
    uppercase = secrets.choice(string.ascii_uppercase)
    lowercase = secrets.choice(string.ascii_lowercase)
    digit = secrets.choice(string.digits)
    special = secrets.choice('!@#$%^&*()_+-=')
    
    remaining_length = 8
    all_chars = string.ascii_letters + string.digits + '!@#$%^&*()_+-='
    remaining = ''.join(secrets.choice(all_chars) for _ in range(remaining_length))
    
    password_list = list(uppercase + lowercase + digit + special + remaining)
    secrets.SystemRandom().shuffle(password_list)
    
    return ''.join(password_list)


# ---------------------------------------------------------------------------
# pt.142 — Password policy: stop staff keeping their DOB/birthday default.
# ---------------------------------------------------------------------------
def is_dob_default(password: str, date_of_birth) -> bool:
    """True when `password` (plaintext) exactly equals the user's DOB-derived
    default (DDMMYYYY). The no-DOB fallback ('1') is NOT treated as a DOB lock."""
    if not password:
        return False
    dob_default = default_password_from_dob(date_of_birth)
    if dob_default == DEFAULT_PASSWORD_FALLBACK:
        return False
    return hmac.compare_digest(str(password), str(dob_default))


def still_on_dob_default(password_hash: str, date_of_birth) -> bool:
    """True when the STORED bcrypt hash still verifies against the DOB default —
    i.e. the user never changed their birthday password. Works for both the
    password and the OTP login paths (no plaintext needed). Verifies a candidate
    plaintext against the stored hash (the correct bcrypt way — never compares
    two hashes)."""
    if not password_hash:
        return False
    dob_default = default_password_from_dob(date_of_birth)
    if dob_default == DEFAULT_PASSWORD_FALLBACK:
        return False
    try:
        return verify_password(dob_default, password_hash)
    except Exception:
        return False


def still_on_default_password(password_hash: str, date_of_birth) -> bool:
    """True when the stored hash is still the account's default: the DOB (DDMMYYYY) or, with no DOB on file, the fallback."""
    if not password_hash:
        return False
    try:
        return verify_password(default_password_from_dob(date_of_birth), password_hash)
    except Exception:
        return False


def is_weak_new_password(new_password: str, date_of_birth):
    """Reject disallowed new passwords. Returns a human-readable reason string
    when the password is not allowed, or None when it is acceptable. Blocks the
    DOB/birthday default and any all-numeric password."""
    if not new_password:
        return "Password is required"
    if new_password.isdigit():
        return "Password cannot be all numbers"
    if is_dob_default(new_password, date_of_birth):
        return "Password cannot be your date of birth"
    return None
