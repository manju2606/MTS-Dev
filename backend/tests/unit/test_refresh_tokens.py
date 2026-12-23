import uuid

from app.core.security import create_access_token, create_refresh_token, decode_token


def test_refresh_token_is_marked_and_is_not_an_access_token():
    uid = uuid.uuid4()
    refresh = decode_token(create_refresh_token(uid))
    access = decode_token(create_access_token(uid, role="user"))
    assert refresh["type"] == "refresh"
    assert "type" not in access
    assert refresh["sub"] == str(uid) == access["sub"]
    assert refresh["exp"] > access["exp"]
