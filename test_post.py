"""Self-check for the parts of post.py that are easy to get wrong."""
import datetime
import glob
import io
import json
import os
import sys
import tempfile
import time
from unittest.mock import patch

import post
import prune_slides
import publish_today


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


def test_every_slide_goes_out_with_its_words():
    sent = []

    def fake_call(url, params, method="POST"):
        sent.append(params)
        return {"id": "1", "status": "FINISHED", "status_code": "FINISHED"}

    post.call, post.time.sleep = fake_call, lambda _: None
    images = [{"image_url": "a", "alt_text": "one"}, {"image_url": "b"}]
    for publish in (post.post_instagram, post.post_threads):
        sent.clear()
        publish(images, "caption", "1", "tok")
        children = [p for p in sent if p.get("is_carousel_item")]
        assert [(p["image_url"], p.get("alt_text")) for p in children] \
            == [("a", "one"), ("b", None)], children
        sent.clear()
        publish(images[:1], "caption", "1", "tok")
        assert sent[0]["alt_text"] == "one", sent[0]


def test_threads_topic_goes_on_the_post_only():
    sent = []

    def fake_call(url, params, method="POST"):
        sent.append(params)
        return {"id": "1", "status": "FINISHED"}

    post.call, post.time.sleep = fake_call, lambda _: None
    images = [{"image_url": "a"}, {"image_url": "b"}]
    for count in (1, 2):
        sent.clear()
        post.post_threads(images[:count], "caption #korea", "1", "tok", topic="Korea")
        assert [p["text"] for p in sent if p.get("topic_tag") == "Korea"] == ["caption"], sent
    sent.clear()
    post.post_threads(images, "caption", "1", "tok")
    assert not any("topic_tag" in p for p in sent), sent
    for path in glob.glob("content/*.json"):
        with open(path, encoding="utf-8") as fh:
            topic = json.load(fh).get("threads_topic", "Korea")
        assert 1 <= len(topic) <= 50 and not set(topic) & set(".&\n\t"), (path, topic)


def test_alt_text_reads_like_the_slide():
    assert publish_today.alt_text({
        "type": "hook", "kicker": "MERRY CHRISTMAS",
        "headline": "In Korea, you spend **Christmas with Kevin.**",
        "note": "Yes, that Kevin?", "layout": "not on the slide",
    }) == "MERRY CHRISTMAS. In Korea, you spend Christmas with Kevin. Yes, that Kevin?"
    for path in glob.glob("content/*.json"):
        with open(path, encoding="utf-8") as fh:
            for slide in json.load(fh).get("slides", []):  # a greeting day has none
                assert 0 < len(publish_today.alt_text(slide)) <= 1000, (path, slide)


def test_slides_are_found_as_jpg_or_old_png():
    here = os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            os.makedirs("img/2026-01-01")
            for name, expected in (("01.png", "png"), ("01.jpg", "jpg")):
                open(f"img/2026-01-01/{name}", "w").close()
                assert publish_today.slide_paths("2026-01-01") == [f"img/2026-01-01/01.{expected}"]
        finally:
            os.chdir(here)


def test_old_slides_leave_unless_the_post_did_well():
    views = {"2026-12-01": 1000, "2026-12-02": 1001, "2027-01-07": 5, "2027-01-08": 5}
    days = [*views, "2026-12-03"]  # the last one has no known count
    old = prune_slides.old_days(days, datetime.date(2027, 3, 10))
    assert old == ["2026-12-01", "2026-12-02", "2026-12-03", "2027-01-07"]
    assert prune_slides.leaving(old, views) == ["2026-12-01", "2027-01-07"]


def test_windows_paths_become_urls():
    os.environ["BASE_URL"] = "https://hyodouble.github.io/cardnews/"
    base = os.environ["BASE_URL"].rstrip("/")
    url = f"{base}/{os.path.join('img', 'a.png').replace(os.sep, '/')}"
    assert url == "https://hyodouble.github.io/cardnews/img/a.png", url


