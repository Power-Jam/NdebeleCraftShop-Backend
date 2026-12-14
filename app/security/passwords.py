from functools import lru_cache
from secrets import token_urlsafe

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError


@lru_cache(maxsize=1)
def _get_hasher() -> PasswordHasher:
    return PasswordHasher()


@lru_cache(maxsize=1)
def _get_dummy_hash() -> str:
    return hash_password(token_urlsafe(32))


def hash_password(password: str) -> str:
    return _get_hasher().hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    supported_hash = password_hash is not None and password_hash.startswith("$argon2id$")
    candidate = (
        password_hash
        if supported_hash and password_hash is not None
        else _get_dummy_hash()
    )
    try:
        valid = _get_hasher().verify(candidate, password)
    except VerifyMismatchError:
        return False
    except (InvalidHashError, VerificationError):
        # Keep a malformed stored hash from bypassing the normal verification cost.
        try:
            _get_hasher().verify(_get_dummy_hash(), password)
        except VerificationError:
            pass
        return False
    return supported_hash and valid
