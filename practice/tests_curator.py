from django.test import TestCase, Client
from . import scenarios
from .models import User, Lesson, LessonAttempt, LessonWord

# US-19 tests. curator page + K01-K04 from the sprint 2 interface table

HOTEL = {'scenario': 'Checking into a Hotel', 'grammar_goal': "Use 'I have a ...' to talk about your booking",
         'target_words': 'room, key, night', 'turn_limit': 6}


class CuratorApiTests(TestCase):
    def setUp(self):
        self.curator = User.objects.create_user(username='cur', role='Curator')
        self.learner = User.objects.create_user(username='lea', role='Learner')
        self.reviewer = User.objects.create_user(username='rev', role='Reviewer')

    def save(self, **changes):
        return self.client.post('/api/curator/lessons/', {**HOTEL, **changes}, content_type='application/json')

    def test_curator_saves_draft(self):
        self.client.force_login(self.curator)
        res = self.save()
        self.assertEqual(res.status_code, 201)
        lesson = res.json()['lesson']
        self.assertEqual(lesson['status'], 'Draft')
        self.assertEqual(lesson['target_words'], ['room', 'key', 'night'])
        self.assertEqual(lesson['turn_limit'], 6)
        self.assertEqual(Lesson.objects.get(pk=lesson['id']).status, 'Draft')

    def test_draft_not_on_learner_map(self):
        self.client.force_login(self.curator)
        lesson_id = self.save().json()['lesson']['id']
        self.client.force_login(self.learner)
        names = [l['scenario'] for l in self.client.get('/api/lessons/').json()['lessons']]
        self.assertNotIn('Checking into a Hotel', names)
        self.assertEqual(self.client.get(f'/api/lessons/{lesson_id}/').status_code, 404)

    def test_empty_words_blocked(self):
        self.client.force_login(self.curator)
        before = Lesson.objects.count()
        res = self.save(target_words=' , ')
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()['error']['code'], 'INVALID_FIELDS')
        self.assertIn('target_words', res.json()['error']['fields'])
        self.assertEqual(Lesson.objects.count(), before)

    def test_turn_limit_bounds(self):
        self.client.force_login(self.curator)
        for bad in [4, 31, '10', 10.5, True, None]:
            res = self.save(turn_limit=bad)
            self.assertEqual(res.status_code, 400, bad)
            self.assertIn('turn_limit', res.json()['error']['fields'])
        self.assertEqual(self.save(scenario='Five turns', turn_limit=5).status_code, 201)
        self.assertEqual(self.save(scenario='Thirty turns', turn_limit=30).status_code, 201)

    def test_missing_scenario_and_goal(self):
        self.client.force_login(self.curator)
        res = self.save(scenario='  ', grammar_goal='')
        self.assertEqual(res.status_code, 400)
        fields = res.json()['error']['fields']
        self.assertIn('scenario', fields)
        self.assertIn('grammar_goal', fields)

    def test_words_normalized(self):
        self.client.force_login(self.curator)
        res = self.save(target_words='Room, KEY ,room, check-in')
        self.assertEqual(res.json()['lesson']['target_words'], ['room', 'key', 'check', 'in'])
        # a list works too
        res = self.save(scenario='List words', target_words=['Bed', 'bag'])
        self.assertEqual(res.json()['lesson']['target_words'], ['bed', 'bag'])

    def test_duplicate_scenario_blocked(self):
        # passing customs is already there from the migrations
        self.client.force_login(self.curator)
        res = self.save(scenario='passing customs')
        self.assertEqual(res.status_code, 400)
        self.assertIn('scenario', res.json()['error']['fields'])

    def test_list_shows_drafts_and_published(self):
        self.client.force_login(self.curator)
        draft_id = self.save().json()['lesson']['id']
        lessons = self.client.get('/api/curator/lessons/').json()['lessons']
        statuses = {l['id']: l['status'] for l in lessons}
        self.assertEqual(statuses[draft_id], 'Draft')
        self.assertIn('Published', statuses.values())
        ids = [l['id'] for l in lessons]
        self.assertEqual(ids, sorted(ids))

    def test_roles(self):
        self.assertEqual(self.client.get('/api/curator/lessons/').status_code, 401)
        self.assertEqual(self.save().status_code, 401)
        for user in [self.learner, self.reviewer]:
            self.client.force_login(user)
            self.assertEqual(self.client.get('/api/curator/lessons/').status_code, 403)
            self.assertEqual(self.save().status_code, 403)
        self.assertFalse(Lesson.objects.filter(scenario='Checking into a Hotel').exists())


