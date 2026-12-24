import os
import subprocess

import pytest

from caret import actions, apps, store
from caret.actions import ActionError, Plan, Question, plan


@pytest.fixture
def folders(tmp_path):
    made = {name: tmp_path / name.title() for name in ("desktop", "documents", "downloads")}
    for folder in made.values():
        folder.mkdir()
    (made["downloads"] / "invoice-may.pdf").write_text("may")
    (made["downloads"] / "notes.txt").write_text("notes")
    (made["documents"] / "Bills").mkdir()
    return made


def test_rename_and_undo(folders):
    job = plan("Please rename invoice-may.pdf to may.pdf.", folders)
    assert (folders["downloads"] / "invoice-may.pdf").exists()  # planning changes nothing
    assert not job.approve
    done = job.run()
    assert (folders["downloads"] / "may.pdf").read_text() == "may"
    done.undo()
    assert (folders["downloads"] / "invoice-may.pdf").exists()


def test_rename_keeps_the_file_type(folders):
    assert plan("rename notes to ideas", folders).summary == "Rename notes.txt to ideas.txt"
    assert "file type" in plan("rename notes.txt to notes.md", folders).approve
    with pytest.raises(ActionError, match="program"):
        plan("rename notes.txt to notes.bat", folders)


@pytest.mark.parametrize("name", ["..\\evil.txt", "a/b.txt", "con.txt", "x?.txt", "C:\\x.txt"])
def test_unsafe_new_names_are_refused(folders, name):
    with pytest.raises(ActionError):
        plan(f"rename notes.txt to {name}", folders)


def test_move_and_copy(folders):
    plan("move notes.txt from downloads to my Bills folder", folders).run()
    assert (folders["documents"] / "Bills" / "notes.txt").exists()
    plan("copy invoice-may.pdf to the desktop", folders).run()
    assert (folders["desktop"] / "invoice-may.pdf").exists() and (folders["downloads"] / "invoice-may.pdf").exists()


def test_nothing_is_ever_replaced(folders):
    (folders["desktop"] / "notes.txt").write_text("keep me")
    with pytest.raises(ActionError, match="won't replace"):
        plan("move notes.txt from downloads to desktop", folders)
    (folders["desktop"] / "notes.txt").unlink()
    job = plan("move notes.txt to desktop", folders)
    (folders["desktop"] / "notes.txt").write_text("appeared later")
    with pytest.raises(ActionError):
        job.run()
    assert (folders["desktop"] / "notes.txt").read_text() == "appeared later"
    assert (folders["downloads"] / "notes.txt").exists()


def test_same_name_twice_asks_which(folders):
    (folders["desktop"] / "notes.txt").write_text("other")
    question = plan("delete notes.txt", folders)
    assert isinstance(question, Question) and len(question.options) == 2
    assert isinstance(plan("delete notes.txt in downloads", folders), Plan)


def test_delete_needs_approval_and_the_same_file(folders, monkeypatch):
    job = plan("delete notes.txt", folders)
    assert job.approve
    (folders["downloads"] / "notes.txt").write_text("changed after asking")
    with pytest.raises(ActionError, match="changed"):
        job.run()
    assert (folders["downloads"] / "notes.txt").exists()


def test_delete_asks_windows_for_the_recycle_bin(folders, monkeypatch):
    asked = []

    def windows(pointer):
        asked.append((pointer._obj.pFrom, pointer._obj.wFunc, pointer._obj.fFlags))
        os.unlink(pointer._obj.pFrom)
        return 0
    monkeypatch.setattr(actions.ctypes.windll.shell32, "SHFileOperationW", windows)
    plan("delete notes.txt", folders).run()
    (path, work, flags), = asked
    assert path == str(folders["downloads"] / "notes.txt") and work == 3
    assert flags & 0x0040  # allow undo, which is what sends it to the Recycle Bin


def test_files_outside_personal_folders_are_refused(folders, tmp_path):
    (tmp_path / "secret.txt").write_text("x")
    for request in (f"delete {tmp_path / 'secret.txt'}", rf"delete {folders['desktop']}\..\secret.txt", r"open C:\Windows\win.ini"):
        with pytest.raises(ActionError, match="personal folders"):
            plan(request, folders)


