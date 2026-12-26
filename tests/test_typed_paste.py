"""The clipboard is typed with the right keys, only into the window where it began, and no key stays down."""
import pytest

from app.services import typed_paste as T

US, RU = 0x4090409, 0x4190419
KEYS = {US: {"a": 65, "A": 65 | 256, "1": 49, "@": 50 | 256}, RU: {"\u0444": 65, "\u0424": 65 | 256, "1": 49}}


class Fake:
    def __init__(self, leave_after=None, held=0):
        self.now, self.events, self.leave_after, self.holding, self.front = US, [], leave_after, held, 7

    def window(self):
        pressed = sum(1 for event in self.events if event[0] == "down" and event[1] < 0xA0)
        return 8 if self.leave_after is not None and pressed >= self.leave_after else self.front

    def held(self):
        self.holding -= 1
        return self.holding >= 0

    def layout(self, _):
        return self.now

    def layouts(self, _):
        return [self.now, *(row for row in (US, RU) if row != self.now)]

    def scan(self, letter, layout):
        return KEYS[layout].get(letter, -1)

    def dead(self, code, layout):
        return False

    def switch(self, _, layout):
        if layout != self.now:
            self.now = layout
            self.events.append(("layout", layout))
        return True

    def key(self, code, layout, up):
        self.events.append(("up" if up else "down", code))

    def letter(self, letter):
        self.events.append(("letter", letter))


def run(text, desktop=None, **options):
    desktop = desktop or Fake()
    return T.type_text(text, desktop, pause=lambda _: None, **options), desktop.events


def test_shift_goes_down_before_the_letter_and_up_after_it():
    assert run("aA") == (True, [("down", 65), ("up", 65), ("down", T.LSHIFT), ("down", 65), ("up", 65), ("up", T.LSHIFT)])


def test_russian_letters_switch_the_layout_and_it_comes_back():
    done, events = run("a\u0444" + "1a")
    assert done and [event for event in events if event[0] == "layout"] == [("layout", RU), ("layout", US)]
    assert ("letter", "\u0444") not in events
    assert run("\u0444")[1][-1] == ("layout", US)


def test_caps_lock_turns_shift_around_only_for_letters():
    assert ("down", T.LSHIFT) in run("a", caps=True)[1] and ("down", T.LSHIFT) not in run("A", caps=True)[1]
    assert ("down", T.LSHIFT) not in run("1", caps=True)[1] and ("down", T.LSHIFT) in run("@", caps=True)[1]


def test_a_letter_without_a_key_is_still_typed():
    assert run("\u65e5")[1] == [("letter", "\u65e5")]


def test_the_rest_never_goes_to_another_window():
    done, events = run("aaaa", Fake(leave_after=2))
    assert not done and events.count(("down", 65)) == 2 == events.count(("up", 65))


def test_stopping_and_keys_of_the_shortcut():
    stops = iter([False, True])
    done, events = run("aaa", canceled=lambda: next(stops))
    assert not done and events.count(("down", 65)) == 1
    assert run("a", Fake(held=5))[0] and run("a", Fake(held=10 ** 6)) == (False, [])


def test_no_letter_is_pressed_while_a_person_holds_a_key():
    class Person(Fake):
        def held(self):
            down = self.events.count(("down", 65))
            self.holding = self.holding + 1 if down == 1 else 0
            return 0 < self.holding < 4
    desktop, waited = Person(), []
    assert T.type_text("aa", desktop, pause=lambda seconds: waited.append((seconds, len(desktop.events)))) and waited.count((0.01, 2)) == 3


def test_a_failure_leaves_no_key_down():
    class Broken(Fake):
        def key(self, code, layout, up):
            super().key(code, layout, up)
            if code == 65 and not up:
                raise OSError("no")
    desktop = Broken()
    with pytest.raises(OSError):
        run("A", desktop)
    assert ("up", T.LSHIFT) in desktop.events


def test_a_copied_line_does_not_send_the_form():
    assert T.clean("pass\r\n") == "pass" and T.clean("a\r\nb") == "a\nb"
    events = run("a\na")[1]
    assert events[2:4] == [("down", T.LSHIFT), ("down", T.RETURN)]


def test_whose_window_it_is():
    tree = {30: 20, 20: 10, 10: 1, 40: 1, 50: 51, 51: 50}
    assert T.descends(30, 10, tree) and not T.descends(10, 10, tree) and not T.descends(40, 10, tree) and not T.descends(50, 10, tree)
