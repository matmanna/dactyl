import os
import sys

from harness import check, finish

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."))
import keyevent

for payload, want in [
        ({"key": "key_h", "mods": "ctrl", "text": "", "action": "press"}, {"key": "ctrl+h"}),
        ({"key": "key_h", "mods": "ctrl", "action": "release"}, None),
        ({"key": "key_h", "text": "h"}, {"text": "h"}),
        ({"key": "key_h", "mods": "shift", "text": "H"}, {"text": "H"}),
        ({"key": "digit_4", "mods": "alt"}, {"key": "alt+4"}),
        ({"key": "backslash", "mods": "ctrl"}, {"key": "ctrl+\\"}),
        ({"key": "enter", "text": "\r"}, {"key": "enter"}),
        ({"key": "arrow_up", "mods": ["ctrl", "shift"]}, {"key": "ctrl+shift+up"}),
        ({"key": "digit_1", "mods": ["opt", "Shift"]}, {"key": "alt+shift+1"}),
        ({"key": "ctrl+c"}, {"key": "ctrl+c"}),
        ({"keybinding": "enter"}, {"key": "enter"})]:
    check(str(payload), keyevent.typed(payload) == want, keyevent.typed(payload))
finish("key events")