def test_links_out_are_not_followed(folders, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "private.txt").write_text("x")
    subprocess.run(["cmd", "/c", "mklink", "/J", str(folders["documents"] / "link"), str(outside)], check=True, capture_output=True)
    with pytest.raises(ActionError, match="couldn't find"):
        plan("delete private.txt", folders)
    with pytest.raises(ActionError, match="personal folders"):
        plan(f"delete {folders['documents'] / 'link' / 'private.txt'}", folders)


@pytest.mark.parametrize("request_text", [
    "rename notes.txt to b.txt and email it to Sam", "delete notes.txt, then empty the bin", "don't delete notes.txt", "open Notepad and write hello",
    "email Sam about lunch", "find a good pizza place", "should I delete notes.txt or keep it",
])
def test_requests_it_does_not_fully_understand_are_left_alone(folders, request_text):
    assert plan(request_text, folders) is None


def test_new_folder_and_note(folders):
    plan("create a folder called Taxes in documents", folders).run()
    assert (folders["documents"] / "Taxes").is_dir()
    done = plan('write "buy milk" to groceries on the desktop', folders).run()
    assert (folders["desktop"] / "groceries.txt").read_text() == "buy milk\n"
    assert done.undo


def test_programs_are_not_opened(folders):
    (folders["downloads"] / "setup.exe").write_text("x")
    with pytest.raises(ActionError, match="programs"):
        plan("open setup.exe", folders)
    assert plan("open invoice-may.pdf", folders).summary == "Open invoice-may.pdf"


def test_settings_and_websites(folders):
    assert plan("turn on dark mode", folders).summary == "Turn on dark mode"
    assert plan("turn off dark mode", folders).summary == "Turn on light mode"
    page = plan("change my desktop wallpaper", folders)
    assert page.summary == "Open Background settings" and not page.finishes
    assert plan("check for windows updates", folders).summary == "Open Windows Update settings"
    assert plan("go to wikipedia.org", folders).summary == "Open wikipedia.org in your browser"


@pytest.mark.parametrize("request_text, sure, expected", [
    ("my eyes hurt, make it dark", 0.9, "Turn on dark mode"), ("my eyes hurt, make it dark", 0.4, None),
    ("don't make it dark", 0.9, None), ("make it dark and email Sam", 0.9, None),
])
def test_model_only_changes_the_theme_for_a_plain_request(request_text, sure, expected):
    class Model:
        def ask(self, state, question, options):
            return [sure if option == actions.DARK else 0.0 for option in options]
    job = actions.plan_with_model(Model(), request_text)
    assert (job and job.summary) == expected


def test_personal_folders_come_from_windows():
    found = actions.personal_folders()
    assert "documents" in found and all(os.path.isabs(path) for path in found.values())


def test_websites_open_by_name_and_in_the_browser_asked_for(monkeypatch):
    started = []
    monkeypatch.setattr(actions, "resolve_app", lambda name: None)
    monkeypatch.setattr(actions.os, "startfile", lambda target, arguments="": started.append((target, arguments)))
    for request in ("open youtube", "open youtube in chrome", "Open Chrome and go to YouTube", "go to youtube.com in edge", "search youtube for cat videos in chrome", "search for tea & cake on google"):
        actions.plan(request, {}).run()
    assert started == [
        ("https://youtube.com", ""), ("chrome.exe", "https://youtube.com"), ("chrome.exe", "https://youtube.com"), ("msedge.exe", "https://youtube.com"),
        ("chrome.exe", "https://youtube.com/results?search_query=cat+videos"), ("https://google.com/search?q=tea+%26+cake", "")]
    assert actions.plan("open something odd in chrome", {}) is None


@pytest.mark.parametrize("sure, asks", [(0.95, False), (0.7, True), (0.4, None)])
def test_unsure_guesses_about_settings_need_a_yes(sure, asks):
    class Guess:
        def ask(self, state, question, options):
            return [sure if option == "Mouse" else 0.0 for option in options]
    job = actions.plan_with_model(Guess(), "the pointer is odd")
    assert (None if job is None else bool(job.approve)) is asks


