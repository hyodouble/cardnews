#!/usr/bin/env python3
"""Take slides out of the repo two months after their edition. run_day.sh calls this.

Usage:
    python prune_slides.py [--dry-run]

GitHub Pages serves 1 GB at most, and a published post does not need the files
any more: Instagram and Threads keep their own copies. An edition with more
than 1,000 views on Threads stays, and so does one whose count cannot be read.
Posts, content/ and the git history are never touched. To bring a day back:
    git checkout <commit that removed it>^ -- img/<date>
"""
import datetime
import json
import os
import re
import subprocess
import sys

import post

DAYS = 61
LIMIT = 1000


def old_days(days, today):
    cutoff = (today - datetime.timedelta(days=DAYS)).isoformat()
    return sorted(d for d in days if d < cutoff)


def leaving(old, views):
    """Only the days that are known to have at most LIMIT views."""
    return [d for d in old if views.get(d, LIMIT + 1) <= LIMIT]


def start(text):
    """A post is found by the start of its caption; no file holds the post ids."""
    return re.sub(r"\W+", "", text or "").lower()[:60]


def read_views(days):
    token, user = os.environ["THREADS_TOKEN"], os.environ["THREADS_USER_ID"]
    ids, after = {}, ""
    while True:
        page = post.call(f"{post.THREADS}/{user}/threads",
                         {"fields": "id,text", "limit": "100", "after": after, "access_token": token}, "GET")
        ids.update((start(p.get("text")), p["id"]) for p in page["data"])
        after = page.get("paging", {}).get("cursors", {}).get("after", "")
        if not after or not page["data"]:
            break
    views = {}
    for day in days:
        with open(f"content/{day}.json", encoding="utf-8") as fh:
            media = ids.get(start(json.load(fh).get("caption")))
        if media:
            views[day] = post.call(f"{post.THREADS}/{media}/insights",
                                   {"metric": "views", "access_token": token},
                                   "GET")["data"][0]["values"][0]["value"]
    return views


def main(argv, today=None):
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    tracked = subprocess.run(["git", "ls-files", "img"], capture_output=True, text=True, check=True).stdout
    old = old_days(set(re.findall(r"^img/(\d{4}-\d\d-\d\d)/", tracked, re.M)),
                   today or datetime.date.today())
    if not old:
        print(f"no slides older than {DAYS} days")
        return
    post.load_env()
    views = read_views(old)
    go = leaving(old, views)
    for day in old:
        print(day, views.get(day, "views unknown"), "leaves" if day in go else "stays")
    if go and "--dry-run" not in argv:
        subprocess.run(["git", "rm", "-r", "-q"] + [f"img/{d}" for d in go], check=True)
        subprocess.run(["git", "commit", "-q", "-m",
                        f"Take out the slides of {', '.join(go)} (two months old, at most {LIMIT} views)"],
                       check=True)


if __name__ == "__main__":
    main(sys.argv)
