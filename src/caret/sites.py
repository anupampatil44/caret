"""The browsers and websites Caret knows by name, and the everyday words that stand for them.

shortcut: well-known names only, add more here. Any other site works by its address.
"""

from __future__ import annotations

import re
from difflib import get_close_matches

BROWSERS = {"chrome": "chrome.exe", "google chrome": "chrome.exe", "edge": "msedge.exe", "microsoft edge": "msedge.exe", "firefox": "firefox.exe", "mozilla firefox": "firefox.exe", "brave": "brave.exe"}
BROWSER = "|".join(sorted(BROWSERS, key=len, reverse=True))
ADDRESS = re.compile(r"(?:https?://)?(?:[a-z0-9-]+\.)+(?:com|org|net|io|gov|edu|dev|app|co|uk|in|ai|me|tv|info)(?:/[^\s\"]*)?", re.IGNORECASE)
SITES = {"youtube": "youtube.com", "google": "google.com", "gmail": "mail.google.com", "google maps": "google.com/maps", "google drive": "drive.google.com",
         "google docs": "docs.google.com", "google calendar": "calendar.google.com", "github": "github.com", "reddit": "reddit.com", "linkedin": "linkedin.com",
         "facebook": "facebook.com", "instagram": "instagram.com", "twitter": "x.com", "x": "x.com", "whatsapp web": "web.whatsapp.com", "netflix": "netflix.com",
         "amazon": "amazon.com", "ebay": "ebay.com", "wikipedia": "wikipedia.org", "chatgpt": "chatgpt.com", "hugging face": "huggingface.co",
         "stack overflow": "stackoverflow.com", "twitch": "twitch.tv", "yahoo mail": "mail.yahoo.com", "icloud mail": "icloud.com/mail", "proton mail": "mail.proton.me",
         "outlook calendar": "outlook.live.com/calendar", "icloud calendar": "icloud.com/calendar", "bing maps": "bing.com/maps", "youtube music": "music.youtube.com",
         "apple music": "music.apple.com", "amazon music": "music.amazon.com", "google photos": "photos.google.com", "icloud photos": "icloud.com/photos",
         "google keep": "keep.google.com", "google news": "news.google.com", "google translate": "translate.google.com", "google sheets": "sheets.google.com",
         "google slides": "slides.google.com", "google chat": "chat.google.com", "google meet": "meet.google.com", "google contacts": "contacts.google.com",
         "google tasks": "tasks.google.com", "messenger": "messenger.com", "dropbox": "dropbox.com", "bing": "bing.com", "duckduckgo": "duckduckgo.com"}
# Opened in the browser when the app itself isn't installed.
ONLINE = {"word": "word.cloud.microsoft", "excel": "excel.cloud.microsoft", "powerpoint": "powerpoint.cloud.microsoft", "outlook": "outlook.live.com",
          "teams": "teams.microsoft.com", "spotify": "open.spotify.com", "discord": "discord.com/app", "whatsapp": "web.whatsapp.com", "telegram": "web.telegram.org",
          "slack": "app.slack.com/client", "notion": "notion.so", "canva": "canva.com", "figma": "figma.com", "vs code": "vscode.dev", "visual studio code": "vscode.dev",
          "onenote": "onenote.com/notebooks", "onedrive": "onedrive.live.com"}
_ALSO = {"yt": "youtube", "utube": "youtube", "you tube": "youtube", "fb": "facebook", "insta": "instagram", "ig": "instagram", "gcal": "google calendar", "gdocs": "google docs",
         "gdrive": "google drive", "g drive": "google drive", "gmaps": "google maps", "google mail": "gmail", "chat gpt": "chatgpt", "microsoft outlook": "outlook", "hotmail": "outlook",
         "outlook mail": "outlook", "yahoo": "yahoo mail", "protonmail": "proton mail"}
_WRITTEN = {"youtube": "YouTube", "github": "GitHub", "linkedin": "LinkedIn", "whatsapp web": "WhatsApp Web", "ebay": "eBay", "chatgpt": "ChatGPT", "icloud mail": "iCloud Mail", "icloud calendar": "iCloud Calendar",
            "youtube music": "YouTube Music", "icloud photos": "iCloud Photos", "duckduckgo": "DuckDuckGo", "powerpoint": "PowerPoint", "whatsapp": "WhatsApp", "vs code": "VS Code", "onenote": "OneNote", "onedrive": "OneDrive"}