@pytest.fixture
def few_apps(monkeypatch):
    monkeypatch.setattr(apps, "windows_default", lambda kind: apps.App("Outlook", "Outlook") if kind == "email" else None)
    names = ("Calculator", "Clock", "Google Chrome", "Microsoft News", "Notepad", "Outlook", "Paint", "Photos")
    monkeypatch.setattr(apps, "load_apps", lambda: tuple(apps.App(name, name) for name in names))


@pytest.mark.parametrize("request_text, expected", [
    ("open word", "Open Word on the web"), ("launch spotify please", "Open Spotify on the web"), ("Hey, can you pull up my downloads for me?", "Open Downloads"), ("take me to youtube", "Open youtube.com in your browser"),
    ("i need a calculator", "Open Calculator"), ("chrome", "Open Google Chrome"), ("open my email", "Open Outlook"), ("watch netflix", "Open netflix.com in your browser"),
    ("google best pizza near me", "Open google.com in your browser"), ("google maps", "Open google.com/maps in your browser"), ("look up how tall everest is", "Open web search in your browser"),
    ("find me videos about sourdough", "Open youtube.com in your browser"), ("make it louder", "Turn the volume up"), ("turn the volume down", "Turn the volume down"),
    ("take a screenshot", "Take a screenshot"), ("get rid of notes.txt", "Move notes.txt to the Recycle Bin"), ("i want to write something", None), ("fix it", None), ("email notes.txt to Sam", None),
])
def test_casual_wording(folders, few_apps, request_text, expected):
    job = plan(request_text, folders)
    assert (job and job.summary) == expected


def test_misspelt_names_are_suggested_not_opened(folders, few_apps):
    question = plan("open wrod", folders)
    assert isinstance(question, Question) and "Word" in question.options
    assert "Paint" in plan("open piant", folders).options
    assert plan("open zorbtastic", folders) is None


def test_a_bare_name_inside_a_bigger_request_is_not_a_command(folders, few_apps):
    assert plan("photos", folders).summary == "Open Photos" and plan("photos", folders, part=True) is None


@pytest.fixture
def started(monkeypatch):
    """What was started, on a PC with two browsers where Windows prefers Edge."""
    monkeypatch.setattr(apps, "load_apps", lambda: (apps.App("Google Chrome", "Chrome"), apps.App("Microsoft Edge", "MSEdge")))
    monkeypatch.setattr(apps, "windows_default", lambda kind: apps.App("Microsoft Edge", "MSEdge") if kind == "browser" else None)
    calls = []
    monkeypatch.setattr(actions.os, "startfile", lambda target, arguments="": calls.append((target, arguments)))
    return calls


def test_the_browser_follows_windows_until_the_user_chooses(started):
    for _ in range(2):
        plan("open my browser", {}).run()
        plan("open youtube", {}).run()
        plan("look up how tall everest is", {}).run()
        store.save("defaults", {"browser": "Google Chrome"})
    search = "https://google.com/search?udm=50&q=how+tall+everest+is"
    assert started == [("MSEdge", ""), ("https://youtube.com", ""), (search, ""), ("Chrome", ""), ("chrome.exe", "https://youtube.com"), ("chrome.exe", search)]


def test_an_uninstalled_choice_falls_back_and_says_so(started):
    store.save("defaults", {"browser": "Brave"})
    for request in ("open youtube", "open my browser"):
        assert "Brave isn't installed any more" in plan(request, {}).run().message
    assert started == [("https://youtube.com", ""), ("MSEdge", "")]


def test_only_installed_apps_are_offered(started):
    offered = {choice["kind"]: (choice["windows"], choice["apps"]) for choice in apps.choices()}
    assert offered == {"browser": ("Microsoft Edge", ["Google Chrome", "Microsoft Edge"]), "email": ("", []), "music": ("", []), "notes": ("", [])}


def test_damaged_preferences_are_ignored(started):
    store.save("defaults", {"browser": 5})
    store.save("names", {"browser": ["x"]})
    assert plan("open youtube", {}).run()
