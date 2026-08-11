"""Tests for the parts of outbound calling that do not need a phone line.

The call itself needs Twilio, LiveKit and a person to pick up. Everything that
decides what happens around the call - how a SIP code is read, whether to try
again, who must never be dialled - is ordinary logic and is tested here.
"""

import json

import pytest

from agent import parse_dial_request
from outbound import optout
from outbound.alerts import ALERTS, DialRequest, Recipient, Severity, get_alert
from outbound.outcomes import (
    Outcome,
    classify_sip_status,
    destination_slug,
    mask_phone,
    retry_rule,
    should_retry,
    sip_user,
)
from prompts import build_opening_script


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (486, Outcome.BUSY),
        (600, Outcome.BUSY),
        (603, Outcome.DECLINED),
        (480, Outcome.NO_ANSWER),
        (408, Outcome.NO_ANSWER),
        (487, Outcome.NO_ANSWER),
        (404, Outcome.FAILED),
        (403, Outcome.FAILED),
        (503, Outcome.TRUNK_ERROR),
        (500, Outcome.TRUNK_ERROR),
        (401, Outcome.TRUNK_ERROR),
        ("486", Outcome.BUSY),
        (None, Outcome.FAILED),
        ("not a code", Outcome.FAILED),
    ],
)
def test_sip_codes_map_to_outcomes(code, expected) -> None:
    assert classify_sip_status(code) is expected


def test_completed_and_opted_out_are_the_only_terminal_outcomes() -> None:
    terminal = {o for o in Outcome if o.is_terminal}
    assert terminal == {Outcome.COMPLETED, Outcome.OPTED_OUT}


def test_a_completed_call_is_never_redialled() -> None:
    assert not should_retry(Outcome.COMPLETED, Severity.CRITICAL, attempt=1)


def test_an_opt_out_is_never_redialled_even_for_a_critical_alert() -> None:
    assert not should_retry(Outcome.OPTED_OUT, Severity.CRITICAL, attempt=1)


def test_critical_alerts_retry_harder_than_advisories() -> None:
    critical = retry_rule(Outcome.NO_ANSWER, Severity.CRITICAL)
    advisory = retry_rule(Outcome.NO_ANSWER, Severity.ADVISORY)
    assert critical.max_attempts > advisory.max_attempts
    assert critical.delay_seconds < advisory.delay_seconds


def test_busy_comes_back_sooner_than_no_answer() -> None:
    busy = retry_rule(Outcome.BUSY, Severity.CRITICAL)
    no_answer = retry_rule(Outcome.NO_ANSWER, Severity.CRITICAL)
    assert busy.delay_seconds < no_answer.delay_seconds


def test_a_decline_stops_after_one_extra_try_on_a_critical_alert() -> None:
    assert should_retry(Outcome.DECLINED, Severity.CRITICAL, attempt=1)
    assert not should_retry(Outcome.DECLINED, Severity.CRITICAL, attempt=2)


def test_a_decline_is_not_redialled_for_a_warning() -> None:
    assert not should_retry(Outcome.DECLINED, Severity.WARNING, attempt=1)


def test_retries_stop_at_the_attempt_ceiling() -> None:
    rule = retry_rule(Outcome.NO_ANSWER, Severity.WARNING)
    assert should_retry(Outcome.NO_ANSWER, Severity.WARNING, rule.max_attempts - 1)
    assert not should_retry(Outcome.NO_ANSWER, Severity.WARNING, rule.max_attempts)


def test_mask_phone_keeps_only_the_ends() -> None:
    assert mask_phone("+919876543210") == "+91*******210"
    assert mask_phone("12345") == "12345"


@pytest.mark.parametrize(
    ("destination", "expected"),
    [
        ("+919876543210", "9876543210"),
        ("+91 98765 43210", "9876543210"),
        # Linphone destinations have no digits at all, which is exactly what a
        # digits-only slug would silently reduce to an empty string.
        ("rakshak-demo", "rakshak-demo"),
        ("sip:rakshak-demo@sip.linphone.org", "rakshak-demo"),
        ("Rakshak_Demo", "rakshak-demo"),
    ],
)
def test_destination_slug_handles_numbers_and_sip_usernames(
    destination, expected
) -> None:
    assert destination_slug(destination) == expected


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        # LiveKit rejects a full SIP URI with a 400, and a full SIP URI is
        # exactly what a provider hands you, so it has to be reduced first.
        ("sip:rakshak-demo@sip.linphone.org", "rakshak-demo"),
        ("rakshak-demo", "rakshak-demo"),
        ("+919876543210", "+919876543210"),
        ("  +919876543210  ", "+919876543210"),
    ],
)
def test_sip_user_reduces_what_livekit_will_not_accept(given, expected) -> None:
    assert sip_user(given) == expected


def test_destination_slug_is_never_empty() -> None:
    assert destination_slug("") == "caller"
    assert destination_slug("@@@") == "caller"


def test_opt_out_works_for_a_linphone_destination(register) -> None:
    """The whole register is useless on the Linphone path if this regresses."""
    register.add("rakshak-demo", reason="asked not to be called")
    assert register.is_opted_out("rakshak-demo")
    assert register.is_opted_out("sip:rakshak-demo@sip.linphone.org")
    assert not register.is_opted_out("someone-else")


