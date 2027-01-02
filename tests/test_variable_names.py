from app.services.variable_names import known, offer, unknown

ACCOUNTS = [{"name": "a", "extra_fields": {"email": "a", "password": "1", "secret_key": "JBSWY3DPEHPK3PXP"}}, {"name": "b", "extra_fields": {"password": "2", "two words": "x"}}]


def test_names_come_from_profiles_steps_and_shared_values():
    steps = [{"action": "extract_text", "to_var": "price"}, {"action": "set_var", "name": "city"}, {"action": "parse_var", "pattern": "{{login}}:{{pin}}"}, {"action": "start", "inputs": [{"name": "input_1"}]}]
    names = known(ACCOUNTS, steps, ["greeting"])
    assert names[0] == "password" and {"email", "price", "city", "login", "pin", "input_1", "greeting", "2fa_code", "name"} <= set(names) and "two words" not in names


def test_an_offer_follows_the_braces():
    names = ["password", "email", "pass_code"]
    assert offer("", names, empty=True) == names and offer("", names) == [] and offer("hello", names, empty=True) == []
    assert offer("hi {{pas", names) == ["password", "pass_code"] and offer("{{", names) == names and offer("{{password}} ", names) == [] and offer("{{MAIL", names) == ["email"]


def test_a_misspelt_name_is_found_before_the_run():
    assert unknown("{{ password }} {{pasword}}", ["password"]) == "pasword" and unknown("{{2fa_code}}{{timestamp}}{{name}}", []) == "" and unknown("", []) == ""
