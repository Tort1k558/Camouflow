"""Scenarios the project itself publishes in the scenario market. Prints them as JSON."""

from __future__ import annotations

import json


def _scenario(title, description, category, tags, inputs, steps):
    start = {"action": "start", "tag": "Start", "_required_inputs": list(inputs), "_input_labels": inputs}
    rows = [start if inputs else {"action": "start", "tag": "Start"}, *steps]
    for index, step in enumerate(rows):
        step["_pos"] = {"x": 60 + 290 * (index % 3), "y": 120 + 150 * (index // 3)}
    return {"title": title, "description": description, "category": category, "tags": tags, "version": 1, "definition": {"steps": rows}}


def _open(address="{{page_url}}", **extra):
    return {"action": "goto", "tag": "Open", "url": address, "value": address, "wait_until": "domcontentloaded", "timeout_ms": 45000, **extra}


COLUMNS = {"prices.csv": "Time;Price;Page", "site-checks.csv": "Time;State;Page", "phrases.csv": "Time;State;Phrase;Page", "addresses.csv": "Time;Profile;Address", "signins.csv": "Time;Profile;Sign-in;Page"}


def _write(tag, filename, text, **extra):
    named = {"columns": COLUMNS[filename]} if filename in COLUMNS else {}
    return {"action": "write_file", "tag": tag, "filename": filename, "value": text, **named, **extra}


END = {"action": "end", "tag": "Finish"}


def scenarios():
    return [
        _scenario("Save a table from a page",
                  "Takes the first table of a page with its columns. Open it in Excel, or let it repeat every day. Enter the address and press Run now.",
                  "Scraping", ["table", "excel", "data"], {"page_url": "Page address"}, [
                      _open(),
                      {"action": "wait_element", "tag": "Wait", "selector": "table >> nth=0", "selector_type": "css", "state": "visible", "timeout_ms": 20000},
                      {"action": "extract_text", "tag": "Read table", "selector": "table >> nth=0", "selector_type": "css", "format": "table", "to_var": "rows"},
                      _write("Save", "tables.csv", "{{rows}}"), dict(END)]),
        _scenario("Watch a price",
                  "Tells you when a price drops below your limit. Show the price on the page, set the limit and choose how often to check. Understands currency signs and separators, for example 1 299,50 zl.",
                  "E-commerce", ["price", "monitoring"], {"page_url": "Product page address", "price_selector": "Price on the page", "limit": "Save when the price is below"}, [
                      _open(),
                      {"action": "extract_text", "tag": "Read price", "selector": "{{price_selector}}", "selector_type": "css", "to_var": "price", "timeout_ms": 20000},
                      {"action": "compare", "tag": "Is it low enough?", "left_var": "price", "op": "lt", "value": "{{limit}}", "next_success_step": "Save", "next_error_step": "Finish"},
                      _write("Save", "prices.csv", "{{timestamp}};{{price}};{{page_url}}"), dict(END)]),
        _scenario("Check that a site works",
                  "Opens a page and waits for something that must be there. Choose how often to check, and you are told when the site stops working and when it is back.",
                  "QA", ["uptime", "monitoring"], {"page_url": "Page address", "element": "Element that must be on the page"}, [
                      _open(next_error_step="Write problem"),
                      {"action": "wait_element", "tag": "Look for element", "selector": "{{element}}", "selector_type": "css", "state": "visible", "timeout_ms": 20000,
                       "next_success_step": "Write OK", "next_error_step": "Write problem"},
                      _write("Write OK", "site-checks.csv", "{{timestamp}};OK;{{page_url}}", next_success_step="Finish"),
                      _write("Write problem", "site-checks.csv", "{{timestamp}};PROBLEM;{{page_url}}"), dict(END)]),
        _scenario("See which profiles are still signed in",
                  "Looks for something that only a signed-in person sees, such as your name or Sign out. Choose all your profiles: one table tells where you are signed in (IN in the file) and where to sign in again (OUT). Needs CamouFlow 0.10.23 or newer.",
                  "Utility", ["profiles", "accounts", "sign-in"], {"page_url": "Page address", "element": "What only a signed-in person sees"}, [
                      _open(next_error_step="Write unknown"),
                      {"action": "wait_element", "tag": "Look for it", "selector": "{{element}}", "selector_type": "css", "state": "visible", "timeout_ms": 15000,
                       "next_success_step": "Write in", "next_error_step": "Write out"},
                      _write("Write in", "signins.csv", "{{timestamp}};{{name}};IN;{{page_url}}", next_success_step="Finish"),
                      _write("Write out", "signins.csv", "{{timestamp}};{{name}};OUT;{{page_url}}", next_success_step="Finish"),
                      _write("Write unknown", "signins.csv", "{{timestamp}};{{name}};PAGE DID NOT OPEN;{{page_url}}"), dict(END)]),
        _scenario("Find a phrase on a page",
                  "Tells you when words such as In stock appear on a page or disappear from it. Enter the address and the words and choose how often to check.",
                  "QA", ["text", "stock", "monitoring"], {"page_url": "Page address", "phrase": "Phrase to look for"}, [
                      _open(),
                      {"action": "extract_text", "tag": "Read page", "selector": "body", "selector_type": "css", "format": "visible", "to_var": "page_text"},
                      {"action": "compare", "tag": "Is it there?", "left_var": "page_text", "op": "contains", "value": "{{phrase}}", "next_success_step": "Write found", "next_error_step": "Write missing"},
                      _write("Write found", "phrases.csv", "{{timestamp}};FOUND;{{phrase}};{{page_url}}", next_success_step="Finish"),
                      _write("Write missing", "phrases.csv", "{{timestamp}};MISSING;{{phrase}};{{page_url}}"), dict(END)]),
        _scenario("Save the text of a page",
                  "Saves all visible text of a page to a new file, for reading or processing. Enter the address and press Run now.",
                  "Scraping", ["text", "archive"], {"page_url": "Page address"}, [
                      _open(),
                      {"action": "extract_text", "tag": "Read page", "selector": "body", "selector_type": "css", "format": "visible", "to_var": "page_text"},
                      _write("Save", "page-{{timestamp}}.txt", "{{page_url}}\n\n{{page_text}}"), dict(END)]),
        _scenario("Check the address of every profile",
                  "Shows which IP address sites see for each profile. Choose all your profiles: the same address in two rows means a shared or missing proxy. The address is read from api.ipify.org.",
                  "Utility", ["proxy", "ip", "profiles"], {}, [
                      _open("https://api.ipify.org/"),
                      {"action": "extract_text", "tag": "Read address", "selector": "body", "selector_type": "css", "to_var": "address"},
                      _write("Save", "addresses.csv", "{{timestamp}};{{name}};{{address}}"), dict(END)]),
    ]


if __name__ == "__main__":
    print(json.dumps(scenarios(), ensure_ascii=False, indent=1))
