#!/usr/bin/env python3
"""Publish one card-news carousel to Instagram, a Facebook Page and Threads.

Usage:
    python post.py [--reply "comment text"] "caption text" img/slide1.png ...

--reply leaves one comment under the post on all three platforms. Replies are
what Threads re-circulates a post on, so every carousel ships with one.

Images must already be pushed to GitHub Pages -- the Meta APIs only accept
public URLs, never file uploads. The script turns each local path into
BASE_URL/<path> and hands that to Meta.
"""
import functools
import hashlib
import itertools
import json
import re
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

GRAPH = "https://graph.facebook.com/v21.0"
THREADS = "https://graph.threads.net/v1.0"


class PublishUncertain(RuntimeError):
    """A publish request was sent but its outcome could not be confirmed."""


def publish_call(url, params):
    try:
        result = call(url, params)
        if not result.get("id"):
            raise RuntimeError("publish response has no post id")
        return result
    except Exception as exc:
        raise PublishUncertain(str(exc)) from exc


def exit_code(results):
    """0: all complete, 2: some published but incomplete, 1: none confirmed."""
    if results and all(r["status"] == "success" and
                       r.get("reply", {}).get("status", "success") == "success"
                       for r in results.values()):
        return 0
    return 2 if any(r["status"] == "success" for r in results.values()) else 1


def load_env(path=".env"):
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


def save_env(key, value, path=".env"):
    """Rewrite one line in place so the comments and the other keys survive."""
    with open(path, encoding="utf-8") as fh:
        env = fh.read()
    env = re.sub(rf"^{key}=.*$", lambda _: f"{key}={value}", env,
                 count=1, flags=re.M)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(env)


def call(url, params, method="POST"):
    data = urllib.parse.urlencode(params).encode()
    if method == "GET":
        req = urllib.request.Request(f"{url}?{data.decode()}")
    else:
        req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        # Meta puts the actual reason in the body; the status line alone is useless.
        raise RuntimeError(f"{exc.code} {url}: {exc.read().decode()[:500]}") from None


def fresh_threads_token(token):
    """Renew the 60-day Threads token during its last two weeks.

    An expired token cannot be renewed, only reissued by hand, so every publish
    checks. A failed renewal must not stop the post: the old token still works
    until it expires.
    """
    try:
        expires = call(f"{THREADS}/debug_token",
                       {"input_token": token, "access_token": token},
                       "GET")["data"]["expires_at"]
        if expires - time.time() > 14 * 86400:
            return token
        new = call("https://graph.threads.com/refresh_access_token",
                   {"grant_type": "th_refresh_token", "access_token": token},
                   "GET")["access_token"]
        save_env("THREADS_TOKEN", new)
    except Exception as exc:
        print(f"threads token renewal FAILED: {exc}", file=sys.stderr)
        return token
    print("threads token renewed for 60 days")
    return new


def wait_ready(base, container_id, token, tries=20):
    """Meta builds carousel containers asynchronously; publish too early and it 400s.

    The two APIs disagree on the field name: Graph reports ``status_code``,
    Threads reports ``status`` and rejects the other outright.
    """
    field = "status" if base == THREADS else "status_code"
    for _ in range(tries):
        state = call(base + "/" + container_id,
                     {"fields": field, "access_token": token}, "GET").get(field)
        if state == "FINISHED":
            return
        if state in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"container {container_id} failed: {state}")
        time.sleep(3)
    raise TimeoutError(f"container {container_id} never finished")


def post_instagram(images, caption, ig_id, token):
    # Meta rejects a carousel with one child, so a single image posts on its own.
    if len(images) == 1:
        container = call(f"{GRAPH}/{ig_id}/media",
                         {**images[0], "caption": caption,
                          "access_token": token})["id"]
        wait_ready(GRAPH, container, token)
        return publish_call(f"{GRAPH}/{ig_id}/media_publish",
                    {"creation_id": container, "access_token": token})
    children = [
        call(f"{GRAPH}/{ig_id}/media",
             {**image, "is_carousel_item": "true", "access_token": token})["id"]
        for image in images
    ]
    parent = call(f"{GRAPH}/{ig_id}/media", {
        "media_type": "CAROUSEL",
        "children": ",".join(children),
        "caption": caption,
        "access_token": token,
    })["id"]
    wait_ready(GRAPH, parent, token)
    return publish_call(f"{GRAPH}/{ig_id}/media_publish",
                {"creation_id": parent, "access_token": token})


def post_facebook(images, caption, page_id, token):
    """Unpublished photos first, then one post that carries them all."""
    urls = [image["image_url"] for image in images]
    if len(urls) == 1:
        return call(f"{GRAPH}/{page_id}/photos",
                    {"url": urls[0], "message": caption, "access_token": token})
    media = [
        {"media_fbid": call(f"{GRAPH}/{page_id}/photos",
                            {"url": u, "published": "false", "access_token": token})["id"]}
        for u in urls
    ]
    params = {"message": caption, "access_token": token}
    for i, item in enumerate(media):
        params[f"attached_media[{i}]"] = json.dumps(item)
    return call(f"{GRAPH}/{page_id}/feed", params)


# Threads rejects anything longer than this, unlike Instagram and Facebook.
THREADS_TEXT_LIMIT = 500


