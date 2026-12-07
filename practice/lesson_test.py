import hashlib
import json

from django.http import JsonResponse
from django.db import transaction
from django.db.models import F
from django.views.decorators.http import require_http_methods, require_POST

from . import providers, scenarios, vocabulary
from .models import Lesson, LessonTest
from .views import REPLY_SCHEMA, body, error, reply_instructions, require_role

REVIEW_RESULTS = ('Pass', 'Fail')
MAX_TEST_LINES = 6


def signature(lesson):
    lesson_words = sorted(lesson.words.values_list('word', flat=True))
    allowed = sorted(vocabulary.allowed_words(lesson))
    config = [lesson.scenario, lesson.grammar_goal, lesson.turn_limit, lesson_words, allowed,
              lesson.opening_line]
    return hashlib.sha256(json.dumps(config).encode()).hexdigest()


def lock_draft(lesson_id):
    # Taking the write lock before reading also serializes draft changes on SQLite.
    return Lesson.objects.filter(pk=lesson_id, status='Draft').update(status=F('status'))


def latest_test(lesson):
    return lesson.tests.order_by('-id').first()


def problem(test, lesson):
    if test.signature != signature(lesson):
        return 'The lesson settings changed after the last test. Run the test again before publishing.'
    if any(turn['outside_words'] for turn in test.turns):
        return 'The last test found words outside the lesson lists. Fix the lesson and run the test again.'
    off_topic = [turn for turn in test.turns if turn['off_topic']]
    if any(not turn['review'] for turn in off_topic):
        return 'Mark each off-topic turn as pass or fail before publishing.'
    if any(turn['review'] == 'Fail' for turn in off_topic):
        return 'An off-topic turn was marked fail. Fix the lesson and run the test again.'
    return None


def publish_problem(lesson):
    test = latest_test(lesson)
    return problem(test, lesson) if test else None


def report(test, lesson):
    if test is None:
        return None
    return {
        'id': test.id,
        'script': test.script,
        'created_at': test.created_at.isoformat(),
        'current': test.signature == signature(lesson),
        'turns': test.turns,
        'outside_words': [{'turn': turn['number'], 'word': word}
                          for turn in test.turns for word in turn['outside_words']],
        'problem': problem(test, lesson),
    }


def script_lines(raw, lesson):
    if not isinstance(raw, str):
        return None, 'Write one learner line per row.'
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    if not lines:
        return None, 'Write at least one learner line.'
    limit = min(lesson.turn_limit, MAX_TEST_LINES)
    if len(lines) > limit:
        return None, f'Write at most {limit} lines, one for each turn.'
    if any(len(line) > 200 for line in lines):
        return None, 'Keep each line under 200 characters.'
    return lines, None


def run(lesson, lines):
    opening = scenarios.details(lesson)['opening']
    history, turns = [], []
    for number, line in enumerate(lines, 1):
        context = {'opening': opening, 'history': history, 'learner': line}
        result = providers.reply([{'text': json.dumps(context)}], reply_instructions(lesson, number), REPLY_SCHEMA)
        reply = result.get('reply') if isinstance(result, dict) else None
        if not isinstance(reply, str) or not reply.strip():
            raise providers.ProviderError('The AI reply was empty. Run the test again.')
        example = result.get('corrected_example')
        example = example if isinstance(example, str) else ''
        turns.append({
            'number': number,
            'learner': line,
            'reply': reply.strip(),
            'corrected_example': example,
            'outside_words': vocabulary.outside_words(reply + ' ' + example, lesson),
            'off_topic': result.get('off_topic') is True,
            'review': '',
        })
        history.append({'learner': line, 'reply': reply.strip()})
    return turns


@require_http_methods(['GET', 'POST'])
@require_role(['Curator'])
def lesson_test(request, lesson_id):
    lesson = Lesson.objects.filter(pk=lesson_id).first()
    if lesson is None:
        return error(404, 'NOT_FOUND', 'Lesson not found.')
    if request.method == 'GET':
        return JsonResponse({'test': report(latest_test(lesson), lesson)})
    if lesson.status != 'Draft':
        return error(409, 'PUBLISHED', 'Only draft lessons can be tested.')
    lines, message = script_lines(body(request).get('script'), lesson)
    if message:
        return JsonResponse({'error': {'code': 'INVALID_FIELDS', 'message': message,
                                       'fields': {'script': message}}}, status=400)
    tested_signature = signature(lesson)
    try:
        turns = run(lesson, lines)
    except providers.ProviderError as exc:
        return error(502, 'PROVIDER_ERROR', str(exc))
    with transaction.atomic():
        if not lock_draft(lesson.pk):
            return error(409, 'PUBLISHED', 'The lesson is no longer a draft.')
        lesson.refresh_from_db()
        if signature(lesson) != tested_signature:
            return error(409, 'TEST_STALE', 'The lesson changed while the test was running. Run it again.')
        test = LessonTest.objects.create(
            lesson=lesson, script='\n'.join(lines), signature=tested_signature, turns=turns,
        )
    return JsonResponse({'test': report(test, lesson)}, status=201)


@require_POST
@require_role(['Curator'])
@transaction.atomic
def review_turn(request, lesson_id):
    if not lock_draft(lesson_id):
        if not Lesson.objects.filter(pk=lesson_id).exists():
            return error(404, 'NOT_FOUND', 'Lesson not found.')
        return error(409, 'PUBLISHED', 'Only draft lessons can be reviewed.')
    lesson = Lesson.objects.filter(pk=lesson_id).first()
    test = latest_test(lesson)
    if test is None:
        return error(404, 'NOT_FOUND', 'Run the test first.')
    data = body(request)
    if test.signature != signature(lesson) or ('test_id' in data and data['test_id'] != test.id):
        return error(409, 'TEST_STALE', 'The test report changed. Open the latest report before reviewing.')
    number = data.get('turn')
    turn = next((t for t in test.turns if type(number) is int and t['number'] == number and t['off_topic']), None)
    if turn is None or data.get('result') not in REVIEW_RESULTS:
        return error(400, 'INVALID_INPUT', 'Choose Pass or Fail for an off-topic turn.')
    turn['review'] = data['result']
    test.save(update_fields=['turns'])
    return JsonResponse({'test': report(test, lesson)})
