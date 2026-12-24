from app.services import agentic_fix_service as fix


def test_reply_parser_takes_only_fixed_actions_with_six_digit_codes():
    body = "Thanks.\nFIX RESCAN 123456\nfix pause 654321\nFIX DEPLOY 111111\nFIX PAUSE 12345\n"
    found = [(m.group(1).upper(), m.group(2)) for m in fix.REPLY_RE.finditer(body)]
    assert found == [("RESCAN", "123456"), ("PAUSE", "654321")]


def test_code_hash_depends_on_action_and_code():
    assert fix._hash("RESCAN", "123456") != fix._hash("PAUSE", "123456")
    assert fix._hash("RESCAN", "123456") != fix._hash("RESCAN", "123457")
    assert fix._hash("RESCAN", "123456") == fix._hash("RESCAN", "123456")


def test_reply_parser_accepts_markdown_bold_from_mail_clients():
    body = "*FIX RESCAN 123456*\n> quoted FIX PAUSE 111111 in a quote\n*FIX PAUSE 654321*"
    found = [(m.group(1).upper(), m.group(2)) for m in fix.REPLY_RE.finditer(body)]
    assert found == [("RESCAN", "123456"), ("PAUSE", "654321")]


def test_reply_parser_accepts_each_new_safe_action():
    body = (
        "FIX RECHECK 111111\nFIX REFRESH_DATA 222222\nFIX SUMMARY_NOW 333333\nFIX SWEEPS_NOW 444444"
    )
    found = [(m.group(1).upper(), m.group(2)) for m in fix.REPLY_RE.finditer(body)]
    assert found == [
        ("RECHECK", "111111"),
        ("REFRESH_DATA", "222222"),
        ("SUMMARY_NOW", "333333"),
        ("SWEEPS_NOW", "444444"),
    ]