def fit_threads(caption):
    """Trim to what Threads accepts without leaving a sentence hanging.

    Captions are written as English, a "· · ·" rule, then Korean. Dropping
    everything from the rule keeps one whole language rather than half of two.
    Hashtags are dropped: the account does not use them on Threads.
    """
    caption = re.sub(r"[ \t]*#\S+", "", caption).strip()
    if len(caption) <= THREADS_TEXT_LIMIT:
        return caption
    head = caption.split("· · ·")[0].strip()
    if len(head) > THREADS_TEXT_LIMIT:
        head = head[:THREADS_TEXT_LIMIT]
        cut = max(head.rfind(". "), head.rfind("\n"))
        head = (head[:cut + 1] if cut > 0 else head).strip()
    return head


def post_threads(images, caption, user_id, token, topic=""):
    # One topic per post, on the post itself and not on its slides. This is not a hashtag.
    text = {"text": fit_threads(caption), **({"topic_tag": topic} if topic else {})}
    if len(images) == 1:
        container = call(f"{THREADS}/{user_id}/threads",
                         {"media_type": "IMAGE", **images[0], **text,
                          "access_token": token})["id"]
        wait_ready(THREADS, container, token)
        return publish_call(f"{THREADS}/{user_id}/threads_publish",
                    {"creation_id": container, "access_token": token})
    children = [
        call(f"{THREADS}/{user_id}/threads",
             {"media_type": "IMAGE", **image,
              "is_carousel_item": "true", "access_token": token})["id"]
        for image in images
    ]
    # Children are built asynchronously; a parent referencing an unfinished one
    # is rejected as an invalid carousel item.
    for child in children:
        wait_ready(THREADS, child, token)
    parent = call(f"{THREADS}/{user_id}/threads", {
        "media_type": "CAROUSEL",
        "children": ",".join(children),
        **text,
        "access_token": token,
    })["id"]
    wait_ready(THREADS, parent, token)
    return publish_call(f"{THREADS}/{user_id}/threads_publish",
                {"creation_id": parent, "access_token": token})


def reply_graph(post_id, text, _target_id, token):
    """Instagram and Facebook both take a comment on the published object."""
    return publish_call(f"{GRAPH}/{post_id}/comments", {"message": text, "access_token": token})


def reply_threads(post_id, text, user_id, token):
    """A Threads reply is a normal text post that points at its parent."""
    container = call(f"{THREADS}/{user_id}/threads", {
        "media_type": "TEXT",
        "text": fit_threads(text),
        "reply_to_id": post_id,
        "access_token": token,
    })["id"]
    wait_ready(THREADS, container, token)
    return publish_call(f"{THREADS}/{user_id}/threads_publish",
                {"creation_id": container, "access_token": token})


def main(argv, alts=(), topic=""):
    """alts: one description per image, in the same order. May be left out.
    topic: the Threads topic, 1 to 50 characters, no period and no ampersand."""
    reply = ""
    if "--reply" in argv:
        i = argv.index("--reply")
        reply = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    if len(argv) < 3:
        sys.exit(__doc__)
    load_env()
    caption, paths = argv[1], argv[2:]

    base = os.environ["BASE_URL"].rstrip("/")
    # ?v=<hash> makes the CDN fetch this exact render. Without it, a re-rendered
    # date (same path, new picture) went out with the old cached slides.
    images = []
    for p, alt in itertools.zip_longest(paths, alts[:len(paths)]):
        digest = hashlib.md5(open(p, "rb").read()).hexdigest()
        url = f"{base}/{p.replace(os.sep, '/')}?v={digest[:10]}"
        with urllib.request.urlopen(url) as r:
            if hashlib.md5(r.read()).hexdigest() != digest:
                sys.exit(f"Pages still serves an older {p} -- wait for the deploy, then retry")
        # Meta takes 1,000 characters of alt text on both platforms.
        images.append({"image_url": url, **({"alt_text": alt[:1000]} if alt else {})})

    # Instagram publishing runs on the page token too, so one token covers both.
    page_token = os.environ.get("PAGE_TOKEN", "")
    threads_token = os.environ.get("THREADS_TOKEN")
    if threads_token:
        threads_token = fresh_threads_token(threads_token)
    targets = [
        ("instagram", post_instagram, reply_graph,
         os.environ.get("IG_USER_ID"), page_token),
        # Facebook dropped 2026-12-01: no reach worth the run. post_facebook stays for a revert.
        ("threads", functools.partial(post_threads, topic=topic), reply_threads,
         os.environ.get("THREADS_USER_ID"), threads_token),
    ]
    results = {}
    for name, fn, replier, target_id, token in targets:
        # A platform still waiting on its credentials must not block the others.
        if not target_id or not token:
            results[name] = {"status": "unconfigured"}
            print(f"{name} skipped: missing id or token in .env", file=sys.stderr)
            continue
        try:
            result = fn(images, caption, target_id, token)
            results[name] = {"status": "success", "post_id": result["id"]}
            print(name, result)
        except Exception as exc:  # one dead platform must not block the others
            status = "uncertain" if isinstance(exc, PublishUncertain) else "failed"
            results[name] = {"status": status, "error": str(exc)}
            print(f"{name} {status}: {exc}", file=sys.stderr)
            continue
        if not reply:
            continue
        try:
            # The post is already up; a failed comment is not worth aborting on.
            comment = replier(result["id"], reply, target_id, token)
            results[name]["reply"] = {"status": "success", "post_id": comment["id"]}
            print(name, "reply", comment)
        except Exception as exc:
            results[name]["reply"] = {
                "status": "uncertain" if isinstance(exc, PublishUncertain) else "failed",
                "error": str(exc),
            }
            print(f"{name} reply FAILED: {exc}", file=sys.stderr)
    return results


if __name__ == "__main__":
    results = main(sys.argv)
    print(json.dumps(results, ensure_ascii=False))
    sys.exit(exit_code(results))
