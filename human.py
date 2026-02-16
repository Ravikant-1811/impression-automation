"""Human-paced browser input.

Search engines fingerprint automation partly on timing: send_keys() types a
whole query in microseconds and submits with no pause, which no person does.
These helpers spread the same actions over realistic intervals.
"""
import random
import time

from selenium.webdriver.common.keys import Keys

# Gaps between keystrokes for an average typist (~55 wpm), plus the longer
# pauses people leave at word boundaries and when they stop to think.
KEY_GAP = (0.06, 0.19)
WORD_PAUSE = (0.12, 0.35)
THINK_PAUSE = (0.40, 1.10)
THINK_CHANCE = 0.08

# Time to take in a freshly loaded page before touching anything.
PAGE_PAUSE = (0.9, 2.2)
# Time spent looking at a result page before reading it off.
READ_PAUSE = (1.5, 3.5)


def pause(low, high=None):
    """Sleep a random interval: pause(0.5, 2) or pause(PAGE_PAUSE)."""
    if high is None:
        low, high = low
    time.sleep(random.uniform(low, high))


def human_type(element, text, submit=False):
    """Type text one character at a time, at human speed.

    With submit=True, waits the way someone re-reads a query before pressing
    Enter, then sends Return.
    """
    for ch in text:
        element.send_keys(ch)
        pause(KEY_GAP)
        if ch == " ":
            pause(WORD_PAUSE)
        elif random.random() < THINK_CHANCE:
            pause(THINK_PAUSE)
    if submit:
        pause(THINK_PAUSE)
        element.send_keys(Keys.RETURN)
