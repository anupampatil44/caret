"""Models with terms to accept, against a pretend Hugging Face and a pretend download host."""

import hashlib
import json
import logging
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from caret import account, models, store
from caret.app import Api
from caret.runtime import ModelError

DATA = b"0123456789"
GOOD, FINE, WRITE, OLD = "hf_goodgoodgood", "hf_finefinefine", "hf_writewritewrite", "hf_oldoldoldold"
# The wording Hugging Face uses, as far as we know. Only the first part of each matters.
REFUSALS = {"terms": "Access to model o/terms is restricted and you are not in the authorized list. Visit the page to ask for access.",
            "waiting": "Your request to access model o/waiting is awaiting a review from the repo authors.",
            "refused": "Your request to access model o/refused has been rejected by the repo's authors.",
            "unknown": "Something new."}
SCOPE = "Please enable access to public gated repositories in your fine-grained token settings to view this repository."


def serve(answer):
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, self.headers.get("Authorization"), self.headers.get("Range")))
            status, headers, body = answer(self.path, (self.headers.get("Authorization") or "").removeprefix("Bearer "), self.headers.get("Range"))
            self.send_response(status)
            for name, value in {**headers, "Content-Length": str(len(body))}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}", seen


@pytest.fixture
def hub(tmp_path, monkeypatch):
    """Returns what each host was asked for: the site, then the download host."""
    monkeypatch.setattr(models, "FOLDER", tmp_path / "models")
    monkeypatch.setattr(models, "CHOSEN", tmp_path / "models.json")

    def files(path, token, asked):
        start = int(asked[6:-1]) if asked else 0
        return (206 if asked else 200), {}, DATA[start:]
    host, host_address, downloads = serve(files)

    def site(path, token, asked):
        def say(status, **body):
            return status, {"X-Error-Code": "GatedRepo"} if status == 403 or (status == 401 and "whoami" not in path) else {}, json.dumps(body).encode()
        repo = path.removeprefix("/api/models/").split("?")[0].removesuffix("/auth-check") if path.startswith("/api/") else "/".join(path.split("/")[1:3])
        name = repo.split("/")[-1]
        if path == "/api/whoami-v2":
            role = {GOOD: "read", FINE: "fineGrained", WRITE: "write"}.get(token)
            return say(200, auth={"accessToken": {"role": role}}) if role else say(401, error="Invalid username or password.")
        if path.startswith("/api/models?"):
            return 200, {}, json.dumps([{"id": "p/broken", "downloads": 9}, {"id": "p/converted", "downloads": 7}] if "original" in path else []).encode()
        if path.startswith("/api/") and not path.endswith("/auth-check"):
            if name == "none":
                return say(404, error="Repository not found")
            file = "model.safetensors" if name in ("original", "alone", "broken") else "m-Q4_K_M.gguf"
            return say(200, id=repo, sha="r1", gated=False if repo.startswith("p/") else "manual" if name == "waiting" else "auto", gguf={"chat_template": "x"}, tags=[],
                       siblings=[{"rfilename": file, "size": 10, "lfs": {"sha256": hashlib.sha256(DATA).hexdigest()}}])
        if not repo.startswith("p/"):
            if token not in (GOOD, FINE):
                return say(401, error="Access is restricted. Please log in.")
            if token == FINE:
                return say(403, error=SCOPE)
            if name in REFUSALS:
                return say(403, error=REFUSALS[name])
            if name == "gone":
                return say(404, error="Repository not found")
        return say(200) if path.startswith("/api/") else (302, {"Location": f"{host_address}/file"}, b"")
    server, address, asked = serve(site)
    monkeypatch.setattr(models, "SITE", address)
    monkeypatch.setattr(account, "SITE", address)
    yield asked, downloads
    for running in (server, host):
        running.shutdown()
        running.server_close()


def source(repo):
    return models.preview(repo, "write").sources[0]


def save(token, monkeypatch):
    """Saves a token without the check, as if it was fine when the user added it."""
    with monkeypatch.context() as patch:
        patch.setattr(account, "_get", lambda *_: (200, {}))
        account.connect(token)


def test_the_token_is_kept_by_windows_and_can_be_removed(hub):
    assert account.token() == ""
    account.connect(f"  {GOOD}\n")
    assert account.token() == GOOD
    account.disconnect()
    assert account.token() == ""
    account.disconnect()  # nothing to remove is fine


@pytest.mark.parametrize("text, reason", [("", "hf_"), ("my password", "hf_"), ("hf_good\r\nX-Evil: 1", "hf_"), (OLD, "didn't accept"), (WRITE, "only needs to read")])
def test_a_token_that_wont_do_is_not_saved(hub, text, reason):
    with pytest.raises(ModelError, match=reason) as caught:
        account.connect(text)
    assert account.token() == "" and (not text or text not in str(caught.value))


