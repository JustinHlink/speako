"""Curator side of the app (US-19). Lessons are saved as Draft first and only
show up on the learning map after publish. K01-K04 in the sprint 2 design."""
import re

from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods

from . import scenarios
from .lesson import words
from .lesson_test import lesson_test, lock_draft, publish_problem, review_turn
from .models import Flag, Lesson, LessonWord, SharedBeginnerWord
from .views import body, error, require_role


@require_GET
@require_role(['Curator'])
@ensure_csrf_cookie
def page(request):
    return render(request, 'practice/curator.html')


def field_errors(errors):
    return JsonResponse({'error': {'code': 'INVALID_FIELDS', 'message': 'Fix the highlighted fields.',
                                   'fields': errors}}, status=400)


def split_words(raw):
    # same tokenizer the replies are checked with, so "check-in" becomes check + in
    if isinstance(raw, str):
        parts = re.split(r'[,\n]', raw)
    elif isinstance(raw, list) and all(isinstance(p, str) for p in raw):
        parts = raw
    else:
        return []
    result = []
    for part in parts:
        for w in words(part):
            if w not in result:
                result.append(w)
    return result


def clean_lesson(data, lesson_id=None):
    errors = {}
    scenario = data.get('scenario')
    scenario = scenario.strip() if isinstance(scenario, str) else ''
    goal = data.get('grammar_goal')
    goal = goal.strip() if isinstance(goal, str) else ''
    turn_limit = data.get('turn_limit')
    target_words = split_words(data.get('target_words'))
    opening = data.get('opening_line')
    # one line, so newlines and double spaces just become single spaces
    opening = ' '.join(opening.split()) if isinstance(opening, str) else ''

    if not scenario:
        errors['scenario'] = 'Add a scenario.'
    elif len(scenario) > 100:
        errors['scenario'] = 'Keep the scenario under 100 characters.'
    else:
        # lessons get matched by title in a few places (scenarios.py, /api/status/) so no repeats
        same = Lesson.objects.filter(scenario__iexact=scenario)
        if lesson_id is not None:
            same = same.exclude(pk=lesson_id)
        if same.exists():
            errors['scenario'] = 'A lesson with this scenario already exists.'
    if not goal:
        errors['grammar_goal'] = 'Add a grammar goal.'
    if not target_words:
        errors['target_words'] = 'Add at least one vocabulary word.'
    elif any(len(w) > 50 for w in target_words):
        errors['target_words'] = 'Each word must be 50 letters or less.'
    # type() on purpose, True is an int in python
    if type(turn_limit) is not int or not 5 <= turn_limit <= 30:
        errors['turn_limit'] = 'Turn limit must be a whole number from 5 to 30.'
    opening_error = check_opening(opening, target_words)
    if opening_error:
        errors['opening_line'] = opening_error

    clean = {'scenario': scenario, 'grammar_goal': goal, 'turn_limit': turn_limit, 'target_words': target_words,
             'opening_line': opening}
    return clean, errors


def check_opening(opening, target_words):
    # US-24. start_lesson refuses a lesson whose opening has words outside the lists,
    # so catch it here or the lesson gets published and nobody can start it
    if not opening:
        return None
    if len(opening) > 200:
        return 'Keep the opening line to 200 characters or less.'
    line_words = words(opening)
    if not line_words:
        return 'Write the opening line with words, or leave it empty.'
    if not target_words:
        return None  # the words box already has an error, check again once it's filled in
    allowed = set(target_words) | set(SharedBeginnerWord.objects.values_list('word', flat=True))
    outside = []
    for w in line_words:
        if w not in allowed and w not in outside:
            outside.append(w)
    if outside:
        return ('These words are not in the vocabulary or the shared beginner list: ' + ', '.join(outside)
                + '. Add them to the vocabulary or change the line.')
    return None


