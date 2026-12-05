from app.security.auth import hash_password, verify_password, create_access_token, decode_access_token


def test_password_hash_is_not_plaintext():
    h = hash_password("correct horse battery staple")
    assert h != "correct horse battery staple"
    assert h.startswith("$argon2")


def test_verify_password_succeeds_for_correct_password():
    h = hash_password("s3cret!")
    assert verify_password("s3cret!", h) is True


def test_verify_password_fails_for_wrong_password():
    h = hash_password("s3cret!")
    assert verify_password("wrong", h) is False


def test_token_roundtrip_contains_subject_and_role():
    token = create_access_token("alice", "ADMIN")
    payload = decode_access_token(token)
    assert payload["sub"] == "alice"
    assert payload["role"] == "ADMIN"


def test_tampered_token_is_rejected():
    token = create_access_token("alice", "ADMIN")
    tampered = token[:-1] + ("a" if token[-1] != "a" else "b")
    assert decode_access_token(tampered) is None


def test_garbage_token_is_rejected():
    assert decode_access_token("not.a.jwt") is None
