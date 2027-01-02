"""The check of a profile warns about what sites can really see, and not about Siberia."""
import pytest

from app.services import profile_check as check


def look(zone="Europe/Moscow", language="ru-RU", geo=None, ip="203.0.113.5", opened=True, candidates=(), proxied=True, settings=None, previous=None, **signals):
    geo = {"ip": "203.0.113.5", "country_code": "RU", "country": "Russia", "city": "Kazan", "timezone": {"id": "Europe/Moscow"}} if geo is None else geo
    return check.remarks({"timezone": zone, "language": language, **signals}, geo, ip, opened, list(candidates), proxied, settings or {}, previous)


def test_a_good_profile_has_no_remarks():
    assert look() == []


@pytest.mark.parametrize("zone", ["Asia/Yekaterinburg", "Asia/Novosibirsk", "Asia/Vladivostok", "Europe/Kaliningrad"])
def test_all_of_russia_is_russia(zone):
    assert look(zone=zone, geo={"ip": "203.0.113.5", "country_code": "RU", "timezone": zone}) == []


def test_another_zone_with_the_same_time_is_fine():
    assert look(zone="Europe/Berlin", language="de-DE", geo={"query": "203.0.113.5", "country_code": "DE", "timezone": "Europe/Paris"}) == []


@pytest.mark.parametrize("proxied", [True, False])
def test_a_clock_of_another_place_is_told(proxied):
    assert look(zone="Asia/Vladivostok", proxied=proxied) == [check.CLOCK]


def test_a_blocked_test_site_is_not_a_trouble_of_the_profile():
    assert look(opened=False) == []  # cloudflare-dns.com does not open everywhere
    assert look(ip="", opened=False, geo={}) == [check.SITES]


def test_the_address_of_another_family_or_service_is_not_a_change():
    assert look(ip="2001:db8::5") == [] and look(ip="203.0.113.77") == [check.ANOTHER]


def test_a_made_up_local_name_tells_nothing():
    line = "candidate:1 1 udp 2 {} 5 typ host generation 0"
    assert look(candidates=[line.format("0b5f.local")]) == [] and look(candidates=[line.format("192.168.1.7")]) == [check.WEBRTC]


def test_a_new_browser_or_proxy_is_not_another_computer():
    one = {"hardwareConcurrency": 8, "platform": "Win32", "screen": {"width": 1920}, "webgl": {"vendor": "x"}}
    old = {"fingerprint": check.fingerprint({**one, "userAgent": "Chrome/158"}), "fingerprint_kind": check.KIND}
    assert look(previous=old, **one, userAgent="Chrome/159") == [] and look(previous=old, **{**one, "hardwareConcurrency": 4}) == [check.CHANGED]
    assert look(previous={"fingerprint": "of an older version"}, **one) == []


def test_places():
    assert check.place_of({"city": "Kazan", "country": "Russia"}) == "Kazan, Russia" and check.place_of({"country_code": "DE"}) == "DE" and check.place_of({}) == ""


@pytest.mark.parametrize("proxied", [True, False])
def test_the_address_of_a_person_does_not_go_to_the_team(proxied):
    import json

    report = {"checked_at": "now", "status": "ready", "warnings": [], "geo": {"ip": "198.51.100.7", "city": "Samara"}, "browser_ip": "198.51.100.7", "signals": {"timezone": "Europe/Samara"},
              "webrtc_candidates": ["candidate:1 1 udp 2 192.168.1.7 5 typ host"], "fingerprint": "f", "fingerprint_kind": check.KIND, "history": [], "proxied": proxied}
    sent = json.dumps(check.for_team(report))
    assert ("198.51.100.7" in sent) is proxied and "192.168.1.7" not in sent and "Europe/Samara" not in sent and check.for_team(report)["status"] == "ready"
    assert not check.for_team({**report, "proxied": None}).get("geo")
