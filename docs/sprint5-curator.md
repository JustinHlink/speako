# US-19: curator writes and publishes a lesson

Setup is the normal one (setup.bat / setup.sh, or the README steps). It makes
curator1 along with the learner and reviewer accounts. Use your own local demo
password, never a real one in here.

Don't run seed_map_data.py before showing this. It already makes "Checking into
a Hotel" and then the curator can't save a lesson with that name (names have to
be unique, see below).

## manual checks (also the demo order)

1. sign in as curator1 on /map/ (or the home page). it goes to /curator/
   by itself. Restaurant and Passing Customs show as Published with no buttons.
2. fill scenario "Checking into a Hotel", a grammar goal, turn limit 6 and leave
   the words empty -> Save draft. Nothing is saved, the words box goes red with
   "Add at least one vocabulary word." Same thing for a turn limit of 4 or 31.
3. add words like `room, key, night, bed, booking` and save. It shows up as Draft
   with Edit and Publish.
4. sign in as learner1 in another browser / private window. The map still only
   has 2 lessons. /curator/ gives 403 for the learner.
5. back as curator1, click Publish and say OK on the popup (it warns you can't
   change it after). If that lesson is open in the form with Edit, it says to
   save or cancel the edit first instead. learner1 refreshes the map and the hotel
   lesson is there. Starting it works, the partner opens with
   "Hello! Welcome. What would you like today?".
6. two tabs on /curator/, publish the same draft in both. The second one says it
   was already published. Edit on a published lesson isn't possible either (409).

## notes

- words get split on commas, lowercased and de-duped. "check-in" turns into
  check + in, same as how replies get checked.
- scenario names have to be unique (any case) because scenarios.py and
  /api/status/ look lessons up by title.
- new lessons use the generic partner. the opening line can be set per lesson
  now (US-24, see below), if it's empty it's the generic one.
- published lessons are read only (ST-05). no delete/archive.
- the API is K01-K04 from the sprint 2 design:
  `POST/GET /api/curator/lessons/`, `PATCH /api/curator/lessons/<id>/`,
  `POST /api/curator/lessons/<id>/publish/`. Curator only, learner and reviewer
  get 403, signed out 401.

## US-24: opening line per lesson

The curator form has an "Opening line" box now. It's what the partner says first
when a learner starts the lesson. It's optional, empty means
"Hello! Welcome. What would you like today?" like before.

- max 200 characters, newlines and extra spaces get squashed into one line
- same word rule as the replies: only the lesson's words + the shared beginner
  list. Save and Publish both say which words are missing. This matters because
  /api/start/ refuses a lesson whose opening has outside words, so without the
  check a published lesson could be impossible to start.
- it's stored on Lesson.opening_line (migration 0008, after US-20's 0007).
  scenarios.details() hands it out, so the AI reply, Hint/Translate, the attempt
  and the US-20 test run all use the same line. Restaurant and Passing Customs
  keep their own openings.
- the line is part of the US-20 test signature, so changing it means the draft
  has to be tested again before publish (if it was tested before)

manual check: make a draft with words `room, key, night` and the line
"Hello! Is your suitcase heavy?" -> Save says suitcase and heavy aren't in the
lists. Change it to "Hello! Do you have a room for the night?", save, publish,
then start it as learner1. The partner opens with that line.

## tests

- `python manage.py test` (21 US-19 tests + 8 US-24 tests in practice/tests_curator.py,
  and the opening line one in tests_lesson_test.py)
- node practice/tests_curator_page.cjs, plus the curator redirect case in
  tests_learning_map_page.cjs