class CuratorPublishTests(TestCase):
    def setUp(self):
        self.curator = User.objects.create_user(username='cur', role='Curator')
        self.learner = User.objects.create_user(username='lea', role='Learner')
        self.reviewer = User.objects.create_user(username='rev', role='Reviewer')
        self.client.force_login(self.curator)
        self.lesson_id = self.client.post('/api/curator/lessons/', HOTEL, content_type='application/json').json()['lesson']['id']

    def patch(self, **changes):
        return self.client.patch(f'/api/curator/lessons/{self.lesson_id}/', {**HOTEL, **changes},
                                 content_type='application/json')

    def publish(self, lesson_id=None):
        return self.client.post(f'/api/curator/lessons/{lesson_id or self.lesson_id}/publish/')

    def test_patch_updates_draft(self):
        res = self.patch(target_words='bed, bag', turn_limit=8)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['lesson']['target_words'], ['bed', 'bag'])
        self.assertEqual(res.json()['lesson']['turn_limit'], 8)
        lesson = Lesson.objects.get(pk=self.lesson_id)
        self.assertEqual(sorted(lesson.words.values_list('word', flat=True)), ['bag', 'bed'])
        # keeping the same scenario name is not a duplicate of itself
        self.assertEqual(lesson.scenario, 'Checking into a Hotel')

    def test_patch_bad_fields(self):
        res = self.patch(target_words='')
        self.assertEqual(res.status_code, 400)
        self.assertIn('target_words', res.json()['error']['fields'])
        self.assertEqual(Lesson.objects.get(pk=self.lesson_id).words.count(), 3)

    def test_patch_published_conflict(self):
        self.publish()
        res = self.patch(target_words='bed')
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.json()['error']['code'], 'PUBLISHED')
        self.assertEqual(Lesson.objects.get(pk=self.lesson_id).words.count(), 3)

    def test_patch_loses_race_with_publish(self):
        # other tab publishes after the PATCH read the lesson but before it writes
        from unittest import mock
        from . import curator
        real_clean = curator.clean_lesson

        def publish_meanwhile(*args, **kwargs):
            Lesson.objects.filter(pk=self.lesson_id).update(status='Published')
            return real_clean(*args, **kwargs)

        with mock.patch.object(curator, 'clean_lesson', side_effect=publish_meanwhile):
            res = self.patch(target_words='bed', turn_limit=9)
        self.assertEqual(res.status_code, 409)
        lesson = Lesson.objects.get(pk=self.lesson_id)
        self.assertEqual(lesson.turn_limit, 6)
        self.assertEqual(sorted(lesson.words.values_list('word', flat=True)), ['key', 'night', 'room'])

    def test_publish_shows_on_map(self):
        res = self.publish()
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['lesson']['status'], 'Published')
        self.client.force_login(self.learner)
        names = [l['scenario'] for l in self.client.get('/api/lessons/').json()['lessons']]
        self.assertIn('Checking into a Hotel', names)

    def test_learner_can_start_published_curator_lesson(self):
        self.publish()
        self.client.force_login(self.learner)
        res = self.client.post('/api/start/', {'lesson_id': self.lesson_id}, content_type='application/json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['attempt']['opening'], 'Hello! Welcome. What would you like today?')

    def test_publish_twice_conflict(self):
        self.assertEqual(self.publish().status_code, 200)
        res = self.publish()
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.json()['error']['code'], 'ALREADY_PUBLISHED')

    def test_publish_revalidates(self):
        empty = Lesson.objects.create(scenario='No words yet', grammar_goal='Greetings', turn_limit=5)
        res = self.publish(empty.id)
        self.assertEqual(res.status_code, 400)
        self.assertIn('target_words', res.json()['error']['fields'])
        empty.refresh_from_db()
        self.assertEqual(empty.status, 'Draft')

    def test_unknown_id_404(self):
        self.assertEqual(self.client.patch('/api/curator/lessons/99999/', HOTEL, content_type='application/json').status_code, 404)
        self.assertEqual(self.publish(99999).status_code, 404)

    def test_roles_detail(self):
        for user in [self.learner, self.reviewer]:
            self.client.force_login(user)
            self.assertEqual(self.patch().status_code, 403)
            self.assertEqual(self.publish().status_code, 403)
        self.client.logout()
        self.assertEqual(self.patch().status_code, 401)
        self.assertEqual(self.publish().status_code, 401)
        self.assertEqual(Lesson.objects.get(pk=self.lesson_id).status, 'Draft')

    def test_csrf_required(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.curator)
        self.assertEqual(client.post(f'/api/curator/lessons/{self.lesson_id}/publish/').status_code, 403)
        self.assertEqual(client.post('/api/curator/lessons/', HOTEL, content_type='application/json').status_code, 403)
        self.assertEqual(Lesson.objects.get(pk=self.lesson_id).status, 'Draft')


