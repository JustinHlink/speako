from django.test import TestCase
from django.utils import timezone
from .models import User, Lesson, LessonAttempt, LessonWord, LessonSummary, Turn, Flag


class ReviewCorrectionTests(TestCase):
    """US-23: an Incorrect decision needs a reason and a corrected reply, and the learner sees the correction."""

    def setUp(self):
        self.reviewer=User.objects.create_user(username='correction-reviewer',role='Reviewer')
        self.learner=User.objects.create_user(username='correction-learner')
        lesson=Lesson.objects.create(scenario='Correction context',grammar_goal='Polite requests',turn_limit=5,status='Published')
        LessonWord.objects.create(lesson=lesson,word='water')
        self.attempt=LessonAttempt.objects.create(learner=self.learner,lesson=lesson,opening_line='Hello!',status='Completed',ended_at=timezone.now())
        self.turn=Turn.objects.create(attempt=self.attempt,turn_number=1,learner_text='Water please.',ai_reply='Here is your juice.',pending_id='correction-1')
        LessonSummary.objects.create(attempt=self.attempt,words_used=['water'],words_not_used=[])
        self.flag=Flag.objects.create(turn=self.turn)
        self.client.force_login(self.reviewer)

    def review(self,**data):
        return self.client.post('/api/flag/review/',{'flag_id':self.flag.pk,'status':'Incorrect',**data},content_type='application/json')

    def test_incorrect_without_reason_or_corrected_reply_is_blocked(self):
        reply='Here is your water.'
        for data in [{}, {'corrected_reply':reply}, {'reason':'Wrong drink.'},
                     {'reason':'   ','corrected_reply':reply}, {'reason':'Wrong drink.','corrected_reply':'  '},
                     {'reason':None,'corrected_reply':reply}, {'reason':'Wrong drink.','corrected_reply':5},
                     {'reason':'Wrong drink.\nAlso rude.','corrected_reply':reply},
                     {'reason':'x'*201,'corrected_reply':reply}, {'reason':'Wrong drink.','corrected_reply':'x'*501}]:
            with self.subTest(data=data):
                response=self.review(**data)
                self.assertEqual(response.status_code,400)
                self.assertEqual(response.json()['error']['code'],'INVALID_INPUT')
        self.flag.refresh_from_db()
        self.assertEqual(self.flag.status,'Unresolved')
        self.assertIsNone(self.flag.reviewer)
        self.assertEqual((self.flag.review_reason,self.flag.corrected_reply),('',''))

    def test_incorrect_saves_trimmed_reason_and_corrected_reply(self):
        response=self.review(reason='  The AI gave the wrong drink. ',corrected_reply=' Here is your water. ')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['flag']['reason'],'The AI gave the wrong drink.')
        self.assertEqual(response.json()['flag']['corrected_reply'],'Here is your water.')
        self.flag.refresh_from_db()
        self.assertEqual(self.flag.status,'Incorrect')
        self.assertEqual(self.flag.reviewer,self.reviewer)
        self.assertEqual(self.flag.review_reason,'The AI gave the wrong drink.')
        self.assertEqual(self.flag.corrected_reply,'Here is your water.')
        self.turn.refresh_from_db()
        self.assertEqual(self.turn.ai_reply,'Here is your juice.','The saved AI reply is kept as it was')
        self.assertEqual(self.review(reason='Again.',corrected_reply='Again.').status_code,409)

    def test_incorrect_rejects_original_reply_even_with_spacing_changes(self):
        response = self.review(reason='Wrong drink.', corrected_reply=' Here  is your juice.\n')
        self.assertEqual(response.status_code, 400)
        self.assertIn('Change the original reply', response.json()['error']['message'])
        self.flag.refresh_from_db()
        self.assertEqual(self.flag.status, 'Unresolved')
        self.assertEqual(self.flag.corrected_reply, '')

    def test_acceptable_needs_no_reason_and_stores_none(self):
        response=self.client.post('/api/flag/review/',{'flag_id':self.flag.pk,'status':'Acceptable','reason':'Fine.','corrected_reply':'Ignored.'},content_type='application/json')
        self.assertEqual(response.status_code,200)
        self.flag.refresh_from_db()
        self.assertEqual(self.flag.status,'Acceptable')
        self.assertEqual((self.flag.review_reason,self.flag.corrected_reply),('',''))

    def test_learner_summary_shows_corrected_reply_only_for_incorrect(self):
        self.client.force_login(self.learner)
        turn=self.client.get(f'/api/attempts/{self.attempt.pk}/summary/').json()['attempt']['turns'][0]
        self.assertFalse(turn['review_incorrect'])
        self.assertIsNone(turn['review_corrected_reply'],'Unresolved flags show no correction')
        self.client.force_login(self.reviewer)
        self.assertEqual(self.review(reason='The AI gave the wrong drink.',corrected_reply='Here is your water.').status_code,200)
        self.client.force_login(self.learner)
        response=self.client.get(f'/api/attempts/{self.attempt.pk}/summary/')
        self.assertEqual(response.status_code,200)
        turn=response.json()['attempt']['turns'][0]
        self.assertTrue(turn['review_incorrect'])
        self.assertEqual(turn['flag_status'],'Incorrect')
        self.assertEqual(turn['review_corrected_reply'],'Here is your water.')
        self.assertEqual(turn['reply'],'Here is your juice.')
        self.assertNotIn('review_reason',turn)
        other=User.objects.create_user(username='correction-other')
        self.client.force_login(other)
        self.assertEqual(self.client.get(f'/api/attempts/{self.attempt.pk}/summary/').status_code,404)

    def test_acceptable_review_shows_no_corrected_reply(self):
        self.client.post('/api/flag/review/',{'flag_id':self.flag.pk,'status':'Acceptable'},content_type='application/json')
        self.client.force_login(self.learner)
        turn=self.client.get(f'/api/attempts/{self.attempt.pk}/summary/').json()['attempt']['turns'][0]
        self.assertFalse(turn['review_incorrect'])
        self.assertIsNone(turn['review_corrected_reply'])

    def test_curator_sees_only_incorrect_reviews_for_the_selected_lesson(self):
        self.assertEqual(self.review(reason='Wrong drink.', corrected_reply='Here is your water.').status_code, 200)
        other_turn = Turn.objects.create(attempt=self.attempt, turn_number=2, learner_text='Thanks.',
                                         ai_reply='You are welcome.', pending_id='correction-2')
        Flag.objects.create(turn=other_turn, status='Acceptable', reviewer=self.reviewer)
        url = f'/api/curator/lessons/{self.attempt.lesson_id}/'
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.learner)
        self.assertEqual(self.client.get(url).status_code, 403)
        curator = User.objects.create_user(username='correction-curator', role='Curator')
        self.client.force_login(curator)
        self.assertEqual(self.client.get(url).json()['corrections'], [{
            'original': 'Here is your juice.', 'reason': 'Wrong drink.', 'corrected_reply': 'Here is your water.',
        }])
        other_lesson = Lesson.objects.exclude(pk=self.attempt.lesson_id).first()
        self.assertEqual(self.client.get(f'/api/curator/lessons/{other_lesson.pk}/').json()['corrections'], [])
