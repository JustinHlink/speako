from unittest.mock import patch

from django.test import TestCase

from .models import Lesson, LessonWord, LessonTest, User


class LessonTestIntegrityTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user(username='test-curator', role='Curator'))
        self.lesson = Lesson.objects.create(scenario='Ordering drinks', grammar_goal='Polite requests',
                                            turn_limit=5, status='Draft')
        LessonWord.objects.create(lesson=self.lesson, word='water')
        self.test_url = f'/api/curator/lessons/{self.lesson.pk}/test/'
        self.publish_url = f'/api/curator/lessons/{self.lesson.pk}/publish/'

    def post(self, url, data):
        return self.client.post(url, data, content_type='application/json')

    @patch('practice.providers.reply')
    def test_edit_during_run_cannot_certify_new_configuration(self, reply):
        def change_then_reply(*args):
            Lesson.objects.filter(pk=self.lesson.pk).update(scenario='Airport check-in')
            return {'reply': 'Water, please.', 'off_topic': False}

        reply.side_effect = change_then_reply
        response = self.post(self.test_url, {'script': 'Water, please.'})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['error']['code'], 'TEST_STALE')
        self.assertFalse(LessonTest.objects.filter(lesson=self.lesson).exists())

    @patch('practice.providers.reply', return_value={'reply': 'Water, please.', 'off_topic': False})
    def test_changed_turn_limit_requires_a_new_test_before_publishing(self, reply):
        self.assertEqual(self.post(self.test_url, {'script': 'Water, please.'}).status_code, 201)
        Lesson.objects.filter(pk=self.lesson.pk).update(turn_limit=6)
        response = self.post(self.publish_url, {})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['error']['code'], 'TEST_REQUIRED')
        self.assertEqual(self.post(self.test_url, {'script': 'Water, please.'}).status_code, 201)
        self.assertEqual(self.post(self.publish_url, {}).status_code, 200)

    @patch('practice.providers.reply', return_value={'reply': 'Water, please.', 'off_topic': True})
    def test_an_old_report_cannot_submit_a_review_to_a_new_test(self, reply):
        payload = {'script': 'Football'}
        old = self.post(self.test_url, payload).json()['test']['id']
        latest = self.post(self.test_url, payload).json()['test']['id']
        url = self.test_url + 'review/'
        response = self.post(url, {'test_id': old, 'turn': 1, 'result': 'Pass'})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(LessonTest.objects.get(pk=latest).turns[0]['review'], '')
        self.assertEqual(self.post(url, {'test_id': latest, 'turn': 1, 'result': 'Pass'}).status_code, 200)