@pytest.fixture
def register(tmp_path, monkeypatch):
    """An empty do-not-call register, isolated from the real one."""
    monkeypatch.setattr(optout, "OPT_OUT_PATH", tmp_path / "opt_out.json")
    return optout


def test_opt_out_round_trip(register) -> None:
    assert not register.is_opted_out("+919876543210")
    assert register.add("+919876543210", reason="asked not to be called")
    assert register.is_opted_out("+919876543210")
    assert register.remove("+919876543210")
    assert not register.is_opted_out("+919876543210")


def test_opt_out_matches_across_number_formatting(register) -> None:
    register.add("+91 98765 43210")
    assert register.is_opted_out("+919876543210")
    assert register.is_opted_out("+91-98765-43210")


def test_opt_out_is_not_duplicated(register) -> None:
    assert register.add("+919876543210")
    assert not register.add("+919876543210")
    assert len(register.all_entries()) == 1


def test_removing_a_number_that_was_never_added(register) -> None:
    assert not register.remove("+919999999999")


def test_dial_request_survives_the_job_metadata_round_trip() -> None:
    original = DialRequest(
        phone_number="+919876543210",
        alert_key="flood",
        recipient=Recipient(
            phone="+919876543210",
            name="सुनीता देवी",
            district="दरभंगा",
            village="कमतौल",
            notes="अकेली बुज़ुर्ग महिला",
            attempt=2,
        ),
        trunk_id="ST_test",
        window_hi="अगले छह घंटों में",
        call_id="abc123",
    )

    restored = DialRequest.from_dict(json.loads(json.dumps(original.to_dict())))

    assert restored.phone_number == original.phone_number
    assert restored.alert_key == "flood"
    assert restored.recipient.name == "सुनीता देवी"
    assert restored.recipient.notes == "अकेली बुज़ुर्ग महिला"
    assert restored.recipient.attempt == 2
    assert restored.trunk_id == "ST_test"
    assert restored.call_id == "abc123"


def test_a_browser_session_is_not_mistaken_for_a_call() -> None:
    assert parse_dial_request(None) is None
    assert parse_dial_request("") is None
    assert parse_dial_request("   ") is None
    assert parse_dial_request("not json") is None
    assert parse_dial_request('{"alert": "flood"}') is None  # no number to dial


def test_job_metadata_with_a_number_is_an_outbound_call() -> None:
    dial = parse_dial_request(
        json.dumps({"phone_number": "+919876543210", "alert": "flood"})
    )
    assert dial is not None
    assert dial.alert.key == "flood"


def test_an_unknown_alert_names_the_valid_ones() -> None:
    with pytest.raises(KeyError, match="flood"):
        get_alert("tsunami")


@pytest.fixture
def recipient() -> Recipient:
    return Recipient(
        phone="+919876543210",
        name="सुनीता देवी",
        district="दरभंगा",
        village="कमतौल",
    )


def test_the_opening_says_who_why_and_how_to_stop(recipient) -> None:
    alert = get_alert("flood")
    opening = build_opening_script(alert, recipient, alert.default_window_hi)

    assert "रक्षक" in opening  # who
    assert "दरभंगा" in opening  # why this household
    assert "मुझे कॉल मत कीजिए" in opening  # how to stop
    assert "पैसा" in opening  # and that we will never ask for money

    # Who, why and how to stop all land inside the first two sentences.
    first_two = "।".join(opening.split("।")[:2])
    assert "रक्षक" in first_two
    assert "दरभंगा" in first_two


def test_the_opening_leads_with_the_action_on_a_critical_alert(recipient) -> None:
    alert = get_alert("flood")
    opening = build_opening_script(alert, recipient, alert.default_window_hi)
    assert "सबसे ज़रूरी बात" in opening
    assert alert.action_hi in opening


def test_a_welfare_check_does_not_announce_itself_as_a_warning(recipient) -> None:
    alert = get_alert("welfare_check")
    opening = build_opening_script(alert, recipient, "")
    assert "चेतावनी कॉल" not in opening
    assert "हाल-चाल" in opening
    assert "मुझे कॉल मत कीजिए" in opening  # opt-out is offered either way


def test_a_second_attempt_acknowledges_the_first(recipient) -> None:
    alert = get_alert("flood")
    first = build_opening_script(alert, recipient, alert.default_window_hi, attempt=1)
    second = build_opening_script(alert, recipient, alert.default_window_hi, attempt=2)
    assert "थोड़ी देर पहले" not in first
    assert "थोड़ी देर पहले" in second


def test_the_opening_works_without_a_name_or_district() -> None:
    alert = get_alert("cyclone")
    opening = build_opening_script(alert, Recipient(phone="+919876543210"), "कल")
    assert opening.startswith("नमस्ते।")
    assert "{district}" not in opening
    assert "{window}" not in opening


def test_every_alert_renders_without_leftover_placeholders(recipient) -> None:
    for key in ALERTS:
        alert = get_alert(key)
        opening = build_opening_script(alert, recipient, alert.default_window_hi)
        assert "{" not in opening, f"{key} left a placeholder unfilled"
        assert alert.checklist_hi, f"{key} has nothing to ask"
