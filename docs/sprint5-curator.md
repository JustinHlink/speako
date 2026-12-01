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
- new lessons use the generic partner + opening line, there's no opening field
  per lesson yet.
- published lessons are read only (ST-05). no delete/archive.
- the API is K01-K04 from the sprint 2 design:
  `POST/GET /api/curator/lessons/`, `PATCH /api/curator/lessons/<id>/`,
  `POST /api/curator/lessons/<id>/publish/`. Curator only, learner and reviewer
  get 403, signed out 401.

## tests

- `python manage.py test` (190 now, 21 of them in practice/tests_curator.py)
- node practice/tests_curator_page.cjs, plus the curator redirect case in
  tests_learning_map_page.cjs
