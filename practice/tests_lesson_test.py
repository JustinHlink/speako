from unittest.mock import patch

from django.test import TestCase

from . import providers
from .models import Lesson, LessonTest, LessonWord, User


def reply(text, off_topic=False):
    return {'reply': text, 'correction_explanation': '', 'corrected_example': '', 'off_topic': off_topic}


class LessonTestRunTests(TestCase):
    def setUp(self):
        self.curator = User.objects.create_user(username='test-curator', role='Curator')
        self.client.force_login(self.curator)
        self.lesson = Lesson.objects.create(scenario='Buying Coffee', grammar_goal='Polite requests',
                                            turn_limit=5, status='Draft')
        for word in ('coffee', 'tea', 'milk', 'cup'):
            LessonWord.objects.create(lesson=self.lesson, word=word)

    def url(self, path=''):
        return f'/api/curator/lessons/{self.lesson.id}/test/{path}'

    def run_test(self, script='I want a coffee.\nMilk, please.'):
        return self.client.post(self.url(), {'script': script}, content_type='application/json')

    def publish(self):
        return self.client.post(f'/api/curator/lessons/{self.lesson.id}/publish/', content_type='application/json')

    def review(self, turn, result):
        return self.client.post(self.url('review/'), {'turn': turn, 'result': result}, content_type='application/json')

    @patch('practice.providers.reply')
    def test_run_shows_every_reply_and_lists_outside_words_by_turn(self, generate):
        generate.side_effect = [reply('Here is your coffee.'), reply('Here is your espresso with milk.')]
        response = self.run_test()
        self.assertEqual(response.status_code, 201)
        test = response.json()['test']
        self.assertEqual([t['learner'] for t in test['turns']], ['I want a coffee.', 'Milk, please.'])
        self.assertEqual([t['reply'] for t in test['turns']], ['Here is your coffee.', 'Here is your espresso with milk.'])
        self.assertEqual(test['outside_words'], [{'turn': 2, 'word': 'espresso'}])
        self.assertEqual(generate.call_count, 2)
        self.assertIn('Milk, please.', generate.call_args_list[1].args[0][0]['text'])
        self.assertIn('Here is your coffee.', generate.call_args_list[1].args[0][0]['text'])

    @patch('practice.providers.reply', return_value=reply('Here is your espresso.'))
    def test_outside_words_block_publishing(self, _):
        self.run_test('I want a coffee.')
        response = self.publish()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['error']['code'], 'TEST_REQUIRED')
        self.assertIn('outside the lesson lists', response.json()['error']['message'])
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.status, 'Draft')

    @patch('practice.providers.reply')
    def test_off_topic_turn_must_be_marked_before_publishing(self, generate):
        generate.side_effect = [reply('Here is your coffee.'), reply('Do you want tea?', off_topic=True)]
        test = self.run_test('I want a coffee.\nDo you like football?').json()['test']
        self.assertEqual([t['off_topic'] for t in test['turns']], [False, True])
        self.assertIn('Mark each off-topic turn', self.publish().json()['error']['message'])
        self.assertEqual(self.review(2, 'Pass').status_code, 200)
        self.assertEqual(self.publish().status_code, 200)

    @patch('practice.providers.reply')
    def test_failed_off_topic_turn_blocks_publishing(self, generate):
        generate.side_effect = [reply('Do you want tea?', off_topic=True)]
        self.run_test('Do you like football?')
        self.review(1, 'Fail')
        response = self.publish()
        self.assertEqual(response.status_code, 409)
        self.assertIn('marked fail', response.json()['error']['message'])

    @patch('practice.providers.reply', return_value=reply('Here is your coffee.'))
    def test_changing_the_words_after_a_passing_test_asks_for_a_new_test(self, _):
        self.assertIsNone(self.run_test('I want a coffee.').json()['test']['problem'])
        edit = {'scenario': 'Buying Coffee', 'grammar_goal': 'Polite requests', 'turn_limit': 5,
                'target_words': 'coffee, tea, milk, cup, sugar'}
        self.assertEqual(self.client.patch(f'/api/curator/lessons/{self.lesson.id}/', edit,
                                           content_type='application/json').status_code, 200)
        response = self.publish()
        self.assertEqual(response.status_code, 409)
        self.assertIn('Run the test again', response.json()['error']['message'])
        self.assertFalse(self.client.get(self.url()).json()['test']['current'])
        self.run_test('I want a coffee.')
        self.assertEqual(self.publish().status_code, 200)

    @patch('practice.providers.reply', return_value=reply('Here is your coffee.'))
    def test_changing_the_opening_line_asks_for_a_new_test(self, generate):
        # US-24, the test run uses the opening line so changing it makes the old test stale
        self.run_test('I want a coffee.')
        edit = {'scenario': 'Buying Coffee', 'grammar_goal': 'Polite requests', 'turn_limit': 5,
                'target_words': 'coffee, tea, milk, cup', 'opening_line': 'Hello! Do you have a cup?'}
        self.assertEqual(self.client.patch(f'/api/curator/lessons/{self.lesson.id}/', edit,
                                           content_type='application/json').status_code, 200)
        self.assertFalse(self.client.get(self.url()).json()['test']['current'])
        self.assertEqual(self.publish().status_code, 409)
        self.run_test('I want a coffee.')
        self.assertIn('Hello! Do you have a cup?', generate.call_args.args[0][0]['text'])
        self.assertEqual(self.publish().status_code, 200)

    def test_publishing_without_a_test_still_works(self):
        self.assertEqual(self.publish().status_code, 200)

    @patch('practice.providers.reply')
    def test_script_must_fit_the_turn_limit(self, generate):
        for script in ['', '   \n  ', 'one\ntwo\nthree\nfour\nfive\nsix', 'x' * 201, 5]:
            with self.subTest(script=script):
                response = self.run_test(script)
                self.assertEqual(response.status_code, 400)
                self.assertIn('script', response.json()['error']['fields'])
        generate.assert_not_called()

    @patch('practice.providers.reply', return_value=reply('Here is your coffee.'))
    def test_long_lessons_are_tested_with_at_most_six_lines(self, generate):
        self.lesson.turn_limit = 10
        self.lesson.save()
        response = self.run_test('\n'.join(['I want a coffee.'] * 7))
        self.assertEqual(response.status_code, 400)
        self.assertIn('at most 6 lines', response.json()['error']['message'])
        generate.assert_not_called()
        self.assertEqual(self.run_test('\n'.join(['I want a coffee.'] * 6)).status_code, 201)
        self.assertEqual(generate.call_count, 6)

    @patch('practice.providers.reply', side_effect=providers.ProviderError('Provider unavailable.'))
    def test_provider_failure_saves_nothing(self, _):
        self.assertEqual(self.run_test().status_code, 502)
        self.assertFalse(LessonTest.objects.exists())

    @patch('practice.providers.reply', return_value=reply('Here is your coffee.'))
    def test_only_drafts_can_be_tested(self, generate):
        self.lesson.status = 'Published'
        self.lesson.save()
        self.assertEqual(self.run_test().status_code, 409)
        generate.assert_not_called()

    @patch('practice.providers.reply', return_value=reply('Here is your coffee.'))
    def test_review_needs_an_off_topic_turn_and_pass_or_fail(self, _):
        self.assertEqual(self.review(1, 'Pass').status_code, 404)
        self.run_test('I want a coffee.')
        self.assertEqual(self.review(1, 'Pass').status_code, 400)
        self.assertEqual(self.review(True, 'Pass').status_code, 400)
        self.assertEqual(self.review(1, 'Maybe').status_code, 400)

    def test_only_curators_can_test(self):
        learner = User.objects.create_user(username='test-learner')
        self.client.force_login(learner)
        self.assertEqual(self.client.get(self.url()).status_code, 403)
        self.assertEqual(self.run_test().status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.url()).status_code, 401)
        self.assertEqual(self.review(1, 'Pass').status_code, 401)