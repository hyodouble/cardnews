# cardnews

Card-news carousels for **What's Hot Korea** — Korean news, trends and culture
explained in English.

This repository does two jobs:

1. **Image host.** GitHub Pages serves `img/` as public URLs. The Meta APIs
   accept image URLs only; they cannot take a file upload, so every slide has
   to be reachable on the open web before it can be published.
2. **Publisher.** `post.py` pushes one carousel to Instagram, the Facebook
   page and Threads in a single run.

## Accounts

| Platform | Handle | ID |
|---|---|---|
| Instagram | `whatshotkorea` (business) | see `.env` |
| Facebook page | What's Hot Korea | `1253255244544447` |
| Threads | `@whatshotkorea` | see `.env` |

The Instagram account is linked to the Facebook page, which is what makes the
Instagram Content Publishing API available. All three post to profiles we own,
so the Meta app stays in development mode and needs no App Review.

## Publishing a carousel

Setting this up on another computer is documented separately in `SETUP.md`,
including the Meta configuration and how the credentials travel.

```bash
cp .env.example .env      # fill in the IDs and tokens once
git add img/ && git commit -m "add slides" && git push
python post.py --reply "first comment" "caption text" img/2026-12-27/01.jpg ...
```

Every post ships with one reply, left as a comment on Instagram and Facebook
and as a threaded reply on Threads. It adds one fact the carousel left out and
ends on a question back to the reader. Threads re-circulates a post on its
replies, so the reply is what keeps a post alive past its first hour -- the
2026-09-01 carousel reached 2,258 views on 5 followers off three reposts, and
zero replies.

Weekend posts go up in full before the weekend starts. Saturday and Sunday are
worked on from a different computer, so their day folder, `content/<date>.json`,
the rendered `img/<date>/` cards **and** the `assets/<date>/` source photos are
all committed and pushed -- the photos included, not just the slides, so nothing
has to be regenerated on the other machine.

Push first. `post.py` refuses to run if a slide is not yet reachable at its
public URL — that check exists because Meta's error for an unreachable image
is unhelpful.

## One command for a whole day

`run_day.ps1` does the remaining work for a day whose content file and ten
photos are already in the repo: pull, render the slides into `img/<date>` and
the desktop day folder, write the brief, commit and push, wait until GitHub
Pages actually serves the first slide, then publish.

```powershell
powershell -ExecutionPolicy Bypass -File run_day.ps1                    # today
powershell -ExecutionPolicy Bypass -File run_day.ps1 -Date 2026-09-14
powershell -ExecutionPolicy Bypass -File run_day.ps1 -RenderOnly        # stop before posting
powershell -ExecutionPolicy Bypass -File run_day.ps1 -Yes               # no confirmation
```

It asks before it posts. That question is the manual step this repo keeps on
purpose, not an accident; `-Yes` skips it.

The wait before publishing is not padding. `post.py` HEADs every slide URL and
refuses to run if one is not public yet, and Pages takes about a minute to
deploy after a push.

If the script itself breaks, the three commands it wraps still work by hand:

```powershell
python make_cards.py content/2026-09-14.json img/2026-09-14 "$env:USERPROFILE\Desktop\2026-09-14_월요일\slides"
python make_brief.py content/2026-09-14.json "$env:USERPROFILE\Desktop\2026-09-14_월요일"
git add img/2026-09-14 && git commit -m "Render the 2026-09-14 slides" && git push
python publish_today.py 2026-09-14
```

Publishing runs on a system-user token that does not expire, so the old
60-day refresh is gone. `publish_today.py` takes no arguments and publishes the
day's carousel if it is ready, so a post goes out when it is run and not before:

```bash
python publish_today.py                # today
python publish_today.py 2026-09-06     # a specific day
```

The content must contain ten slides and images named `01` through `10`, in
order. Only content marked `"format": "single image greeting"` may publish a
single image. An incomplete render stops before any publish call.

