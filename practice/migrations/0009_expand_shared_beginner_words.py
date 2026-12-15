import hashlib
import json

from django.db import migrations


# Everyday conversation, including common forms that the tokenizer checks as words.
WORDS = set("""
    able across actually address afternoon almost along aloud always am among
    answer answers apartment around arrive arrived arriving ask asked asking
    at available awake back bad bag bags bank bathroom beautiful because bed
    behind believe below beside best better between big birthday black blue
    board book books both bought box bread breakfast broken brown building
    bus buses business busy buy buying by call called calls calm car cars carry
    catch center certain chair change changed check checked checking children
    city class clean clear close closed closes clothes coffee color come comes
    comfortable complete completed cool copy corner count country cup cups cut
    daily date daughter day days dear decide delicious different difficult
    direction directions dinner done door down draw drive driver during early
    easier enough enter evening every everyone everything example excited
    excuse expensive explain explained explaining fall family far fast father
    favorite feel feeling feels few fill find finding finish finished flight
    floor follow form free friend friends front full fun funny future game
    gave getting gift give given gives giving glass go goes going gone got
    gray green ground group guess hand hard happy hear heard hearing heavy
    hello high hold home hope hour hours house hungry idea inside instruction
    instructions interested interesting job join joined keep kind knew knows
    learn learned learning least leave leaving left length level library
    light listen listening live lived living local long look looking looks
    lose lost lot loud lunch made main make makes making many market may
    mean means meet meeting met middle milk minute minutes missed moment money
    month months morning mother move moving must name names near nearly
    necessary never new nice night nights nobody normal north note nothing
    number numbers often old once ones online open opened opens or orange
    outside own page paper part pay paying people person phone pick picture
    piece place places plan plans play point possible practice practiced
    practicing price prices print put question questions quick quickly quiet
    read reading really reason red remember rent rest return ride road round
    run running safe same said saw saying says school second seconds seen
    send sent service short show showing side simple since sit slow speak
    speaking spelling stand started starting stay staying step steps stop
    stopped store straight street study studying such sugar summer table talk
    talked talking teach teacher tells tell text thing things think thinking
    thirsty thought through time times tired toast together told tomorrow
    tonight top touch town train travel traveling trip true turn turns
    type under up until used useful using usual usually visit visiting voice
    wait waiting walk walking warm was watch watching way week weeks weekend
    white whole whose window winter wish work works working world worried
    write writing wrote wrong year years yellow yesterday young
""".split())


def signature(lesson, lesson_words, shared_words):
    settings = [
        lesson.scenario, lesson.grammar_goal, lesson.turn_limit, sorted(lesson_words),
        sorted(lesson_words | shared_words), lesson.opening_line,
    ]
    return hashlib.sha256(json.dumps(settings).encode()).hexdigest()


def expand_word_list(apps, schema_editor):
    db = schema_editor.connection.alias
    shared = apps.get_model('practice', 'SharedBeginnerWord')
    lessons = apps.get_model('practice', 'Lesson').objects.using(db)
    reports = apps.get_model('practice', 'LessonTest').objects.using(db)
    before = set(shared.objects.using(db).values_list('word', flat=True))
    added = WORDS - before
    if not added:
        return
    shared.objects.using(db).bulk_create([shared(word=word) for word in sorted(added)])

    # A larger shared list should not invalidate a report run on the same lesson settings.
    for lesson in lessons.filter(tests__isnull=False).distinct().prefetch_related('words'):
        lesson_words = {entry.word for entry in lesson.words.all()}
        old_signature = signature(lesson, lesson_words, before)
        new_signature = signature(lesson, lesson_words, before | added)
        for report in reports.filter(lesson=lesson, signature=old_signature):
            for turn in report.turns:
                turn['outside_words'] = [word for word in turn['outside_words'] if word not in added]
            report.signature = new_signature
            report.save(update_fields=['signature', 'turns'], using=db)


class Migration(migrations.Migration):
    dependencies = [('practice', '0008_lesson_opening_line')]
    operations = [migrations.RunPython(expand_word_list, migrations.RunPython.noop)]
