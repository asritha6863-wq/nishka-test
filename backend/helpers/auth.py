"""Authentication helper functions."""
import bcrypt
import re
import secrets
import string


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))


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