# Everyday words, and the websites people use for them. With more than one, Caret asks which.
EVERYDAY = {
    "email": (r"e-?mails?|mail|mails|mailbox|inbox|e-?mail inbox", ("Gmail", "Outlook", "Yahoo Mail", "iCloud Mail")),
    "calendar": (r"calendars?|schedule|agenda", ("Google Calendar", "Outlook Calendar", "iCloud Calendar")),
    "maps": (r"maps?", ("Google Maps",)),
    "music": (r"music|music player|songs|tunes", ("Spotify", "YouTube Music", "Apple Music", "Amazon Music")),
    "drive": (r"drive|cloud drive|cloud storage", ("Google Drive",)),
    "documents": (r"documents?|docs?", ("Google Docs", "Word")),
    "spreadsheets": (r"spreadsheets?|sheets", ("Google Sheets", "Excel")),
    "slides": (r"slides|presentations?", ("Google Slides", "PowerPoint")),
    "photos": (r"photos?|pictures", ("Google Photos", "iCloud Photos")),
    "chat": (r"chats?|messages|messaging|dms", ("WhatsApp", "Messenger", "Telegram", "Google Chat", "Discord")),
    "notes": (r"notes?|note taking", ("Google Keep", "OneNote", "Notion")),
    "videos": (r"videos?", ("YouTube",)),
    "news": (r"news", ("Google News",)),
    "translate": (r"translator?|translation", ("Google Translate",)),
    "meetings": (r"meetings?|video calls?", ("Google Meet", "Teams")),
    "contacts": (r"contacts", ("Google Contacts",)),
    "tasks": (r"tasks|to-?do list|to-?dos", ("Google Tasks",)),
    "browser": (r"(?:web |internet )?browser|websites?|web ?sites|browsing|the web|web|the internet|internet", ()),
}
_WORDS = {"open", "chrome", "firefox", "brave", "google", "gmail", "outlook", "youtube", "spotify", "netflix", "facebook", "instagram", "whatsapp",
          "email", "emails", "calendar", "music", "photos", "notes", "maps", "drive", "documents", "inbox", "news"}
_TYPOS = {"opne": "open", "oepn": "open", "opn": "open", "oen": "open", "opem": "open", "edg": "edge", "egde": "edge", "mial": "mail", "maisl": "mails", "lauch": "launch", "lanch": "launch", "utube": "youtube", "yuotube": "youtube", "chrom": "chrome"}


def everyday(word: str) -> str:
    """The kind of thing an everyday word stands for, such as "email" for "inbox", or ""."""
    word = re.sub(r"^(?:my|the) ", "", " ".join(word.casefold().split()))
    return next((kind for kind, (words, _) in EVERYDAY.items() if re.fullmatch(words, word)), "")


def site(name: str) -> tuple[str, str]:
    """How a known website is written, and its address. ("", "") when Caret doesn't know it."""
    name = " ".join(name.casefold().split())
    if not re.search(r"\.\w", name):
        name = re.sub(r"^the | (?:website|site|online|on the web|web app|app)$", "", name)
    name = _ALSO.get(name, name)
    if (short := re.sub(r" (?:inbox|mail|e-?mails?|account)$", "", name)) in SITES | ONLINE and name not in SITES | ONLINE:
        name = short
    address = SITES.get(name) or ONLINE.get(name) or ""
    return (_WRITTEN.get(name, name.title()) if address else ""), address


def spelled(text: str) -> str:
    """The text with everyday words spelled right. Names of files and anything in quotes stay as they are."""
    if re.search(r"[\"“”\\]|\.\w{2,5}\b", text):
        return text

    def fix(found: re.Match) -> str:
        word = found[0].casefold()
        near = [] if word in _WORDS or len(word) < 5 else [known for known in get_close_matches(word, _WORDS, 3, 0.8) if known[0] == word[0]]
        return _TYPOS.get(word) or (near[0] if near else found[0])
    return re.sub(r"[A-Za-z]+", fix, text)
