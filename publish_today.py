#!/usr/bin/env python3
"""Publish one day's carousel without arguments, for the scheduler to call.

Usage:
    python publish_today.py [YYYY-MM-DD]

Reads content/<date>.json for the caption, hashtags and first comment, takes
the images from img/<date>/ -- ten slides, or one greeting card -- and hands
the lot to post.py. Defaults to today, which is what the 08:00 task runs.

Every run appends to publish.log, because a scheduled run has nobody watching
it. A run that finds no content file or no slides exits without calling Meta.
"""
import datetime
import glob
import json
import os
import sys

import post

SLIDES = 10


def log(message):
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {message}"
    print(line)
    with open("publish.log", "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def alt_text(slide):
    """The words on the slide, in reading order.

    A slide is a picture of text. Without this, neither a screen reader nor a
    search engine can read any of it.
    """
    words = [slide.get(key, "").replace("**", "").strip()
             for key in ("kicker", "stat", "headline", "body", "note", "button")]
    return " ".join(w if w[-1] in ".?!\"" else w + "." for w in words if w)


def slide_paths(date):
    """Slides are JPG since 2026-12-27. Older days and hand-made cards are PNG."""
    return sorted(glob.glob(f"img/{date}/*.jpg") or glob.glob(f"img/{date}/*.png"))


def valid_slides(day, paths):
    if day.get("format") == "single image greeting":
        return not day.get("slides") and len(paths) == 1
    slides = day.get("slides", [])
    return (len(slides) == SLIDES and len(paths) == SLIDES
            and [os.path.splitext(os.path.basename(p))[0] for p in paths]
            == [f"{i:02}" for i in range(1, SLIDES + 1)])


def main(argv):
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    date = argv[1] if len(argv) > 1 else datetime.date.today().isoformat()

    content = f"content/{date}.json"
    if not os.path.exists(content):
        log(f"{date}: no {content}, nothing to publish")
        return 0

    with open(content, encoding="utf-8") as fh:
        day = json.load(fh)

    # A greeting day is one image; a carousel day is ten. Anything in between is
    # a half-rendered day and must not go up.
    paths = slide_paths(date)
    if not valid_slides(day, paths):
        log(f"{date}: images do not match content; needs ordered 01–10 slides or an explicit single image greeting")
        return 1

    caption = day["caption"] + "\n\n" + " ".join(day["hashtags"])
    argv = ["post.py"]
    if day.get("reply"):
        argv += ["--reply", day["reply"]]
    argv += [caption] + paths

    log(f"{date}: publishing {day['title']}")
    try:
        results = post.main(argv, [alt_text(s) for s in day.get("slides", [])],
                           topic=day.get("threads_topic", "Korea"))
    except SystemExit as exc:  # post.py exits on unreachable images
        log(f"{date}: post.py stopped -- {exc}")
        return 1
    except Exception as exc:
        log(f"{date}: FAILED -- {exc}")
        return 1
    code = post.exit_code(results)
    log(f"{date}: {'done' if code == 0 else 'incomplete; check before retrying'} -- "
        + json.dumps(results, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