`publish.log` records each platform's status (`success`, `failed`,
`unconfigured`, or `uncertain`), confirmed post IDs, and separate comment
results. Exit code `0` means all requested posts and comments completed;
`2` means at least one post succeeded but the run is incomplete; `1` means no
post was confirmed or validation failed. Both day scripts preserve this code.
Check each platform before retrying an incomplete run: a lost publish response
can still mean the post is live. The scripts do not automatically retry posts.

**Publishing is manual.** There was a daily 08:00 Windows task; it was removed on
2026-09-04 so that the day's post is a decision rather than a default -- the
morning a carousel went viral, the next one was already firing on its own. The
task also ran in a logged-on console session, so closing the window killed it
mid-upload and left `publish.log` with a `publishing` line and no result.
`register_schedule.ps1` is still in the repo if the schedule is ever wanted back.

The page token needs `instagram_manage_comments` and `pages_manage_engagement`
on top of the publishing scopes, or `--reply` fails with OAuth 10 on Instagram
and OAuth 200 on Facebook while the Threads reply still goes through. Threads
replies run on the separate Threads token and need nothing extra.

Both scopes were added to the app's use cases on 2026-09-02, but no login
dialog would hand back a token carrying them: the Graph API Explorer dies on
`Invalid Scopes: pages_read_user_content`, and every hand-built OAuth dialog
answers `URL을 읽어들일 수 없습니다` because this app is built on use cases and
has no Facebook Login product, so there is nowhere to register a redirect URI.

The way through was a **system user**. `cardnews-publisher`
(id 61594067399687) in the business portfolio holds the page, the Instagram
account and the app, and its token never expires. `adopt_system_token.py`
trades that token for the page token and writes both into `.env`:

```bash
python adopt_system_token.py <file holding the system-user token>
```

That fixed Instagram: comments now go up through the API, and
`comment.py <post id> ["text"]` backfills one onto a post that is already up.

Facebook page comments still refuse with OAuth 200. The page token does carry
`pages_manage_engagement` -- `debug_token` lists it -- but its granular scopes
come back with no `target_ids`, so the permission is attached to no page at
all. Reads fail the same way. A system user cannot fix that on its own: a
comment call only accepts a page token, and this page token is not bound to
the page. Closing it needs either App Review for the two comment permissions,
or a Facebook Login use case added to the app so a user token from the page's
own admin can mint the page token. Until then Facebook comments go up by hand
from the `reply` in each `content/<date>.json`.

To reissue the page token with a new set of scopes:

```bash
# 1. approve the scopes -- the Explorer permission list hides anything whose
#    product is not added to the app, so ask for them in the URL instead
open "https://www.facebook.com/v21.0/dialog/oauth?client_id=$APP_ID&redirect_uri=https://www.facebook.com/connect/login_success.html&response_type=token&scope=pages_show_list,pages_read_engagement,pages_manage_posts,pages_manage_engagement,instagram_basic,instagram_content_publish,instagram_manage_comments,business_management"
# 2. copy #access_token=... out of the address bar into USER_TOKEN in .env
# 3. fill APP_ID and APP_SECRET in .env too, then
python refresh_token.py
```

This route is dead until a Facebook Login use case is added to the app; the
dialog rejects the redirect URI before it ever asks about scopes.

`redirect_uri` has to be listed under Facebook Login > Settings > Valid OAuth
Redirect URIs first. The user token from that dialog lives about an hour;
`refresh_token.py` trades it for a long-lived one and stores the page token it
yields, which does not expire.

## Making a carousel

One JSON per post lives in `content/<date>.json`: ten slides, the caption, the
hashtags, a `reply` for the first comment, and a `fact_check` list of claims
that still need verifying. Slide
copy follows the rules in `claude-project-instructions.md`, kept here so the
prompt is versioned alongside the output rather than living only in the Claude
web UI.

```bash
python make_cards.py content/2026-08-28.json img/2026-08-28 "<desktop>/2026-08-28_금요일/slides"
python make_brief.py content/2026-08-28.json "<desktop>/2026-08-28_금요일"
```

Slides are English only. Posts through 2026-09-02 also shipped a Korean edition
rendered from a `ko` block on each slide; that was dropped on 2026-09-02 because
the audience reads English and the second translation cost more to write than it
returned. The old `ko` blocks are still in those files and are simply ignored.

