import os
import time

import pytest

import files as F


class Fail(Exception):
    pass


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    for d in ("Downloads", "Documents/Resumes", "Pictures/Screenshots", "projects/app/node_modules/x",
              "projects/app/.git", "projects/app/public"):
        (tmp_path / d).mkdir(parents=True)

    def touch(rel, age=0, mode=None):
        p = tmp_path / rel
        p.write_text("x")
        t = time.time() - age
        os.utime(p, (t, t))
        if mode:
            p.chmod(mode)
        return p

    touch("Downloads/Resume_Sam.pdf", age=100)
    touch("Documents/Resumes/Sam_Resume_2025.docx", age=5000)
    touch("projects/app/public/resume.pdf", age=10)
    touch("projects/app/node_modules/x/resume.pdf")          # skipped folder
    touch("projects/app/.git/resume.pdf")                    # hidden folder
    touch("Documents/budget 2026.xlsx", age=50)
    touch("Documents/budget notes.txt", age=40)
    touch("Downloads/movie.mp4.part")                        # unfinished download
    touch("Downloads/setup.sh", age=1, mode=0o755)
    touch("Pictures/Screenshots/Screenshot 1.png", age=30)
    touch("Pictures/Screenshots/Screenshot 2.png", age=3)
    return tmp_path


@pytest.fixture
def files(home):
    log = []
    f = F.Files(lambda *a, wait=True: log.append(a), Fail)
    f.configure({"files": {"roots": [str(home / d) for d in ("Desktop", "Documents", "Downloads", "Pictures")]
                           + [str(home)]}}, ["gmail", "youtube"])
    f.log = log
    return f


def opened(f):
    return [a[1] for a in f.log if a[0] == "xdg-open"]


def test_parse_query():
    assert F.parse_query("my resume pdf") == (["resume"], "pdf")
    assert F.parse_query("the budget spreadsheet") == (["budget"], "spreadsheet")
    assert F.parse_query("resume p d f") == (["resume"], "pdf")
    assert F.parse_query("my resumes folder") == (["resumes"], "folder")


def test_usual_folders_win_over_project_folders(files, home):
    assert files.handle("open my resume").startswith("Opening Resume_Sam.pdf.")
    assert opened(files) == [str(home / "Downloads/Resume_Sam.pdf")]


def test_skips_hidden_and_build_folders(files, home):
    found = F.search(["resume"], roots=[str(home)])
    assert all("node_modules" not in str(p) and ".git" not in str(p) for p in found)


def test_type_filter(files, home):
    files.handle("open my budget spreadsheet")
    assert opened(files) == [str(home / "Documents/budget 2026.xlsx")]


def test_find_lists_then_open_by_number(files, home):
    kind, title, text = files.handle("find my resume")
    assert kind == "answer" and title.startswith("Found 4")
    assert "1. Resume_Sam.pdf  (Downloads)" in text
    files.handle("open the second one")
    assert opened(files) == [str(home / "Documents/Resumes/Sam_Resume_2025.docx")]


def test_open_number_needs_a_list_first(files):
    with pytest.raises(Fail):
        files.handle("open the second one")


def test_where_is(files):
    assert files.handle("where is my resume") == ("answer", "Resume_Sam.pdf", "In Downloads.")


def test_show_in_folder(files, home):
    files.handle("show my budget notes in the folder")
    assert opened(files) == [str(home / "Documents")]


def test_latest_download_skips_partial(files, home):
    files.handle("open the latest download")
    assert opened(files) == [str(home / "Downloads")]       # setup.sh is a script: its folder opens


def test_latest_screenshot(files, home):
    files.handle("open my last screenshot")
    assert opened(files) == [str(home / "Pictures/Screenshots/Screenshot 2.png")]


def test_standard_folder(files, home):
    assert files.handle("open my downloads") == "Opening Downloads."


def test_scripts_are_never_launched(files, home):
    reply = files.handle("open the file setup")
    assert "opened its folder" in reply
    assert opened(files) == [str(home / "Downloads")]


@pytest.mark.parametrize("said", ["open youtube", "open my gmail", "find the capital of france",
                                  "open my settings", "open terminal"])
def test_leaves_other_commands_alone(files, said):
    assert files.handle(said) is None


def test_not_found_says_so(files):
    with pytest.raises(Fail, match="xyzzy"):
        files.handle("open my xyzzy")


def test_copied_paths(tmp_path):
    from files import copied_paths
    a, b = tmp_path / "my photo.jpg", tmp_path / "b.pdf"
    a.write_bytes(b"x")
    b.write_bytes(b"x")
    uri = f"file://{str(a).replace(' ', '%20')}\r\nfile://{b}\r\n"
    assert copied_paths(uri) == [a, b]
    assert copied_paths(f"copy\nfile://{b}") == [b]                  # GNOME style
    assert copied_paths(f"{a}\n/does/not/exist\n#comment") == [a]
    assert copied_paths("") == []