@pytest.mark.parametrize("repo, token, state", [
    ("o/fine", "", "no_token"), ("o/fine", OLD, "bad_token"), ("o/fine", FINE, "scope"), ("o/fine", GOOD, "ready"), ("o/gone", GOOD, "missing"),
    *((f"o/{name}", GOOD, name) for name in REFUSALS)])
def test_each_state_shows_on_the_card_and_stops_the_download(hub, monkeypatch, repo, token, state):
    if token:
        save(token, monkeypatch)
    found = models.preview(repo, "write")
    assert found.gate == state and found.by_hand is (repo == "o/waiting")
    if state == "ready":
        assert models.download(found.sources[0]).read_bytes() == DATA
    else:
        with pytest.raises(ModelError) as caught:
            models.download(found.sources[0])
        assert str(caught.value) == account.SAY[state] and not hub[1]


def test_a_missing_model_and_no_internet_have_their_own_messages(hub, monkeypatch):
    with pytest.raises(ModelError, match="no public model"):
        models.preview("o/none", "write")
    save(GOOD, monkeypatch)
    for module in (models, account):
        monkeypatch.setattr(module, "SITE", "http://127.0.0.1:9")
    for call in (lambda: models.preview("o/fine", "write"), lambda: account.access("o/fine"), lambda: account.connect(GOOD)):
        with pytest.raises(ModelError, match="internet"):
            call()


def test_the_token_stops_at_hugging_face_even_when_resuming(hub, monkeypatch):
    save(GOOD, monkeypatch)
    wanted = source("o/fine")
    wanted.path.parent.mkdir(parents=True)
    wanted.path.with_name("m-Q4_K_M.gguf.part").write_bytes(DATA[:4])
    assert models.download(wanted).read_bytes() == DATA
    assert hub[1] == [("/file", None, "bytes=4-")]
    assert any(token == f"Bearer {GOOD}" for path, token, _ in hub[0] if "/resolve/" in path)


def test_the_token_cannot_be_signed_onto_another_address():
    for address in ("https://huggingface.co.evil.com/x", "http://huggingface.co/x", "https://github.com/x"):
        with pytest.raises(ValueError):
            account.sign(urllib.request.Request(address), GOOD)


def test_open_models_never_get_the_token(hub, monkeypatch):
    for token in ("", GOOD):
        if token:
            save(token, monkeypatch)
        found = models.preview("p/open", "write")
        assert found.gate == "" and models.download(found.sources[0]).read_bytes() == DATA
        found.sources[0].path.unlink()
    assert all(token is None for _, token, _ in [*hub[0], *hub[1]])


def test_no_usable_file_is_said_first_with_a_version_that_works(hub):
    with pytest.raises(models.NoFile, match="no single .gguf") as caught:
        models.preview("o/original", "write")
    assert caught.value.other == {"name": "p/converted", "maker": "p", "downloads": 7, "madeFrom": "o/original"}
    with pytest.raises(models.NoFile) as caught:
        models.preview("o/alone", "write")
    assert caught.value.other is None
    assert not any("auth-check" in path for path, _, _ in hub[0])


def test_the_token_never_reaches_the_screen_a_file_or_the_log(hub, monkeypatch, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    api, pushed = Api(), []
    monkeypatch.setattr(api, "_push", lambda **changes: pushed.append(changes))
    monkeypatch.setattr(api, "_try_model", lambda wanted, job: models.download(wanted))
    said = [api.connect(OLD), api.connect(WRITE), api.connect(GOOD)]
    assert said[0] and said[1] and said[2] == "" and {"connected": True} in pushed
    said += [api.find_model(name, "write") for name in ("o/fine", "o/terms", "o/original", "o/none")]
    said.append(api.state())
    for name in ("o/terms", "o/fine"):
        said.append(api.find_model(name, "write"))
        api.add_model(next(iter(api._found)), "write")
        for _ in range(100):
            if api._busy.acquire(blocking=False):
                api._busy.release()
                if pushed[-1] == {"job": None}:
                    break
            time.sleep(0.05)
        pushed.append({})
    assert {"jobError": account.SAY["terms"]} in pushed
    store.save("theme", "dark")
    store.export(tmp_path)
    files = "".join(path.read_text("utf-8", "replace") for path in tmp_path.rglob("*") if path.is_file())
    everything = json.dumps([said, pushed]) + files + caplog.text
    assert "m-Q4_K_M.gguf" in everything
    for token in (GOOD, WRITE, OLD):
        assert token not in everything
