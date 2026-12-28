"""a paste for a program that has not turned on bracketed paste"""
import re

REFUSED = ("the program has not turned on bracketed paste, so it would act on the line breaks or control keys in this text. "
           "nothing was sent")


def unmarked(text):
    """what can be sent, or None"""
    # without the paste marks a program takes these as keys, and a shell runs each line
    text = text.rstrip("\r\n")
    return None if re.search(r"[\x00-\x08\x0a-\x1f\x7f]", text) else text
