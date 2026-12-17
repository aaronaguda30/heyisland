import subprocess

import pytest

import devtools as D

SS = """LISTEN 0 100 *:8080 *:* users:(("java",pid=4242,fd=12))
LISTEN 0 511 127.0.0.1:5173 0.0.0.0:* users:(("node",pid=777,fd=20))
LISTEN 0 4096 127.0.0.53%lo:53 0.0.0.0:*
LISTEN 0 4096 [::1]:631 [::]:*"""

JAVA_LOG = """2026-12-17 INFO Starting app
2026-12-17 INFO Tomcat started
2026-12-17 ERROR Application run failed
org.springframework.beans.factory.BeanCreationException: Error creating bean 'dataSource'
\tat org.springframework.Foo.bar(Foo.java:10)
\tat org.springframework.Foo.baz(Foo.java:20)
Caused by: java.net.ConnectException: Connection refused
\tat java.base/sun.nio.Net.connect(Net.java:1)
"""

PY_LOG = """running
Traceback (most recent call last):
  File "app.py", line 3, in <module>
    main()
ZeroDivisionError: division by zero
"""


class Fail(Exception):
    pass


def test_listening_parses_ss():
    ports = D.listening(SS)
    assert ports[8080] == [("java", 4242)]
    assert ports[5173] == [("node", 777)]
    assert ports[53] == [("another user's program", None)]


def test_last_exception_java_includes_cause():
    block = D.last_exception(JAVA_LOG)
    assert "BeanCreationException" in block.splitlines()[0] or "ERROR" in block.splitlines()[0]
    assert "Caused by: java.net.ConnectException" in block


def test_last_exception_python():
    block = D.last_exception(PY_LOG)
    assert block.startswith("Traceback") and "ZeroDivisionError" in block


def test_no_exception():
    assert D.last_exception("all good\nstarted") == ""


def test_detect_port_and_start(tmp_path):
    (tmp_path / "pom.xml").write_text("<project/>")
    (tmp_path / "mvnw").write_text("")
    res = tmp_path / "src/main/resources"
    res.mkdir(parents=True)
    (res / "application.properties").write_text("server.port=9090\n")
    assert D.detect_port(tmp_path) == 9090
    assert D.detect_start(tmp_path) == "./mvnw -q spring-boot:run"
    vite = tmp_path / "web"
    vite.mkdir()
    (vite / "package.json").write_text('{"scripts": {"dev": "vite"}, "devDependencies": {"vite": "5"}}')
    assert D.detect_port(vite) == 5173 and D.detect_start(vite) == "npm run dev"


@pytest.fixture
def repo(tmp_path):
    def git(*a):
        subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "Test")
    (tmp_path / "a.txt").write_text("one\n")
    git("add", ".")
    git("commit", "-q", "-m", "first commit")
    return tmp_path


@pytest.fixture
def tools(repo, tmp_path_factory, monkeypatch):
    shown, copied, asked, jobs = [], [], [], []
    t = D.DevTools(lambda *a, **k: shown.append((a, k)), lambda kind: None,
                   lambda msgs: asked.append(msgs) or "feat: add two", copied.append,
                   lambda: repo, tmp_path_factory.mktemp("state") / "app.log", Fail)
    t.configure({})
    t.shown, t.copied, t.asked, t.jobs = shown, copied, asked, jobs
    real = D.listening
    monkeypatch.setattr(D, "listening", lambda: real(SS))
    return t


def say(t, text, key="KEY"):
    def start(fn, *a):
        t.jobs.append(fn.__name__)
        fn(*a)
    return t.handle(text, key, start)


@pytest.mark.parametrize("said, reply", [
    ("is port 8080 free", "Port 8080 is used by java (pid 4242)."),
    ("is 3000 free", "Port 3000 is free."),
    ("what's on port 5173", "Port 5173 is used by node (pid 777)."),
])
def test_port_questions(tools, said, reply):
    assert say(tools, said) == reply


def test_list_ports_shows_only_mine(tools):
    kind, title, text = say(tools, "which ports are in use")
    assert "8080  java (pid 4242)" in text and "631" not in text


def test_free_port_stops_own_program(tools, monkeypatch):
    killed = []
    monkeypatch.setattr(D.os, "kill", lambda pid, sig: killed.append(pid))
    assert say(tools, "free port 8080").startswith("Stopped java")
    assert killed == [4242]
    with pytest.raises(Fail):
        say(tools, "free port 53")


def test_free_port_can_be_turned_off(tools):
    tools.configure({"app": {"allow_stop_port": False}})
    with pytest.raises(Fail):
        say(tools, "free port 8080")


def test_commit_message_uses_diff_and_style(tools, repo):
    (repo / "a.txt").write_text("one\ntwo\n")
    assert say(tools, "write a commit message") == D.ASYNC
    prompt = tools.asked[0][0]["content"]
    assert "Conventional Commits" in prompt and "+two" in tools.asked[0][1]["content"]
    assert tools.copied == ["feat: add two"]


def test_commit_message_with_no_changes(tools):
    with pytest.raises(Fail, match="No changes"):
        say(tools, "write a commit message")


def test_commit_is_off_by_default(tools, repo):
    with pytest.raises(Fail, match="off"):
        say(tools, "commit it")


def test_commit_when_allowed_commits_staged_only(tools, repo):
    tools.configure({"git": {"allow_commit": True}})
    (repo / "a.txt").write_text("one\ntwo\n")
    say(tools, "write a commit message")
    with pytest.raises(Fail, match="staged"):
        say(tools, "commit it")
    subprocess.run(["git", "add", "a.txt"], cwd=repo, check=True)
    assert say(tools, "commit it") == "Committed: feat: add two"
    log = subprocess.run(["git", "log", "-1", "--format=%s"], cwd=repo, capture_output=True, text=True).stdout
    assert log.strip() == "feat: add two"


def test_branch_and_last_commit(tools):
    assert say(tools, "which branch am i on") == "On main."
    assert say(tools, "last commit")[2].startswith("first commit")


def test_last_exception_from_log(tools):
    tools.log_file.write_text(PY_LOG)
    kind, title, text = say(tools, "show the last exception")
    assert "ZeroDivisionError" in text


def test_needs_a_project(tools):
    tools.project_path = lambda: None
    with pytest.raises(Fail, match="No project"):
        say(tools, "write a commit message")


@pytest.mark.parametrize("said", ["open youtube", "git status", "what's the gold rate", "start my day", "build"])
def test_leaves_other_phrases_alone(tools, said):
    assert say(tools, said) is None
