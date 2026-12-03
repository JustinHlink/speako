from django.test import TestCase
from django.utils import timezone

from .models import Lesson, LessonAttempt, User


class LessonAnalyticsTests(TestCase):
    def setUp(self):
        self.curator = User.objects.create_user(username='analytics-curator', role='Curator')
        self.hard = Lesson.objects.create(scenario='Buying Coffee', grammar_goal='Polite requests',
                                          turn_limit=5, status='Published')
        self.easy = Lesson.objects.create(scenario='Asking for Directions', grammar_goal='Where is ...?',
                                          turn_limit=5, status='Published')
        self.draft = Lesson.objects.create(scenario='Draft Lesson', grammar_goal='Draft only',
                                           turn_limit=5, status='Draft')
        self.attempts('analytics-1', self.hard, 'Completed')
        self.attempts('analytics-2', self.hard, 'Exited')
        self.attempts('analytics-3', self.hard, 'Exited', 'Completed')
        self.attempts('analytics-4', self.hard, 'In progress')
        self.attempts('analytics-6', self.hard, 'Exited')
        self.attempts('analytics-1', self.easy, 'Completed')
        self.attempts('analytics-5', self.easy, 'Completed')
        self.client.force_login(self.curator)

    def attempts(self, username, lesson, *statuses):
        learner, _ = User.objects.get_or_create(username=username)
        for status in statuses:
            LessonAttempt.objects.create(learner=learner, lesson=lesson, status=status, opening_line='Hello!',
                                         ended_at=None if status == 'In progress' else timezone.now())

    def get(self, **params):
        return self.client.get('/api/curator/analytics/', params)

    def row(self, response, lesson):
        return next(r for r in response.json()['lessons'] if r['id'] == lesson.id)

    def test_each_learner_counts_once(self):
        row = self.row(self.get(), self.hard)
        self.assertEqual((row['learners_started'], row['learners_completed'], row['learners_dropped'],
                          row['learners_in_progress']), (5, 2, 2, 1))
        self.assertEqual((row['completion_rate'], row['drop_off_rate']), (50, 50))

    def test_difficult_when_completion_is_below_threshold(self):
        response = self.get(threshold=60)
        self.assertTrue(self.row(response, self.hard)['difficult'])
        self.assertFalse(self.row(response, self.easy)['difficult'])
        self.assertFalse(self.row(self.get(threshold=50), self.hard)['difficult'])

    def test_default_threshold_is_60(self):
        response = self.get()
        self.assertEqual(response.json()['threshold'], 60)
        self.assertTrue(self.row(response, self.hard)['difficult'])

    def test_sort_by_drop_off_puts_highest_first_and_unplayed_last(self):
        lessons = self.get(sort='drop_off').json()['lessons']
        self.assertEqual([r['id'] for r in lessons[:2]], [self.hard.id, self.easy.id])
        self.assertTrue(all(r['learners_started'] == 0 for r in lessons[2:]))

    def test_lesson_without_attempts_has_no_rates_and_is_not_difficult(self):
        unplayed = Lesson.objects.create(scenario='Checking In', grammar_goal='I have a ...',
                                         turn_limit=5, status='Published')
        row = self.row(self.get(), unplayed)
        self.assertEqual((row['learners_started'], row['completion_rate'], row['drop_off_rate']), (0, None, None))
        self.assertFalse(row['difficult'])

    def test_learners_still_in_their_first_try_are_left_out_of_the_rates(self):
        waiting = Lesson.objects.create(scenario='Checking Out', grammar_goal='Can I ...?',
                                        turn_limit=5, status='Published')
        self.attempts('analytics-7', waiting, 'In progress')
        row = self.row(self.get(), waiting)
        self.assertEqual((row['learners_started'], row['learners_in_progress']), (1, 1))
        self.assertEqual((row['completion_rate'], row['drop_off_rate']), (None, None))
        self.assertFalse(row['difficult'])

    def test_drafts_are_left_out(self):
        ids = [r['id'] for r in self.get().json()['lessons']]
        self.assertNotIn(self.draft.id, ids)
        self.assertIn(self.hard.id, ids)

    def test_invalid_threshold_or_sort_is_rejected(self):
        for value in ['0', '101', 'abc', '6.5', '']:
            with self.subTest(threshold=value):
                response = self.get(threshold=value)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()['error']['code'], 'INVALID_INPUT')
        self.assertEqual(self.get(sort='name').status_code, 400)

    def test_only_curators_can_open_analytics(self):
        reviewer = User.objects.create_user(username='analytics-reviewer', role='Reviewer')
        learner = User.objects.get(username='analytics-1')
        for user in (learner, reviewer):
            self.client.force_login(user)
            self.assertEqual(self.get().status_code, 403)
            self.assertEqual(self.client.get('/curator/analytics/').status_code, 403)
        self.client.logout()
        self.assertEqual(self.get().status_code, 401)
        self.assertEqual(self.client.get('/curator/analytics/').status_code, 401)

    def test_page_loads_for_curator_and_curator_page_links_to_it(self):
        page = self.client.get('/curator/analytics/')
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'analytics.js')
        self.assertContains(self.client.get('/curator/'), 'href="/curator/analytics/"')