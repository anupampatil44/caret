"""Looks things up on the web, so Caret can ask a better question about them.

Nobody approves each search, so two rules decide what may leave this PC: `sendable` for a short name from the request, and
`everyday` for something to do in an app.
What comes back is untrusted. It helps word a question, and is never run or treated as an instruction.
"""

from __future__ import annotations

import json
import logging
import re
import textwrap
import threading
import time
import urllib.request
from collections.abc import Callable, Iterable
from urllib.parse import urlencode

from caret import __version__

SERVICES = {"parallel": "Parallel", "google": "Google"}
LINKS = ("https://parallel.ai/customer-terms", "https://parallel.ai/privacy-policy")
MOST_WORDS, MOST_BYTES = 60, 500_000
SECONDS = 12  # for the whole search
log = logging.getLogger("caret")

# File names, paths, addresses of any kind, phone numbers and long numbers.
_PRIVATE = re.compile(r"""["“”@/\\?&=:<>]|\.(?=\w*[a-z])\w|\d{5,}|\d(?:[\s().+-]*\d){6,}""", re.IGNORECASE)
_QUOTED = re.compile(r"""["“](.+?)["”]|(?<!\w)['‘](.+?)['’](?!\w)""")
_DICTATED = r"\b(?:type|write|enter|say|saying|says|tell|send|text|message|email|e-mail|reply|post|paste|note|jot)\b"


def sendable(words: str, request: str) -> str:
    """The words if they may be sent, or "" when they could be private."""
    words = " ".join(words.split())
    found = request.casefold().find(words.casefold())
    if not words or len(words) > MOST_WORDS or found < 0 or _PRIVATE.search(words):
        return ""
    if any(words.casefold() in "".join(quoted).casefold() for quoted in _QUOTED.findall(request)):
        return ""
    before = request[:found]
    private = re.search(_DICTATED, before, re.IGNORECASE) or re.search(r"\bmy\s+$", before, re.IGNORECASE)  # the web can't know what "my" things are
    return "" if private else words


# Ordinary words for doing things in an app. No names, and nothing about health, money or work.
_EVERYDAY = set("""
a an the this that these those it its them all every each any some more less one two three both other another next previous last first second third new old same again now
to in into on onto of off at by for from with without and or not as up down out over under between back away here there than so only just about what which who when where how why if because while instead
i me you be is are was do does make made let get go going put take keep turn set use show hide see look view find open close start stop begin end pause play resume skip repeat shuffle
add remove delete clear undo redo cut copy paste move drag drop insert change edit replace rename save export import print download upload share send reply forward archive snooze
mark unmark pin unpin star flag mute unmute block unblock follow unfollow like unlike subscribe unsubscribe join leave record capture crop rotate flip resize zoom scroll select choose pick click tap press
switch swap sort filter group ungroup split merge combine join wrap align center centre indent number count sum highlight underline draw fill paint erase blur sharpen brighten darken lighten
freeze unfreeze lock unlock expand collapse minimize maximize refresh reload update install connect disconnect enable disable allow reset restore schedule remind translate
bigger smaller larger wider narrower taller shorter longer higher lower louder quieter brighter darker lighter faster slower better clearer full half normal default automatic automatically
big small large wide tall short long high low loud quiet bright dark light fast slow bold italic plain empty blank hidden visible online offline public private read unread
black white red green blue yellow orange purple pink brown grey gray colour color colours colors
page pages line lines row rows column columns cell cells table tables chart charts graph list lists bullet bullets heading headings title titles text word words letter letters font fonts size
space spacing margin margins border borders header footer footnote numbers numbering top bottom left right side middle corner edge background foreground front
picture pictures image images photo photos video videos audio sound music song songs track album playlist lyrics captions subtitles volume speed quality camera microphone screen screenshot
window windows tab tabs menu menus toolbar sidebar panel button buttons link links bar box field settings options preferences mode theme layout view history bookmark bookmarks
file files folder folders document documents sheet slide slides note notes message messages email emails mail chat chats comment comments post posts notification notifications
inbox spam trash bin draft drafts attachment attachments reminder reminders alarm timer event calendar map
today tomorrow yesterday later time date day week month year minute minutes hour hours scientific calculator people everyone hearing seeing moving
changes changed since black-and-white
""".split())


