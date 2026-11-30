import os
import uuid
import django
from django.db import transaction
from django.utils import timezone

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'speako.settings')
django.setup()

from practice.models import (
    User, Lesson, LessonWord, LessonAttempt, Turn, Correction, LessonSummary, Flag
)

# 2. Ensure all 5 MVP Published Lessons from Sprint 2 Design Doc exist on the Learning Map
lessons_spec = [
    {
        'scenario': 'Ordering at a Restaurant',
        'grammar_goal': 'Use polite requests like "I would like..." and "Could I have...?" to order food, drinks, and ask for the bill.',
        'turn_limit': 5,
        'words': ['menu', 'water', 'tea', 'chicken', 'rice', 'soup', 'bill', 'please']
    },
    {
        'scenario': 'Passing Customs',
        'grammar_goal': 'Give clear, short factual answers about your passport, purpose of visit, length of stay, and luggage.',
        'turn_limit': 5,
        'words': ['passport', 'holiday', 'stay', 'days', 'bag', 'declare', 'hotel', 'visit']
    },
    {
        'scenario': 'Checking into a Hotel',
        'grammar_goal': 'Ask polite questions about room reservation, breakfast hours, and key cards.',
        'turn_limit': 5,
        'words': ['room', 'name', 'night', 'breakfast', 'key', 'morning', 'thank', 'help']
    },
    {
        'scenario': 'Asking for Directions',
        'grammar_goal': 'Ask where places are and confirm simple directions using "Where is...?" and "How far is...?".',
        'turn_limit': 5,
        'words': ['station', 'street', 'left', 'right', 'walk', 'near', 'far', 'map']
    },
    {
        'scenario': 'Greetings and Introductions',
        'grammar_goal': 'Introduce yourself, say where you are from, and greet a new friend politely.',
        'turn_limit': 5,
        'words': ['hello', 'name', 'meet', 'from', 'student', 'work', 'nice', 'goodbye']
    }
]

def demo_account(username, role, password):
    user, created = User.objects.get_or_create(username=username, defaults={'role': role})
    if created:
        user.set_password(password)
        user.save(update_fields=['password'])
    elif user.role != role:
        raise ValueError(f'{username} already exists with a different role.')
    return user


@transaction.atomic
def seed(password):
    learner = demo_account('map_demo_learner', 'Learner', password)
    if learner.attempts.exists():
        return False
    reviewer = demo_account('map_demo_reviewer', 'Reviewer', password)
    lessons = {}
    for spec in lessons_spec:
        scenario = spec['scenario']
        lesson = Lesson.objects.filter(scenario=scenario).order_by('id').first()
        if lesson is None and scenario == 'Checking into a Hotel':
            lesson = Lesson.objects.filter(scenario='Hotel Check-in').order_by('id').first()
        if lesson is None:
            lesson = Lesson.objects.create(
                scenario=scenario, grammar_goal=spec['grammar_goal'],
                turn_limit=spec['turn_limit'], status='Published',
            )
            LessonWord.objects.bulk_create([LessonWord(lesson=lesson, word=word) for word in spec['words']])
        lessons[scenario] = lesson

    # Lesson 1: Completed with summary & corrections
    att1 = LessonAttempt.objects.create(
        learner=learner,
        lesson=lessons['Ordering at a Restaurant'],
        status='Completed',
        opening_line='Hello! Welcome to our restaurant. What would you like today?',
        ended_at=timezone.now()
    )
    t1 = Turn.objects.create(
        attempt=att1, turn_number=1,
        learner_text='Could I see the menu please?',
        ai_reply='Of course! Here is the menu. Would you like water or tea?',
        pending_id=str(uuid.uuid4())
    )
    t2 = Turn.objects.create(
        attempt=att1, turn_number=2,
        learner_text='I wants a cup of hot tea please.',
        ai_reply='Sure, one hot tea. What would you like to eat?',
        pending_id=str(uuid.uuid4())
    )
    Correction.objects.create(
        turn=t2,
        explanation="Use 'want' or 'would like' with 'I' instead of 'wants'.",
        corrected_example='I would like a cup of hot tea, please.'
    )
    t3 = Turn.objects.create(
        attempt=att1, turn_number=3,
        learner_text='I would like chicken and rice.',
        ai_reply='Great choice! The chicken with rice costs 500 gold coins. Would you like soup as well?',
        pending_id=str(uuid.uuid4())
    )
    Flag.objects.create(
        turn=t3,
        status='Incorrect',
        reviewer=reviewer,
        reviewed_at=timezone.now(),
        review_reason='The reply invents a price, which the lesson does not allow.',
        corrected_reply='Great choice! Would you like soup as well?'
    )
    Turn.objects.create(
        attempt=att1, turn_number=4,
        learner_text='No soup, just water please.',
        ai_reply='Certainly, I will bring your water, tea, and chicken with rice.',
        pending_id=str(uuid.uuid4())
    )
    Turn.objects.create(
        attempt=att1, turn_number=5,
        learner_text='Could I have the bill please?',
        ai_reply='Here is your bill. Thank you for dining with us!',
        pending_id=str(uuid.uuid4())
    )
    LessonSummary.objects.create(
        attempt=att1,
        words_used=['menu', 'tea', 'chicken', 'rice', 'water', 'bill', 'please'],
        words_not_used=['soup']
    )

    # Lesson 2: In progress (2 / 5 turns completed)
    att2 = LessonAttempt.objects.create(
        learner=learner,
        lesson=lessons['Passing Customs'],
        status='In progress',
        opening_line='Good morning. May I see your passport, please?'
    )
    Turn.objects.create(
        attempt=att2, turn_number=1,
        learner_text='Here is my passport.',
        ai_reply='Thank you. Are you here for a holiday or business visit?',
        pending_id=str(uuid.uuid4())
    )
    Turn.objects.create(
        attempt=att2, turn_number=2,
        learner_text='I am here for a holiday.',
        ai_reply='How many days will you stay, and where is your hotel?',
        pending_id=str(uuid.uuid4())
    )

    # Lesson 3: Exited early (which maps to "In progress" on the Learning Map per DR-03)
    att3 = LessonAttempt.objects.create(
        learner=learner,
        lesson=lessons['Checking into a Hotel'],
        status='Exited',
        opening_line='Welcome to the Grand Hotel! Do you have a room reservation?',
        ended_at=timezone.now()
    )
    Turn.objects.create(
        attempt=att3, turn_number=1,
        learner_text='Yes, I have a room for two nights under my name.',
        ai_reply='Thank you! Here is your key. Breakfast starts at seven in the morning.',
        pending_id=str(uuid.uuid4())
    )
    return True


if __name__ == '__main__':
    password = os.environ.get('SPEAKO_DEMO_PASSWORD', '')
    if len(password) < 8:
        raise SystemExit('Set SPEAKO_DEMO_PASSWORD to a demo password of at least 8 characters.')
    if seed(password):
        print('Learning map samples created for map_demo_learner and map_demo_reviewer.')
    else:
        print('Learning map samples already exist. Existing records were kept.')
