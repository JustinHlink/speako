from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from .models import Lesson, LessonAttempt, LessonSummary, User
from .views import attempt_snapshot


class RetakeComparisonTests(TestCase):
    def setUp(self):
        self.learner = User.objects.create_user(username='retake-learner')
        self.other = User.objects.create_user(username='retake-other')
        self.lesson, self.other_lesson = Lesson.objects.order_by('pk')[:2]
        self.base = timezone.now()
        self.client.force_login(self.learner)

    def complete(self, offset, used, unused, *, learner=None, lesson=None):
        attempt = LessonAttempt.objects.create(
            learner=learner or self.learner, lesson=lesson or self.lesson,
            status='Completed', ended_at=self.base + timedelta(minutes=offset),
        )
        LessonSummary.objects.create(attempt=attempt, words_used=used, words_not_used=unused)
        return attempt

    def test_first_completion_and_accounts_are_isolated(self):
        self.complete(0, ['water'], [], learner=self.other)
        self.complete(1, ['tea'], [], lesson=self.other_lesson)
        first = self.complete(2, ['water'], ['tea'])
        self.assertNotIn('comparison', attempt_snapshot(first)['summary'])
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(f'/api/attempts/{first.pk}/summary/').status_code, 404)

    def test_reopened_summary_uses_previous_completed_same_lesson(self):
        previous = self.complete(0, ['water'], ['tea', 'soup'])
        LessonAttempt.objects.create(learner=self.learner, lesson=self.lesson, status='Exited')
        current = self.complete(2, ['water', 'tea'], ['soup'])
        self.complete(3, ['water', 'tea', 'soup'], [])
        url = f'/api/attempts/{current.pk}/summary/'
        summary = self.client.get(url).json()['summary']
        self.assertEqual(summary['comparison'], {
            'previous': {'used': 1, 'total': 3, 'percent': 33},
            'current': {'used': 2, 'total': 3, 'percent': 67},
        })
        self.assertEqual(attempt_snapshot(current)['summary']['comparison'], summary['comparison'])
        self.assertNotIn('comparison', attempt_snapshot(previous)['summary'])
