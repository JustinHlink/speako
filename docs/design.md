# Speako design document

Group 5 (SE-I I2-5) · CS-GY 6063 Software Engineering I, Section I2 · Prof. Dr. Raz Saremi · December 2026

Speako is one Django app on SQLite, deployed on Render, that uses Whisper on Groq for speech and Claude Haiku for replies. This document describes it as built at release `submission-final-2026-12-08-r2`, which has the same app code as the Final Demo on December 9, 2026.

## Overview

Speako is a web app for adult beginners who recognize basic English words but freeze when they have to speak. A learner holds a short spoken conversation with an AI partner. The partner stays inside the lesson's word list and corrects one mistake per turn, and the lesson ends with a summary.

| Role | What they do |
| --- | --- |
| Learner | Picks a lesson on the learning map, speaks each turn, confirms what was heard, gets one correction per turn and a summary, and flags replies that look wrong |
| Reviewer | Checks flagged replies. Marks a wrong one Incorrect with a reason and a fixed reply, which the learner then sees |
| Curator | Writes a draft lesson, test-runs it against the AI, publishes it to the map, and sees completion and drop-off per lesson |

- **Team:** Group 5 (SE-I I2-5): London Ho, Jingyi Liang, Bhuvan Hawargi, George Gideon Sale, Dehan Wang
- **Course:** CS-GY 6063 Software Engineering I, Section I2, Prof. Dr. Raz Saremi, NYU, Fall 2026
- **Repository:** [github.com/JustinHlink/speako](https://github.com/JustinHlink/speako)
- **Release:** [submission-final-2026-12-08-r2](https://github.com/JustinHlink/speako/releases/tag/submission-final-2026-12-08-r2). The Final Demo ran tag `submission-final-2026-12-08` (commit 37440ea, release PR #37).
- **Live app:** [speako-fnjq.onrender.com](https://speako-fnjq.onrender.com)
- **Final slides:** [Speako deck on Google Slides](https://docs.google.com/presentation/d/1UTZrjtAvn0D5G_a8OWToC-I-iHtupyo2j3irY9jOTKw/edit?usp=sharing)
- **Backlog:** [docs/backlog.md](backlog.md)

## Architecture

The browser talks only to one Django app, and only Django calls the AI services. Pages are server-rendered templates with plain JavaScript; everything else is a JSON API.

```mermaid
flowchart LR
  subgraph Browser["Browser: Chrome or Edge, plain JavaScript"]
    L["Learner<br/>learning map, practice page"]
    R["Reviewer<br/>review page"]
    C["Curator<br/>lessons, test run, analytics"]
  end
  subgraph Render["Render web service: gunicorn, 1 worker, 60 s timeout"]
    V["Pages and JSON API<br/>views.py, reviewer.py, curator.py,<br/>lesson_test.py, analytics.py"]
    Rules["Lesson rules<br/>vocabulary.py, lesson.py,<br/>scenarios.py, progress.py"]
    P["AI boundary<br/>providers.py, groq_stt.py, claude.py,<br/>transcriber.py, gemini.py"]
    DB[("SQLite<br/>11 models")]
  end
  G["Groq API<br/>Whisper large-v3"]
  A["Anthropic API<br/>Claude Haiku"]
  GH["GitHub<br/>develop, then main"]
  CI["GitHub Actions<br/>tests on every PR"]
  L & R & C -->|HTTPS| V
  V --> Rules
  V --> DB
  V --> P
  P -->|recorded clip| G
  P -->|prompt| A
  GH -->|every PR| CI
  GH -->|render.yaml| Render
```

| Part | Files | Responsibility |
| --- | --- | --- |
| Pages and API | `practice/views.py` | Login, learning map, the lesson turn flow, summaries, flags, usage metrics, and the `require_role` check |
| Pages and API | `practice/reviewer.py`, `practice/curator.py` | Reviewer page; curator lesson editing, test runs and publishing |
| Pages and API | `practice/lesson_test.py`, `practice/analytics.py` | Curator test conversations (US-20); completion and drop-off rates (US-03) |
| Lesson rules | `practice/vocabulary.py`, `practice/lesson.py` | Allowed words (lesson words plus the shared beginner list), outside-word checks, summaries |
| Lesson rules | `practice/scenarios.py`, `practice/progress.py` | Each lesson's role and opening line; each learner's map status and retake scores |
| AI boundary | `practice/providers.py` | One place that picks the speech and reply services |
| AI boundary | `practice/groq_stt.py`, `practice/transcriber.py` | Whisper on Groq; local Whisper as the laptop backup |
| AI boundary | `practice/claude.py`, `practice/gemini.py` | Claude Haiku replies, through the $10 usage guard in `gemini.py`; Gemini replies, an optional setting that is off by default |
| Data | `practice/models.py`, `practice/migrations/` | 11 models; migrations also seed the two lessons and the word lists |
| Settings and routes | `speako/settings.py`, `speako/urls.py` | Reads `.env`; maps every page and API route |

### How one spoken turn moves

1. The browser records the turn with MediaRecorder and sends the clip to `/api/transcribe/`.
2. Django sends the clip to Whisper on Groq and saves the text as the attempt's pending transcript. The learner confirms it, or discards it and records again.
3. On confirm, `/api/reply/` asks Claude Haiku for the partner's reply and at most one correction.
4. Django checks the reply and the corrected example against the lesson's allowed words. An off-list reply gets one rewrite. If the rewrite fails too, the API returns 422 and keeps the transcript for a retry.
5. A passing reply is saved as a Turn with its Correction, and the browser reads it aloud with its built-in speech voice. After the last turn, Django saves a LessonSummary.

### Access and safety checks

- `require_role` returns 401 when signed out and 403 for the wrong role. A learner can only open their own attempts.
- `LessonAttempt.busy` blocks a second request on the same attempt with 409, so a double click never makes two paid calls.
- Every Claude call reserves its cost in `ApiUsage` first and stops at the $10 project cap, with no paid fallback. Groq speech calls are not counted.
- API keys live only in `.env` locally or in Render's settings. The tests blank every key.

## Data model

`practice/models.py` defines 11 models. A lesson attempt is the center: it belongs to one learner and one lesson, and holds the turns, their corrections and flags, and the final summary.

```mermaid
erDiagram
  User ||--o{ LessonAttempt : starts
  Lesson ||--o{ LessonWord : has
  Lesson ||--o{ LessonAttempt : "practiced in"
  Lesson ||--o{ LessonTest : "tested by"
  LessonAttempt ||--o{ Turn : has
  LessonAttempt ||--o| LessonSummary : "ends with"
  Turn ||--o| Correction : "may have"
  Turn ||--o| Flag : "may have"
  User |o--o{ Flag : reviews
```

| Model | Key fields | Rules |
| --- | --- | --- |
| User | role: Learner, Reviewer or Curator | Extends Django's user |
| Lesson | scenario, grammar\_goal, turn\_limit, status, opening\_line | turn\_limit 5 to 30; status Draft or Published; opening\_line optional (US-24) |
| LessonWord | lesson, word | One row per lesson word; a word appears once per lesson |
| SharedBeginnerWord | word | The shared beginner list every lesson may use |
| LessonAttempt | learner, lesson, status, pending transcript, busy, started\_at, ended\_at | Status In progress, Completed or Exited; one In progress attempt per learner; UUID id |
| Turn | attempt, turn\_number, learner\_text, ai\_reply | Saved only after the reply passes the word check; one row per turn number |
| Correction | turn, explanation, corrected\_example | At most one per turn |
| LessonSummary | attempt, words\_used, words\_not\_used | One per completed attempt |
| Flag | turn, status, reviewer, review\_reason, corrected\_reply | Status Unresolved, Acceptable or Incorrect; Incorrect needs a reason and a changed reply (US-23) |
| ApiUsage | call\_type, status, reserved\_usd, estimated\_usd, tokens | Each AI call is reserved here first; the $10 cap reads these rows |
| LessonTest | lesson, script, signature, turns | A curator test run (US-20); the signature is a SHA-256 of the lesson's settings and words |

Migrations 0001 to 0008 build this schema. Migrations 0002 to 0005 also seed the Restaurant and Passing Customs lessons and the word lists, so a new database has playable lessons.

## Interfaces

All routes are in `speako/urls.py`. Five pages serve HTML; every other route is a JSON API that returns errors as `{"error": {"code", "message"}}` with a matching status (400, 401, 403, 404, 409, 413, 422, 429 or 502). After sign-in, a reviewer lands on `/review/`, a curator on `/curator/` and a learner on `/map/`.

| Method | Route | Who | Purpose |
| --- | --- | --- | --- |
| GET | `/`, `/map/` | Learner | Sign-in and practice page; learning map |
| GET | `/review/` | Reviewer | Flagged replies to review |
| GET | `/curator/`, `/curator/analytics/` | Curator | Lesson editor and test panel; analytics page |
| POST | `/api/auth/login/`, `/api/auth/logout/`, `/api/auth/register/` | Anyone | Sign in and out; register creates a Learner only |
| GET | `/api/lessons/`, `/api/lessons/<id>/` | Learner | Published lessons with this learner's map status |
| GET | `/api/status/`, `/api/metrics/` | Anyone | Service readiness and API usage against the budget |
| POST | `/api/start/` | Learner | Start an attempt and get the opening line; an older In progress attempt becomes Exited |
| POST | `/api/transcribe/` | Learner | Send a recorded clip; get the pending transcript |
| POST | `/api/discard/` | Learner | Drop the pending transcript and record again |
| POST | `/api/reply/` | Learner | Confirm the transcript; get the checked reply and correction |
| POST | `/api/lesson-help/` | Learner | Hint or Translate (US-17); adds no turn |
| POST | `/api/exit/` | Learner | Leave the lesson; the attempt becomes Exited |
| GET | `/api/attempts/<uuid>/summary/` | Learner (owner) | End-of-lesson summary and retake comparison |
| POST | `/api/flag/submit/` | Learner | Flag a saved AI reply (US-06) |
| GET | `/api/flag/list/` | Reviewer | Flags to review (US-13) |
| POST | `/api/flag/review/` | Reviewer | Mark Acceptable, or Incorrect with a reason and fixed reply (US-23) |
| GET, POST | `/api/curator/lessons/` | Curator | List lessons; create a draft (US-19) |
| GET, PATCH | `/api/curator/lessons/<id>/` | Curator | GET lists the reviewer corrections for this lesson (US-23); PATCH edits a draft, including its opening line (US-24) |
| GET, POST | `/api/curator/lessons/<id>/test/` | Curator | Read the last test report; run a test of up to six lines (US-20) |
| POST | `/api/curator/lessons/<id>/test/review/` | Curator | Mark an off-topic test turn Pass or Fail |
| POST | `/api/curator/lessons/<id>/publish/` | Curator | Publish, blocked while the last test has problems |
| GET | `/api/curator/analytics/?threshold=&sort=` | Curator | Completion and drop-off per lesson; threshold 1 to 100, sort `map` or `drop_off` (US-03) |

## Design decisions

Each choice below traded a feature or a cost for a simpler app that five people could build, test and deploy together.

| Decision | Why | Cost |
| --- | --- | --- |
| One request per turn: record, confirm, then reply | A misheard word is fixed before it counts, and the AI reply runs only after the learner confirms | Not hands-free; the learner cannot cut the partner off mid-sentence |
| Only lesson words plus a shared beginner list, with one rewrite | Keeps the partner at the learner's level | If the rewrite misses too, the turn does not move on |
| One Django app with templates and plain JavaScript, not React | One codebase and one deploy for five people | Page updates are written by hand in plain JavaScript |
| SQLite, not PostgreSQL | No database server to run or pay for | One writer at a time; Render's free plan wipes it on restart |
| Whisper on Groq and Claude Haiku, not Gemini | Gemini gave 503 errors and 10 to 25 s turns; a lesson of Haiku replies costs about $0.001 | Two API keys, and no local speech backup on Render (512 MB of memory) |
| The browser's own voice reads replies, and Repeat slower plays at 0.75 speed | No extra API call or cost per replay | The voice depends on the learner's browser and system |
| Lesson test capped at six lines | Each line is one AI call in a single request, and the server stops at 60 s | A long lesson only gets its first six turns tested |
| Analytics computed from existing attempts | No new table or migration for US-03 | Rates are worked out on each page load |
| A $10 usage guard | The hard cost ceiling asked for in the idea review | Claude calls stop at the cap, with no paid fallback |

## Testing

The release has 237 Django tests in 22 files and 14 frontend test files, and all of them pass. No test calls a real AI service: the tests fake the speech and reply calls and blank every API key, so a full run costs $0 and needs no `.env`.

```bash
.venv/bin/python manage.py test practice
for f in practice/tests_*.cjs; do node "$f"; done
```

On Windows, use `.\.venv\Scripts\python.exe manage.py test practice` and `Get-ChildItem practice\tests_*.cjs | ForEach-Object { node $_.FullName }`. The frontend tests need Node.js 18 or newer.

GitHub Actions (`.github/workflows/ci.yml`) runs on every pull request and push to develop or main, on Python 3.12 and 3.13: `manage.py check`, `makemigrations --check`, `migrate`, the Django tests, then every frontend test file.

| Core story | Test files (in practice/) | Error or edge case covered |
| --- | --- | --- |
| US-11 Confirm the transcript, US-12 One correction | tests\_confirmation.py | Silence does not count as a turn; a wrong correction from the AI is rejected |
| US-05 Lesson words only | tests\_vocabulary.py, tests\_reply\_recovery.py | A second off-list reply stops and keeps the learner's transcript |
| US-16 Accounts and roles | tests\_confirmation.py, tests\_progress.py | Signed-out requests get 401, the wrong role gets 403, and one learner cannot open another's attempt |
| US-18 Summary | tests\_summary.py | No summary before the last turn; a failed save does not complete the lesson |
| US-06 Flag a reply, US-07 Passing Customs | tests\_sprint4\_customs\_flags.py, tests\_flag\_errors.py, tests\_flags\_page.cjs, tests\_customs\_page.cjs | Bad input returns 400 and creates no flag; a duplicate flag or a replayed review is refused |
| US-13 Reviewer page, US-23 Incorrect fixes | tests\_reviewer\_page.py, tests\_review\_correction.py, tests\_reviewer\_page.cjs | Incorrect without a reason and a fixed reply is blocked |
| US-19 Curator lessons, US-24 Opening line | tests\_curator.py, tests\_curator\_page.cjs | Outside words and an empty word list block saving |
| US-20 Lesson test | tests\_lesson\_test.py, tests\_lesson\_test\_integrity.py, tests\_lesson\_test\_panel.cjs | An edit during a test run cannot certify the changed lesson |
| US-03 Analytics | tests\_analytics.py, tests\_analytics\_page.cjs | An invalid threshold or sort is rejected |
| US-17 Hint and Translate | tests\_lesson\_help.py | A hint outside the lesson words is retried without using up the transcript |
| US-15 Retake comparison | tests\_retake\_comparison.py, tests\_retake\_comparison.cjs | A first completion shows no comparison, and each account sees only its own scores |
| US-04 Repeat slower, US-09 Microphone | tests\_repeat\_page.cjs, tests\_speech.cjs, tests\_microphone.cjs, tests\_recognition\_retry\_page.cjs, tests\_confirmation.py | A recognition failure unlocks the turn for a retry |
| US-22 Groq and Claude | tests\_groq.py, tests\_claude.py, tests\_transcriber.py, tests\_api\_retry.py, tests\_status.py | A connection failure keeps the transcript; the budget guard stops a call before it is made |

The frontend tests use simulated browser devices, so a real microphone and voice playback are checked by hand on the demo computer.

## Deployment and setup

The same code runs on Render and on a laptop. Only the settings differ: Render has no local speech backup, and its demo password is private.

### Render (live app)

`render.yaml` defines one free-plan Python web service at [speako-fnjq.onrender.com](https://speako-fnjq.onrender.com).

| Step | What runs |
| --- | --- |
| Build | `pip install -r requirements.txt`, then `collectstatic` (WhiteNoise serves the static files) |
| Start | `migrate`, then `seed_demo_users`, then `gunicorn` with 1 worker and a 60 s timeout |
| Health check | `/api/status/` |
| Settings in the file | `SPEECH_PROVIDER=groq`, `SPEECH_FALLBACK=none`, `REPLY_PROVIDER=claude`; a generated `DJANGO_SECRET_KEY` |
| Settings entered in Render only | `GROQ_API_KEY`, `ANTHROPIC_API_KEY`, `SPEAKO_DEMO_PASSWORD` |

The free plan sleeps after 15 idle minutes, and the first visit after that takes about a minute. It keeps no files after a restart, so each start rebuilds the database and the demo accounts. It has 512 MB of memory, too little for the local speech model.

### Local run

1. `bash setup.sh` (Windows: `setup.bat`) creates `.venv`, installs `requirements.txt`, copies `.env.example` to `.env`, asks once for the Claude and Groq keys and checks them, downloads the local speech model, runs `migrate` and creates the demo accounts.
2. `bash start.sh` (Windows: `start.bat`) applies any new migrations and serves the app at http://127.0.0.1:8001/.
3. Sign in as learner1, learner2, curator1 or reviewer1 with the demo password in the README.

`.env` holds the keys and is in `.gitignore`. `.env.example` lists every setting with the keys left blank. `environment.yml` is an optional Conda setup.

## Changes since the original design

The final app is simpler in stack than the project idea: one Django app replaced a separate frontend and database server, and curators now write, test and publish lessons themselves. Stories added along the way (US-21 to US-24) are in the [final product backlog](backlog.md).

| Original design | Final build | Why |
| --- | --- | --- |
| React frontend, PostgreSQL and a voice framework | One Django app with templates, plain JavaScript and SQLite; MediaRecorder and the browser's own voice | One codebase and one deploy for five people, and a confirm step before every reply |
| Gemini for speech and replies | Whisper on Groq and Claude Haiku | In Sprint 4, Gemini gave 503 errors and took 10 to 25 s per turn |
| Hosting on PythonAnywhere | Localhost, then Render | PythonAnywhere's free tier could not hold the local speech model; Vercel would keep resetting SQLite |
| Five fixed lessons | Two seeded lessons (Restaurant, Passing Customs) plus curator-written lessons | US-19, US-20 and US-24 let curators write, test and publish lessons |

Schema changes in the final sprints: Flag gained `review_reason` and `corrected_reply` (migration 0006, US-23), `LessonTest` was added (0007, US-20) and Lesson gained `opening_line` (0008, US-24).

### Still unfinished

- A lesson can be published without ever being tested. The US-20 check only blocks publishing once a test has run on that lesson.
- Learners see the reviewer's fixed reply but not the reason, which stays with reviewers and curators.
- Render forgets data on every restart and has no local speech backup.
