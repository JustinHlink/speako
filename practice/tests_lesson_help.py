from unittest.mock import patch

from django.test import TestCase

from .models import Lesson, LessonAttempt, Turn, User
from .providers import ProviderError


class LessonHelpTests(TestCase):
    def setUp(self):
        self.learner = User.objects.create_user(username='help-learner')
        self.client.force_login(self.learner)
        self.attempt = LessonAttempt.objects.create(
            learner=self.learner, lesson=Lesson.objects.get(scenario='Ordering at a Restaurant'),
            opening_line='Would you like water?', pending_id='help-pending', pending_transcript='Yes.',
        )

    def ask(self, action='hint', turn_number=0, **fields):
        return self.client.post('/api/lesson-help/', {
            'attempt_id': str(self.attempt.pk), 'action': action, 'turn_number': turn_number, **fields,
        }, content_type='application/json')

    @patch('practice.providers.lesson_help')
    def test_hint_retries_outside_vocabulary_without_consuming_pending_transcript(self, generate):
        generate.side_effect = [{'text': 'Magnificent.'}, {'text': 'Water, please.'}]
        response = self.ask()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['text'], 'Water, please.')
        self.assertEqual(generate.call_count, 2)
        self.attempt.refresh_from_db()
        self.assertEqual(self.attempt.pending_id, 'help-pending')
        self.assertFalse(self.attempt.turns.exists())

    @patch('practice.providers.lesson_help')
    def test_translate_uses_latest_reply_without_advancing(self, generate):
        Turn.objects.create(attempt=self.attempt, turn_number=1, pending_id='confirmed',
                            learner_text='Water.', ai_reply='Here is your water.')
        generate.return_value = {'text': 'Aquí está tu agua.'}
        self.assertEqual(self.ask('translate', language='Spanish').status_code, 409)
        response = self.ask('translate', turn_number=1, language='Spanish')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['text'], 'Aquí está tu agua.')
        self.assertEqual(generate.call_args.args[1], [{'text': 'Here is your water.'}])
        self.assertEqual(self.attempt.turns.count(), 1)

    @patch('practice.providers.lesson_help')
    def test_requires_opening_and_attempt_owner(self, generate):
        self.attempt.opening_line = ''
        self.attempt.save(update_fields=['opening_line'])
        self.assertEqual(self.ask().status_code, 409)
        self.client.force_login(User.objects.create_user(username='other-learner'))
        self.assertEqual(self.ask().status_code, 404)
        generate.assert_not_called()

    @patch('practice.providers.lesson_help')
    def test_rejects_invalid_translation_language_and_uses_fallback_for_out_of_scope_hint(self, generate):
        self.assertEqual(self.ask('translate', language='Unknown').status_code, 400)
        generate.return_value = {'text': 'Magnificent.'}
        response = self.ask()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['text'], 'Could you say that again, please?')
        self.assertEqual(generate.call_count, 2)
        self.attempt.refresh_from_db()
        self.assertEqual(self.attempt.pending_id, 'help-pending')
        self.assertFalse(self.attempt.turns.exists())

    @patch('practice.providers.lesson_help')
    def test_accepts_quoted_hint_with_new_everyday_words_on_first_try(self, generate):
        generate.return_value = {'text': '“Can I change my order, please?”'}
        response = self.ask()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['text'], 'Can I change my order, please?')
        generate.assert_called_once()

    @patch('practice.providers.lesson_help', side_effect=ProviderError('Service unavailable.'))
    def test_provider_failure_has_a_local_hint_but_translation_can_be_retried(self, generate):
        self.assertEqual(self.ask().json()['text'], 'Could you say that again, please?')
        response = self.ask('translate', language='French')
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()['error']['code'], 'PROVIDER_ERROR')