def lesson_json(lesson):
    return {
        'id': lesson.id,
        'scenario': lesson.scenario,
        'grammar_goal': lesson.grammar_goal,
        'turn_limit': lesson.turn_limit,
        'target_words': list(lesson.words.order_by('id').values_list('word', flat=True)),
        'opening_line': lesson.opening_line,
        # what learners actually hear, restaurant and customs have their own line
        'opening': scenarios.details(lesson)['opening'],
        'status': lesson.status,
    }


@require_http_methods(['GET', 'POST'])
@require_role(['Curator'])
def lessons(request):
    if request.method == 'GET':
        # K04, drafts and published together
        return JsonResponse({'lessons': [lesson_json(l) for l in Lesson.objects.order_by('id')]})

    # K01 save as draft
    clean, errors = clean_lesson(body(request))
    if errors:
        return field_errors(errors)
    with transaction.atomic():
        lesson = Lesson.objects.create(scenario=clean['scenario'], grammar_goal=clean['grammar_goal'],
                                       turn_limit=clean['turn_limit'], opening_line=clean['opening_line'],
                                       status='Draft')
        for w in clean['target_words']:
            LessonWord.objects.create(lesson=lesson, word=w)
    return JsonResponse({'lesson': lesson_json(lesson)}, status=201)


def find_lesson(lesson_id):
    return Lesson.objects.filter(pk=lesson_id).first()


def not_found():
    return JsonResponse({'error': {'code': 'NOT_FOUND', 'message': 'Lesson not found.'}}, status=404)


@require_http_methods(['GET', 'PATCH'])
@require_role(['Curator'])
def lesson_detail(request, lesson_id):
    lesson = find_lesson(lesson_id)
    if lesson is None:
        return not_found()
    if request.method == 'GET':
        flags = (Flag.objects.filter(turn__attempt__lesson=lesson, status='Incorrect')
                 .order_by('flagged_at', 'pk')
                 .values('turn__ai_reply', 'review_reason', 'corrected_reply'))
        return JsonResponse({'corrections': [
            {'original': flag['turn__ai_reply'], 'reason': flag['review_reason'],
             'corrected_reply': flag['corrected_reply']}
            for flag in flags
        ]})
    # K02, only drafts can change (ST-05)
    if lesson.status != 'Draft':
        return published_already()
    clean, errors = clean_lesson(body(request), lesson.id)
    if errors:
        return field_errors(errors)
    with transaction.atomic():
        # only write if it's still a draft, another tab might have published it meanwhile
        changed = Lesson.objects.filter(pk=lesson.pk, status='Draft').update(
            scenario=clean['scenario'], grammar_goal=clean['grammar_goal'], turn_limit=clean['turn_limit'],
            opening_line=clean['opening_line'])
        if changed:
            lesson.words.all().delete()
            for w in clean['target_words']:
                LessonWord.objects.create(lesson=lesson, word=w)
    if not changed:
        return published_already()
    lesson.refresh_from_db()
    return JsonResponse({'lesson': lesson_json(lesson)})


def published_already():
    return JsonResponse({'error': {'code': 'PUBLISHED',
                                   'message': "This lesson is published already, so it can't be changed."}}, status=409)


@require_http_methods(['POST'])
@require_role(['Curator'])
def publish(request, lesson_id):
    # K03, check everything again before it goes on the map
    lesson = find_lesson(lesson_id)
    if lesson is None:
        return not_found()
    with transaction.atomic():
        if not lock_draft(lesson_id):
            return error(409, 'ALREADY_PUBLISHED', 'This lesson was already published.')
        lesson.refresh_from_db()
        test_problem = publish_problem(lesson)
        if test_problem:
            return error(409, 'TEST_REQUIRED', test_problem)
        _, errors = clean_lesson(lesson_json(lesson), lesson.id)
        if errors:
            return field_errors(errors)
        lesson.status = 'Published'
        lesson.save(update_fields=['status'])
    return JsonResponse({'lesson': lesson_json(lesson)})
