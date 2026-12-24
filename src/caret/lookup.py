"""Looks words up on the web, after the user has agreed to send exactly those words.

What comes back is untrusted: it helps word a question, and is never run or treated as an instruction.
"""

from __future__ import annotations

from collections.abc import Iterable

MOST_WORDS = 100  # characters
# shortcut: no search source is chosen yet, so Caret only offers a search in the browser. Set the name and fill in look_up.
SOURCE = ""


class LookupFailed(Exception):
    """No answer. The message is safe to show."""


def look_up(words: str) -> list[str]:
    """A few short results for the approved words. Raises LookupFailed when the source is blocked, slow or broken.

    It must use https, follow no redirect to another site, run nothing from a page, and limit its own time and size.
    """
    return []


def tidy(results: Iterable[str]) -> list[str]:
    """At most five single lines, whatever the source sends."""
    lines = (" ".join(str(result).split())[:200] for _, result in zip(range(5), results))
    return [line for line in lines if line]