`make_cards.py` renders 1080x1080 JPGs in the account palette — four slide
types (`hook`, `content`, `stat`, `cta`) picked per slide by its `type` field.
It accepts several output directories so the repo copy and the desktop working
copy are written in one pass. `make_brief.py` writes the human-facing README
for a day folder: caption to copy, hashtags, fact-check flags, slide text.

Headlines are set in Anton, Korean text in Pretendard, chosen per line so a
Hangul word inside an English headline does not drag the whole line into a
different typeface. Both are bundled in `fonts/`.

The wordmark and the slide counter used to be set in `seguisb.ttf`, Segoe UI
Semibold, which ships with Windows and is not ours to put in `fonts/`. Pillow
found it in the system font folder on Windows and raised `OSError: cannot open
resource` everywhere else, so the slides could only be rendered on the one
machine. They are set in the bundled **Archivo SemiBold** now -- which was
already sitting in `fonts/`, unused -- and rendering runs anywhere. Side by side
at 22px the two are not tellable apart; Archivo is a hair wider.

Swapping a Microsoft font for a lookalike is the fix here. Only redistributing
the file itself is off limits.

## Generating the photos

Ten photos per post come out of Gemini in image mode, one per prompt in that
day's `PROMPTS.md`, saved into `assets/<date>/` under the filenames the renderer
expects. Two rules on regenerating, because a regeneration costs a full image
call and usually buys nothing:

- **Resize the download to 1024x1024 before saving it.** "원본 크기 다운로드" returns
  2048x2048, and the watermark trim below only runs on a 1024x1024 image, so a 2048
  file carries the ✦ straight onto the card. `sips -z 1024 1024 <download> --out
  assets/<date>/<name>.png` does it; the mark scales down with the picture and the
  trim still lands on it.

- **Never regenerate to fix the aspect ratio.** Gemini's chat view crops results
  to a wide preview, but the file it hands over is square. A "make it 1:1"
  follow-up returns the same picture again.
- **Never regenerate to fix the Gemini watermark.** `make_cards.py` trims 12% off
  the right and bottom edges, which takes the ✦ mark with it.

Regenerate only when the picture itself is wrong: the subject or the composition
does not match what the slide claims, a logo or legible text got in, or the
prompt was based on a wrong mental image of the real thing. That last one is
worth a search first — the 2026-09-02 응원단상 photo had to be redone because the
prompt described a tower in the middle of the stands instead of the low deck at
the front, and looking at a real photo settled it in one attempt.

## Reels

A carousel reaches the people who already follow the account. Reels are the only
format Instagram puts in front of everyone else, which is the whole problem on a
new account, so the same ten cards also go out as one vertical video:

```bash
python make_cards.py content/2026-09-05.json --reel   # img/<date>-reel, no swipe cue
python make_reel.py img/2026-09-05-reel               # reel.mp4, 3s a card
```

**Reels are uploaded by hand, from the phone.** `post.py` has no REELS path on
purpose. A Reel published through the API can only carry the audio baked into the
file, and licensed music is attachable in the app alone -- automating the upload
would trade away the one distribution lever the format has. The video is silent
apart from a null audio track, so a track gets picked in the app at upload.

Nothing else is in the way if that changes: GitHub Pages already serves the mp4 as
`video/mp4`, so the API path is a `media_type=REELS` container with a `video_url`
and a status poll while the video is processed.

## Scheduled posts