class CuratorPageTests(TestCase):
    def test_page_roles(self):
        self.assertEqual(self.client.get('/curator/').status_code, 401)
        for role in ['Learner', 'Reviewer']:
            self.client.force_login(User.objects.create_user(username='no-' + role, role=role))
            self.assertEqual(self.client.get('/curator/').status_code, 403)
        self.client.force_login(User.objects.create_user(username='cur', role='Curator'))
        page = self.client.get('/curator/')
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'curator.js')
        self.assertIn('csrftoken', page.cookies)
        # the hint should say how words get cleaned up (London's review on #24)
        self.assertContains(page, 'Hyphenated words are split into separate words')
        self.assertContains(page, 'numbers are left out')
        self.assertContains(page, 'id="opening_line"')


# US-24, the curator writes the partner's first line
HOTEL_OPENING = 'Hello! Do you have a room for the night?'


class CuratorOpeningLineTests(TestCase):
    def setUp(self):
        self.curator = User.objects.create_user(username='cur', role='Curator')
        self.learner = User.objects.create_user(username='lea', role='Learner')
        self.client.force_login(self.curator)

    def save(self, **changes):
        return self.client.post('/api/curator/lessons/', {**HOTEL, **changes}, content_type='application/json')

    def start_as_learner(self, lesson_id):
        self.assertEqual(self.client.post(f'/api/curator/lessons/{lesson_id}/publish/').status_code, 200)
        self.client.force_login(self.learner)
        return self.client.post('/api/start/', {'lesson_id': lesson_id}, content_type='application/json')

    def test_saves_and_lists_opening_line(self):
        res = self.save(opening_line='  Hello!   Do you have\n a room for the night?  ')
        self.assertEqual(res.status_code, 201)
        # extra spaces and the newline get squashed
        self.assertEqual(res.json()['lesson']['opening_line'], HOTEL_OPENING)
        listed = self.client.get('/api/curator/lessons/').json()['lessons']
        self.assertEqual([l['opening_line'] for l in listed if l['scenario'] == HOTEL['scenario']], [HOTEL_OPENING])

    def test_learner_gets_the_curator_opening(self):
        lesson_id = self.save(opening_line=HOTEL_OPENING).json()['lesson']['id']
        res = self.start_as_learner(lesson_id)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['attempt']['opening'], HOTEL_OPENING)
        attempt = LessonAttempt.objects.get(learner=self.learner, status='In progress')
        self.assertEqual(attempt.opening_line, HOTEL_OPENING)
        # the AI reply and the help buttons read the opening from here too
        self.assertEqual(scenarios.details(Lesson.objects.get(pk=lesson_id))['opening'], HOTEL_OPENING)

    def test_empty_opening_uses_default(self):
        res = self.save()  # no opening_line at all
        self.assertEqual(res.json()['lesson']['opening_line'], '')
        lesson_id = res.json()['lesson']['id']
        self.assertEqual(self.save(scenario='Blank line', opening_line='   ').json()['lesson']['opening_line'], '')
        self.assertEqual(self.start_as_learner(lesson_id).json()['attempt']['opening'], scenarios.DEFAULT_OPENING)

    def test_outside_words_blocked(self):
        before = Lesson.objects.count()
        res = self.save(opening_line='Hello! Is your suitcase heavy?')
        self.assertEqual(res.status_code, 400)
        message = res.json()['error']['fields']['opening_line']
        self.assertIn('suitcase', message)
        self.assertNotIn('heavy', message)
        self.assertNotIn('hello', message)  # shared beginner word, so it's fine
        self.assertEqual(Lesson.objects.count(), before)
        # adding the words to the vocabulary fixes it
        res = self.save(target_words='room, key, night, suitcase, heavy', opening_line='Hello! Is your suitcase heavy?')
        self.assertEqual(res.status_code, 201)

    def test_too_long_or_no_words_blocked(self):
        res = self.save(opening_line='room ' * 50)
        self.assertEqual(res.status_code, 400)
        self.assertIn('200 characters', res.json()['error']['fields']['opening_line'])
        res = self.save(opening_line='?!')
        self.assertEqual(res.status_code, 400)
        self.assertIn('opening_line', res.json()['error']['fields'])

    def test_edit_changes_opening_and_rechecks_words(self):
        lesson_id = self.save(opening_line=HOTEL_OPENING).json()['lesson']['id']
        url = f'/api/curator/lessons/{lesson_id}/'
        res = self.client.patch(url, {**HOTEL, 'opening_line': 'Hello! Here is your key.'}, content_type='application/json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(Lesson.objects.get(pk=lesson_id).opening_line, 'Hello! Here is your key.')
        # taking "key" out of the words makes the same line fail
        res = self.client.patch(url, {**HOTEL, 'target_words': 'room, night', 'opening_line': 'Hello! Here is your key.'},
                                content_type='application/json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('key', res.json()['error']['fields']['opening_line'])
        self.assertEqual(Lesson.objects.get(pk=lesson_id).opening_line, 'Hello! Here is your key.')

    def test_publish_rechecks_opening(self):
        # a draft that got a bad line some other way still can't go on the map
        lesson = Lesson.objects.create(scenario='Old draft', grammar_goal='Greetings', turn_limit=5,
                                       opening_line='Hello! Where is the elevator?')
        LessonWord.objects.create(lesson=lesson, word='room')
        res = self.client.post(f'/api/curator/lessons/{lesson.id}/publish/')
        self.assertEqual(res.status_code, 400)
        self.assertIn('elevator', res.json()['error']['fields']['opening_line'])
        lesson.refresh_from_db()
        self.assertEqual(lesson.status, 'Draft')

    def test_fixed_lessons_keep_their_openings(self):
        restaurant = Lesson.objects.get(scenario=scenarios.RESTAURANT)
        customs = Lesson.objects.get(scenario=scenarios.CUSTOMS)
        self.assertEqual(scenarios.details(restaurant)['opening'], 'Hello! Welcome. What would you like today?')
        self.assertEqual(scenarios.details(customs)['opening'], 'Hello! Can I see your passport, please?')
        # the curator list shows the line learners hear, not "default"
        listed = {l['scenario']: l for l in self.client.get('/api/curator/lessons/').json()['lessons']}
        self.assertEqual(listed[scenarios.CUSTOMS]['opening'], 'Hello! Can I see your passport, please?')
        self.assertEqual(listed[scenarios.CUSTOMS]['opening_line'], '')
