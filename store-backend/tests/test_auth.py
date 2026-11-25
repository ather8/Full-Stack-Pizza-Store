from datetime import datetime, timedelta

from jose import jwt

import auth


def test_password_hash_is_not_plaintext_and_verifies():
    hashed = auth.hash_password("s3cret")
    assert hashed != "s3cret"
    assert auth.verify_password("s3cret", hashed)


def test_wrong_password_does_not_verify():
    hashed = auth.hash_password("s3cret")
    assert not auth.verify_password("not-it", hashed)


def test_token_round_trip_keeps_subject():
    token = auth.create_access_token({"sub": "a@b.com"})
    payload = auth.decode_access_token(token)
    assert payload["sub"] == "a@b.com"
    assert "exp" in payload


def test_garbage_token_is_rejected():
    assert auth.decode_access_token("not.a.jwt") is None


def test_token_signed_with_other_key_is_rejected():
    forged = jwt.encode({"sub": "a@b.com"}, "some-other-key", algorithm="HS256")
    assert auth.decode_access_token(forged) is None


def test_expired_token_is_rejected():
    expired = jwt.encode(
        {"sub": "a@b.com", "exp": datetime.utcnow() - timedelta(minutes=1)},
        auth.secret_key,
        algorithm="HS256",
    )
    assert auth.decode_access_token(expired) is None