| Date | Topic | Status |
|---|---|---|
| 2026-08-28 (금) | Chimaek and Burning Friday | slides ready, unpublished |
| 2026-08-29 (토) | Hiking gear as a social uniform | slides ready, unpublished |
| 2026-08-30 (일) | Kinship terms for strangers | slides ready, unpublished |
| 2026-08-31 (월) | Chukuigeum, the wedding cash ledger | published manually (English edition) |
| 2026-09-01 (화) | Jari-matgi, leaving a laptop on the table | slides ready |
| 2026-09-02 (수) | KBO cheering culture, a song per batter | published via API to Instagram, Facebook and Threads |
| 2026-09-03 (목) | Daeri unjeon, a stranger drives your car home | published via API to Instagram, Facebook and Threads |
| 2026-09-04 (금) | Chasu, a night out in numbered rounds | published via API to Instagram, Facebook and Threads |
| 2026-09-05 (토) | Jjimjilbang, sleeping on a floor full of strangers | slides ready, unpublished |
| 2026-09-06 (일) | Muin minwon balgeupgi, documents from a kiosk | slides ready, unpublished |
| 2026-09-07 (월) | Bidaemyeon baedal, nobody answers the door | published via API to Instagram, Facebook and Threads |
| 2026-09-08 (화) | Myeongjeol seonmul set, canned ham as the safe gift | published via API to Instagram, Facebook and Threads |
| 2026-09-09 (수) | Noyakjaseok, the empty seats nobody sits in | published via API to Instagram, Facebook and Threads; Facebook's first comment did not go up |
| 2026-09-10 (목) | Beolcho, mowing the ancestors' graves before Chuseok | published via API to Instagram, Facebook and Threads; Instagram answered 403 but published, its first comment was posted by hand, Facebook's first comment did not go up |
| 2026-09-11 (금) | Hangang ramyeon, the ₩4,000 dinner everyone overpays for | published via API to Instagram, Facebook and Threads; Instagram answered 403 but published and its first comment went up on a retry, Facebook's first comment did not go up |
| 2026-09-12 (토) | Insaeng nekeot, the photo booth that ends the night | 카드 10장 렌더 완료, 미발행 |
| 2026-09-13 (일) | Hagwon, the second school day that ends at 10pm | 카드 10장 렌더 완료, 미발행 |
| 2026-09-14 (월) | Jeonse, the lease with no rent and a deposit the size of the flat | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's did not |
| 2026-09-15 (화) | Korean age, the country where you had three ages at once | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's did not |
| 2026-09-16 (수) | MBTI, the four letters that reached the job ads | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's did not |
| 2026-09-17 (목) | Suneung, the day the country clears its sky | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's did not |
| 2026-09-18 (금) | Nunchi, the skill Koreans rate higher than talking | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's did not |
| 2026-09-19 (토) | Gwiseong, the weekend half the country is on the same road | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's did not |
| 2026-09-20 (일) | Digital door locks, the house key you cannot put on a keyring | published via API to Instagram, Facebook and Threads |
| 2026-09-21 (월) | Myeongjeol janseori, the holiday questions families are retiring | published via API to Instagram, Facebook and Threads on the second run; the first was refused with OAuth 200 `API access blocked` |
| 2026-09-22 (화) | Sanhujoriwon, the two weeks mothers book after giving birth | published via API to Instagram, Facebook and Threads |
| 2026-09-23 (수) | Banchan, the side dishes that arrive before you order | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's did not |
| 2026-09-24 (목) | Songpyeon, the rice cake Koreans say decides your future kids | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-09-25 (금) | Chuseok greeting, moon rabbits pounding rice cake (single image) | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-09-26 (토) | Myeongjeol jeunghugun, the holiday syndrome Koreans wake up with after Chuseok | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-09-27 (일) | Daiso, the store where nothing costs more than 5,000 won | published via API to Facebook and Threads; Instagram refused one slide URL (9004 "Only photo or video") on the first run and went up on a by-hand retry minutes later; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-09-28 (월) | Ppalli-ppalli, why Koreans hit the elevator door-close button first | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-09-29 (화) | The unread "1" on KakaoTalk, and why Koreans read it as being ignored | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-09-30 (수) | Korean couples counting their relationship in days: day 100, the 14th of every month, Black Day | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-01 (목) | Armed Forces Day: why Korean men still serve 18 months (armistice, not peace), the buzz-cut goodbye, BTS | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-02 (금) | "Have you eaten?" as the Korean hello: hungrier times, bap as rice and meal, "let's eat sometime" | published via API to Instagram, Facebook and Threads (Threads answered 500 and was retried by hand, first time without hashtags); Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-03 (토) | Gaecheonjeol: the Dangun myth, the bear that ate garlic and mugwort, Hongik ingan | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-04 (일) | Autumn foliage forecasts: danpung maps, the official "first foliage" and 80% peak, the color line moving south, tour-bus leaf-peeping | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-05 (월) | Substitute holidays: why Saturday's Foundation Day became Monday off, the 2014 start and later expansions, the five-worker line, two long weekends this week | published via API to Instagram, Facebook and Threads (Threads answered 400 "media not found" and was retried by hand); Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-06 (화) | Red-ink names: why a name written in red feels like death, the competing origin stories, the number 4, red stamps being fine | published via API to Instagram, Facebook and Threads (Threads answered 500 transient and was retried by hand); Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-07 (수) | Camera shutter sound: why Korean phone cameras click even on mute, the 2004 privacy standard (not a law), Japan's same habit, silent camera apps | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-08 (목) | Hangeul Day: the alphabet holiday, King Sejong's 1446 script, letters shaped like the mouth, scholars' opposition, 24 modern letters | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-09 (금) | Konglish: hand phone, eye shopping, fighting, German "Handy", restaurant "service" for free | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-10 (토) | Ondol: heating the floor not the air, kitchen-fire smoke channels to hot-water pipes, araetmok for elders, shoes off, 2018 heritage listing | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-11 (일) | Bungeoppang: fish-shaped winter snack, Japanese taiyaki borrowed then made Korean, cold-season stalls, no-address stalls mapped by apps, head-or-tail debate | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-12 (월) | Kimchi fridge: a second fridge just for kimchi, replacing clay jars buried in the yard, apartment living, fermentation temperature control, November kimjang | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-13 (화) | Doljabi: first-birthday object pick, meaning of each object, why the first birthday, updated trays, 2024 birth rate | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-14 (수) | Chili drying: October roads turn red, peppers become gochugaru for kimjang, sun-dried over machine-dried, hot flat asphalt | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-15 (목) | Resident registration number: 13 digits at birth, first six are the birthday, digit seven is gender, used everywhere, 2014 card leak, number change since 2017 | published via API to Instagram, Facebook and Threads (Threads after two 500 retries); Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-16 (금) | Apartment-centered living: over half of households in apartments, 1970s tower boom, gated complexes, building numbers, apartment as the goal, complex as status, Seoul average over ₩1B | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-17 (토) | National health checkup: government invitation every two years, no bill, birth year picks the year, blood/vision/teeth, endoscopy from 40, sedation, prevention over cure, 2024 uptake, easy to skip | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-18 (일) | Transit transfers: free bus-to-subway switch in the capital area, one card tracks the trip, pay by distance, since 2004, tap out, no zones or paper tickets, transfer window | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-19 (월) | Bank transfers: instant 24/7 account-to-account transfers, receiver name shown before sending, account numbers on wedding invitations, no checks, phone banking apps | published via API to Instagram, Facebook and Threads on 2026-10-20; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-21 (수) | Neighborhood clinics: walk in without booking, no gatekeeper referral, clinic buildings floor by floor, prescription and pharmacy split, about 30% copay, ID check since 2024, 18 visits a year (OECD high) | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-22 (목) | Real-name phones: your phone number is your ID, carrier SMS identity checks, one name per SIM, 2026 face check (petition about 59,000 signatures) | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-23 (금) | Free school lunch: every grade eats free with no income check, nutrition teachers plan the menu, steel trays, the 2011 Seoul referendum that cost the mayor his job, universal vs means-tested, all 11,903 schools as of Feb 2021 | published via API to Instagram, Facebook and Threads; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-24 (토) | Parent payment: ₩1 million a month in the baby's first year, same amount rich or poor, a welcome card at birth, daycare fees paid instead, child allowance takes over, cash rather than a tax break | published via API to Instagram, Facebook and Threads on 2026-10-25; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-26 (월) | Emergency alert texts: jaenan munja to every phone at once, three levels with three sounds, the top one can't be turned off, missing-person alerts too, a weekly buzz, the 2023 Seoul evacuation alert, cell broadcast rather than your number | published via API to Instagram, Facebook and Threads on 2026-10-27; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-27 (화) | Severance pay: a month's wages per year worked | published via API to Instagram, Facebook and Threads on 2026-10-28 (Threads re-run after a new token); Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-29 (목) | Housing subscription (cheongyak): new apartments won by points and lottery | published via API to Instagram, Facebook and Threads on 2026-10-29; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-30 (금) | Waste sorting (bunrisugeori): pay-per-bag trash, weighed food scraps, six bins | published via API to Instagram, Facebook and Threads on 2026-10-30; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-10-31 (토) | Halloween in Korea: English academy parties, apartment trick-or-treat by sign-up, theme park zombies, cafe treats, no day off | first post (16:00) carried the cached funeral-hall slides and an Itaewon slide; the user deleted it. Re-posted 16:17 via API to Instagram, Facebook and Threads with the Itaewon slides replaced; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |

All of them are evergreen culture explainers rather than breaking news. Check
each day's `fact_check` list before publishing.

## Topic ideas

- **Packing movers and the ladder truck.** A crew packs the flat and a truck lifts
  everything through a fifteenth-floor window. It is the closest match to the
  daeri unjeon shape found so far -- a stranger handles your things, the machine
  is the spectacle, and the trade has a name, a price and a workforce. **Do not
  write it yet.** On 2026-08-27 a moving company's ladder truck tipped over in
  Cheonan and killed a seven-year-old on the way to school, with two workers
  arrested the next day; a mover had already fallen thirty metres to his death in
  Incheon that May. A bright "look what Korea built" carousel does not survive
  landing in the same month as that. Revisit in 2027, and only if the shadow
  slide can carry chronic risk rather than a specific death.

- **Parcels left at the door.** Couriers leave boxes in the hallway or with the
  guard, and they are still there hours later. Hold this one back for a while:
  the 2026-09-01 jari-matgi carousel already spent the "nothing gets stolen
  here" angle on a laptop in a cafe, and two posts making the same point in the
  same month read as one post twice. Worth pairing with something the laptop
  card could not carry -- the guard's office as an informal delivery locker, and
  what happens when a box does go missing.

## API publishing

The Meta app `korea-cardnews-publisher` was restricted for "unusual activity"
on 2026-08-31 and every call failed with OAuth 190 / 200. The restriction was
gone by 2026-09-02: the same `.env` tokens published the KBO carousel to all
three platforms in one `post.py` run. If the errors come back, wait the app out
rather than registering a replacement -- a second app reads as evasion and puts
the Instagram account at risk.

