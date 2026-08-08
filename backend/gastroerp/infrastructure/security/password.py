"""
Hashing de contraseñas con bcrypt directo (sin passlib, no está en
requirements.txt). bcrypt trunca internamente a 72 bytes; para contraseñas
más largas se hashea primero un digest para no perder entropía silenciosamente.
"""

import hashlib

import bcrypt

_MAX_BCRYPT_BYTES = 72


def _prepare(password: str) -> bytes:
    raw = password.encode("utf-8")
    if len(raw) <= _MAX_BCRYPT_BYTES:
        return raw
    return hashlib.sha256(raw).hexdigest().encode("utf-8")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_prepare(password), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(_prepare(password), password_hash.encode("utf-8"))
    except ValueError:
        return False
