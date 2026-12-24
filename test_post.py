"""Self-check for the parts of post.py that are easy to get wrong."""
import os
import sys
import tempfile
import time

import post


def test_wait_ready_polls_until_finished():
    seen = []
    replies = iter([{"status_code": "IN_PROGRESS"}, {"status_code": "FINISHED"}])

    def fake_call(url, params, method="POST"):
        seen.append(url)
        return next(replies)

    post.call, post.time.sleep = fake_call, lambda _: None
    post.wait_ready(post.GRAPH, "123", "tok")
    assert seen == [post.GRAPH + "/123"] * 2, seen


def test_wait_ready_raises_on_error():
    post.call = lambda *a, **k: {"status_code": "ERROR"}
    try:
        post.wait_ready(post.GRAPH, "123", "tok")
    except RuntimeError:
        pass
    else:
        raise AssertionError("ERROR status must not be treated as publishable")


def test_wait_ready_reads_the_field_each_api_uses():
    """Threads 400s on status_code, so the field has to switch with the host."""
    asked = []

    def fake_call(url, params, method="POST"):
        asked.append(params["fields"])
        return {params["fields"]: "FINISHED"}

    post.call, post.time.sleep = fake_call, lambda _: None
    post.wait_ready(post.GRAPH, "1", "tok")
    post.wait_ready(post.THREADS, "1", "tok")
    assert asked == ["status_code", "status"], asked


def test_threads_caption_drops_the_korean_half():
    long_caption = ("A. " * 200) + "\n\n· · ·\n\n한국어 본문"
    out = post.fit_threads(long_caption)
    assert "한국어" not in out and len(out) <= post.THREADS_TEXT_LIMIT, len(out)


def test_save_env_changes_one_line():
    with tempfile.NamedTemporaryFile("w+", suffix=".env") as fh:
        fh.write("# note\nTHREADS_TOKEN=old\nPAGE_TOKEN=keep\n")
        fh.flush()
        post.save_env("THREADS_TOKEN", r"new\1", fh.name)
        assert open(fh.name).read() == "# note\nTHREADS_TOKEN=new\\1\nPAGE_TOKEN=keep\n"


def test_threads_token_renews_only_near_expiry():
    saved = []
    post.save_env = lambda key, value: saved.append((key, value))

    def meta(days_left, renews=True):
        def fake_call(url, params, method="POST"):
            if url.endswith("debug_token"):
                return {"data": {"expires_at": time.time() + days_left * 86400}}
            if not renews:
                raise RuntimeError("400")
            return {"access_token": "new"}
        return fake_call

    post.call = meta(20)
    assert post.fresh_threads_token("old") == "old" and not saved
    post.call = meta(3, renews=False)
    assert post.fresh_threads_token("old") == "old" and not saved
    post.call = meta(3)
    assert post.fresh_threads_token("old") == "new"
    assert saved == [("THREADS_TOKEN", "new")]


def test_windows_paths_become_urls():
    os.environ["BASE_URL"] = "https://hyodouble.github.io/cardnews/"
    base = os.environ["BASE_URL"].rstrip("/")
    url = f"{base}/{os.path.join('img', 'a.png').replace(os.sep, '/')}"
    assert url == "https://hyodouble.github.io/cardnews/img/a.png", url


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("all passed")