def everyday(task: str) -> bool:
    """Whether something to do in an app may be searched for: a few words, and every one of them ordinary."""
    words = task.casefold().rstrip(".!? ").split()
    return 0 < len(words) <= 10 and all(word.strip(",") in _EVERYDAY for word in words)


def look_up(words: str, service: str, stop: threading.Event) -> list[str]:
    """A few short results, or none if the service is blocked, slow or broken. `words` must have passed `sendable` or `everyday`."""
    deadline, results = time.monotonic() + SECONDS, []

    def over() -> bool:
        return stop.is_set() or time.monotonic() > deadline

    def fetch() -> None:
        try:
            results.extend({"parallel": _parallel, "google": _google}[service](words, over))
        except Exception:  # a web service can fail in any way, and the user gets a plain question instead
            log.warning("web search failed", exc_info=True)
    worker = threading.Thread(target=fetch, daemon=True)
    worker.start()
    while worker.is_alive() and not over():
        worker.join(0.1)
    return [] if worker.is_alive() else tidy(results)


def tidy(results: Iterable[str]) -> list[str]:
    """At most four single lines, whatever the service sends."""
    lines = (" ".join(str(result).split())[:400] for _, result in zip(range(4), results))
    return [line for line in lines if line]


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None  # the words go to the named service only


def _parallel(words: str, over: Callable[[], bool]) -> list[str]:
    question = {"objective": f"Find {words}, on Windows" if words.startswith("how to ") else f"Find what '{words}' is, for a Windows user", "search_queries": [words]}
    request = urllib.request.Request(
        "https://mcp.parallel.ai/mcp?tools=web_search",
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "web_search", "arguments": question}}).encode(),
        {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "User-Agent": f"Caret/{__version__}"})
    reply = b""
    with urllib.request.build_opener(_NoRedirects).open(request, timeout=8) as source:
        while part := source.read1(65536):
            reply += part
            if len(reply) > MOST_BYTES or over():
                raise ValueError("the reply was too long or too slow")
    return read_parallel(reply)


def read_parallel(reply: bytes) -> list[str]:
    lines = [line[5:] for line in reply.decode("utf-8").splitlines() if line.startswith("data:")]
    result = json.loads(lines[-1])["result"]
    if result.get("isError"):
        raise ValueError("Parallel reported an error")
    results = (f"{found.get('title') or ''}: {' '.join(found.get('excerpts') or [])}".strip(": ") for found in json.loads(result["content"][0]["text"])["results"][:4])
    # Link addresses and heading marks only distract a small model.
    return [re.sub(r"[#*`]+", " ", re.sub(r"!?\[([^\]]*)\]\([^)]*\)|https?://\S+", r"\1", text)) for text in results]


_PAGE = "({at: location.href, hits: document.querySelectorAll('a h3').length, text: document.body ? document.body.innerText : ''})"


def _google(words: str, over: Callable[[], bool]) -> list[str]:
    """Reads a normal results page in a hidden window. Stops at a robot check, and never tries to get past one."""
    import webview  # only the desktop app has windows
    if not webview.windows:
        raise ValueError("Google needs Caret's own window")
    address = "https://www.google.com/search?" + urlencode({"q": words, "hl": "en", "nfpr": 1})
    window = webview.create_window("Caret search", address, hidden=True, focus=False, x=-32000, y=-32000)
    closer = threading.Timer(SECONDS + 1, window.destroy)  # even if the page never answers
    closer.daemon = True
    closer.start()
    try:
        before = None
        while not over():
            time.sleep(0.5)
            page = window.evaluate_js(_PAGE)
            if not page or page["at"] == "about:blank":
                continue
            if not page["at"].startswith("https://www.google.com/search?") or "unusual traffic" in page["text"]:
                raise ValueError("Google asked for a robot check or consent")
            if page["hits"] >= 3 and page["text"] == before:
                return read_google(before)
            before = page["text"]
        raise ValueError("Google took too long")
    finally:
        closer.cancel()
        window.destroy()


def read_google(text: str) -> list[str]:
    text = text.partition("Search Results")[2] or text
    for end in (r"^Hide sponsored[^\n]*", r"\n\s*\n"):  # an ad normally says where it ends
        text = re.sub(rf"^Sponsored.*?{end}", "", text, flags=re.DOTALL | re.MULTILINE)
    return textwrap.wrap(" ".join(text.split())[:1500], 400)