def test_content_controls_image_count_and_order():
    day = {"slides": [{}] * 10}
    paths = [f"img/day/{i:02}.jpg" for i in range(1, 11)]
    assert publish_today.valid_slides(day, paths)
    for wrong in (paths[:1], paths[:-1], paths[::-1], paths[:-1] + ["img/day/11.jpg"]):
        assert not publish_today.valid_slides(day, wrong)
    assert not publish_today.valid_slides({}, paths[:1])
    assert publish_today.valid_slides({"format": "single image greeting"}, ["greeting.png"])


def test_publish_today_stops_incomplete_cards_and_reports_partial_success():
    day = {"title": "test", "caption": "test", "hashtags": [], "slides": [{}] * 10}
    paths = [f"img/day/{i:02}.jpg" for i in range(1, 11)]
    results = {"instagram": {"status": "success", "post_id": "ig"},
               "threads": {"status": "failed"}}
    for files, expected, calls in ((paths[:1], 1, 0), (paths, 2, 1)):
        with patch.object(publish_today.os, "chdir"), \
             patch.object(publish_today.os.path, "exists", return_value=True), \
             patch.object(publish_today, "slide_paths", return_value=files), \
             patch.object(publish_today, "log") as log, \
             patch("builtins.open", return_value=io.StringIO(json.dumps(day))), \
             patch.object(post, "main", return_value=results) as publisher:
            assert publish_today.main(["publish_today.py", "2099-01-01"]) == expected
            assert publisher.call_count == calls
            assert not any(": done" in call.args[0] for call in log.call_args_list)


def test_publish_results_keep_platforms_and_comments_separate():
    env = {"BASE_URL": "https://test.invalid", "IG_USER_ID": "ig", "PAGE_TOKEN": "fake",
           "THREADS_USER_ID": "th", "THREADS_TOKEN": "fake"}
    cases = [
        (None, None, None, True, ("success", "success"), 0),
        (RuntimeError("prepare"), None, None, True, ("failed", "success"), 2),
        (RuntimeError("prepare"), RuntimeError("prepare"), None, True, ("failed", "failed"), 1),
        (post.PublishUncertain("response lost"), None, None, True, ("uncertain", "success"), 2),
        (None, None, None, False, ("success", "unconfigured"), 2),
        (None, None, RuntimeError("comment"), True, ("success", "success"), 2),
    ]
    with tempfile.NamedTemporaryFile() as image:
        image.write(b"picture")
        image.flush()
        for ig_error, th_error, reply_error, configured, states, code in cases:
            credentials = {**env, "THREADS_USER_ID": "th" if configured else ""}
            with patch.dict(os.environ, credentials, clear=True), \
                 patch.object(post, "load_env"), \
                 patch.object(post, "fresh_threads_token", side_effect=lambda token: token), \
                 patch.object(post.urllib.request, "urlopen", return_value=io.BytesIO(b"picture")), \
                 patch.object(post, "post_instagram", side_effect=ig_error, return_value={"id": "ig-post"}), \
                 patch.object(post, "post_threads", side_effect=th_error, return_value={"id": "th-post"}), \
                 patch.object(post, "reply_graph", side_effect=reply_error, return_value={"id": "ig-comment"}), \
                 patch.object(post, "reply_threads", return_value={"id": "th-comment"}):
                results = post.main(["post.py", "--reply", "reply", "caption", image.name])
            assert tuple(r["status"] for r in results.values()) == states, results
            assert post.exit_code(results) == code, results
            if states[0] == "success":
                assert results["instagram"]["post_id"] == "ig-post"
            if reply_error:
                assert results["instagram"]["reply"]["status"] == "failed"


def test_publish_response_errors_are_uncertain_not_safe_to_retry():
    for result, error in (({}, None), (None, RuntimeError("connection lost"))):
        with patch.object(post, "call", return_value=result, side_effect=error):
            try:
                post.publish_call("https://test.invalid/publish", {})
            except post.PublishUncertain:
                pass
            else:
                raise AssertionError("a sent publish request needs manual verification")


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("all passed")