An Instagram `media_publish` can answer 403 OAuth 4 / subcode 2207051
("Application request limit reached") **and still publish the carousel**. On
2026-09-08 both the scheduled run and the retry came back with that error and
both posts went up, which had to be deleted by hand from the app -- the
Instagram Graph API has no media delete. Before retrying an Instagram failure,
list the account's recent media and check whether the post is already there:

```bash
python -c "import os,post; post.load_env(); ig=os.environ['IG_USER_ID']; print(post.call(f'{post.GRAPH}/{ig}/media',{'fields':'id,timestamp','limit':'3','access_token':os.environ['PAGE_TOKEN']},'GET'))"
```

`content_publishing_limit` tells the two apart: real quota exhaustion shows
`quota_usage` at the cap, while this block leaves it near zero.
| 2026-11-01 (일) | Hospital funeral halls (jangnyesikjang): three-day funerals, mourners at any hour, yukgaejang, wreaths, 94% cremation | published via API to Instagram, Facebook and Threads on 2026-11-02; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-11-03 (화) | Dashcams (beulraekbakseu): parked-mode recording, insurance discounts, fault ratios (gwasil biyul), crash-clip YouTube shows, 3.47M citizen traffic reports in 2025 | published via API to Instagram, Facebook and Threads on 2026-11-03; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-11-06 (금) | Free subway after 65: 1984 start, senior card, Onyang day trips, senior subway couriers, Seoul Metro ₩448.8B loss in 2025, raise-to-70 debate | published via API to Instagram, Facebook and Threads on 2026-11-06; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-11-07 (토) | Highway rest stops (hyugeso): 200+ stops, hodu-gwaja, so-tteok so-tteok, Deokpyeong dog park, back gates, Haengdamdo island stop, 877K americanos over Chuseok 2025 | published via API to Instagram, Facebook and Threads on 2026-11-07; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-11-08 (일) | Weekly holiday pay (juhyu sudang): 15-hour line, any business size, real minimum wage ₩12,384, 14-hour shift splitting, 2.03M people working 1-14 hours (July 2026) | published via API to Instagram, Facebook and Threads on 2026-11-08; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-11-09 (월) | Parental leave (yuga hyujik): 1 year per parent, 18 months each if both take 3+ months, ₩2.5M/2M/1.6M caps, 6+6 up to ₩4.5M, 20-day paternity leave, 67,200 fathers on leave in 2025 (36.5%) | published via API to Instagram, Facebook and Threads on 2026-11-09; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-11-10 (화) | City-run singles' nights: local governments and some companies set up dating events for young residents | published via API to Instagram, Facebook and Threads on 2026-11-10; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-11-11 (수) | Pepero Day, Garaetteok Day and Farmers' Day on 11/11, and why students can't give Pepero to their teachers | published via API to Instagram, Facebook and Threads on 2026-11-11 after re-triggering a failed GitHub Pages deploy; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-11-12 (목) | Medical tourism for skin care: 2 million foreign patients in 2025, 63% for dermatology, Rejuran salmon shots, the ended cosmetic VAT refund | published via API to Instagram, Facebook and Threads on 2026-11-12; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-11-13 (금) | Suneung week: sticky taffy and rice cakes, fork and toilet paper, no seaweed soup, parents praying at temples, 551,864 applicants | published via API to Instagram, Facebook and Threads on 2026-11-13; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-11-14 (토) | Convenience stores: cook ramyeon inside, half-price parcels, medicine since 2012, 1+1 deals, ATM and transit top-up, tourists, 53,266 stores | published via API to Instagram, Facebook and Threads on 2026-11-14; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-11-15 (일) | Double parking: leave the car in neutral, phone number on the dashboard, push-to-move etiquette | published via API to Facebook and Threads on 2026-11-16; Instagram failed once fetching 04.png and went up on a retry; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-11-16 (월) | Free flu shot for kids, pregnant women and seniors: NIP schedule, ID check, nearby clinics | published via API to Instagram, Facebook and Threads on 2026-11-17; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-11-17 (화) | Fan death: the 1927 newspaper warning, 2006 consumer agency alert, door-open and timer habits, what science says | published via API to Instagram, Facebook and Threads on 2026-11-18; Threads failed once fetching slide 04 and went up on retry; Instagram and Threads first comments went up, Facebook's was refused with OAuth 200 |
| 2026-12-27 (일) | Inheriting a parent's debt: the three month window to refuse it | published via API to Instagram and Threads on 2026-12-27; Instagram and Threads first comments went up |
| 2026-12-28 (월) | Newlyweds who put off registering their marriage: home loan limits, no right to inherit | published via API to Instagram and Threads on 2026-12-28; Instagram and Threads first comments went up |
| 2026-12-29 (화) | Giving up a year to retake the college entrance exam | published via API to Instagram and Threads on 2026-12-29; Instagram and Threads first comments went up (Instagram on the second try after media upload error 2207032) |
| 2026-12-30 (수) | Moving costs more on the days the wandering ghost is away (son eomneun nal) | published via API to Instagram and Threads on 2026-12-30; Instagram and Threads first comments went up |
| 2026-12-31 (목) | Everyone reaches drinking age on the same day, January 1 | published via API to Instagram and Threads on 2026-12-31; Instagram and Threads first comments went up |
| 2027-01-01 (금) | New Year greeting: a red sheep in hanbok at the first sunrise (single image) | published via API to Instagram and Threads on 2027-01-01; Instagram and Threads first comments went up |
| 2027-01-02 (토) | The divorce waiting period: one month, or three with a minor child | published via API to Instagram and Threads on 2027-01-02; Instagram and Threads first comments went up |

## License

The code is released under the MIT License; see `LICENSE`. The fonts in
`fonts/` are not covered by it: Anton, Pretendard and Archivo are distributed
by their authors under the SIL Open Font License 1.1.
