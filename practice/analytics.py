from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from .models import Lesson, LessonAttempt
from .views import error, require_role

DEFAULT_THRESHOLD = 60
SORTS = ('map', 'drop_off')


@require_GET
@require_role(['Curator'])
@ensure_csrf_cookie
def page(request):
    return render(request, 'practice/analytics.html')


def percent(part, whole):
    return round(100 * part / whole, 1) if whole else None


def lesson_stats(lesson, attempts, threshold):
    learners = {}
    for learner_id, status in attempts:
        learners.setdefault(learner_id, set()).add(status)
    started = len(learners)
    completed = sum(1 for statuses in learners.values() if 'Completed' in statuses)
    dropped = sum(1 for statuses in learners.values() if 'Exited' in statuses and 'Completed' not in statuses)
    ended = completed + dropped
    return {
        'id': lesson.id,
        'scenario': lesson.scenario,
        'learners_started': started,
        'learners_completed': completed,
        'learners_dropped': dropped,
        'learners_in_progress': started - completed - dropped,
        'completion_rate': percent(completed, ended),
        'drop_off_rate': percent(dropped, ended),
        'difficult': started > 0 and completed * 100 < threshold * ended,
    }


def drop_off_order(row):
    ended = row['learners_completed'] + row['learners_dropped']
    if not ended:
        return (1, 0, row['scenario'].lower())
    return (0, -row['learners_dropped'] / ended, row['scenario'].lower())


@require_GET
@require_role(['Curator'])
def stats(request):
    try:
        threshold = int(request.GET.get('threshold', DEFAULT_THRESHOLD))
    except ValueError:
        threshold = 0
    if not 1 <= threshold <= 100:
        return error(400, 'INVALID_INPUT', 'The difficulty threshold must be a whole number from 1 to 100.')
    sort = request.GET.get('sort', 'map')
    if sort not in SORTS:
        return error(400, 'INVALID_INPUT', 'Sort must be map or drop_off.')

    lessons = list(Lesson.objects.filter(status='Published').order_by('id'))
    attempts = {}
    for lesson_id, learner_id, status in (LessonAttempt.objects.filter(lesson__in=lessons)
                                          .values_list('lesson_id', 'learner_id', 'status')):
        attempts.setdefault(lesson_id, []).append((learner_id, status))
    rows = [lesson_stats(lesson, attempts.get(lesson.id, []), threshold) for lesson in lessons]
    if sort == 'drop_off':
        rows.sort(key=drop_off_order)
    return JsonResponse({'threshold': threshold, 'sort': sort, 'lessons': rows})
