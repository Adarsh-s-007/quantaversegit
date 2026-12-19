"""
The learning path's reading list.

The recommendation used to stop at a module: "measurement is your weakest axis
at 12% — lesson 3 of Measurement & Probability is next." That names the gap
and sends the learner to the next unread page, which is not always the page
that closes it. A learner who has failed the singlet lab three times does not
need lesson 5 of whatever module is open; they need the lesson about the
relative sign the singlet turns on, wherever it is.

So the path now asks the course. Each piece of evidence in the learner's
record — a lab tried and not passed, a skill that lags the rest — becomes a
query against the retrieval index, and the lesson that answers it best goes on
the list with the evidence as its reason. Nothing here is invented: no
evidence, no list. A learner on day one is sent to the start and told nothing
about weaknesses they have not shown.
"""

from __future__ import annotations

from datetime import datetime

from app.core.curriculum import MODULE_BY_SLUG, MODULES, SKILL_AXES
from app.models.progress import ModuleProgress, PathStep, SkillPoint, UpNext
from app.services import rag

AXIS_BY_KEY = {axis.key: axis for axis in SKILL_AXES}

#: How long the list can be. Three is a reading list; ten is a syllabus.
MAX_STEPS = 3
#: No more than this many from one module, so the list is not one module again.
PER_MODULE = 3
#: A pick must score at least this share of the best match for its evidence.
#: Below it the best lessons were already taken, and what is left is padding.
RELEVANCE = 0.5


def _lab_query(index: rag.CourseIndex, row: ModuleProgress) -> str:
    lab = index.lab(row.slug)
    if lab is None:
        return row.challenge.title if row.challenge else row.title
    # The goal and the nudge, not the marking rules that every lab shares.
    return "\n".join([lab.summary, *lab.text.split("\n")[:2]])


def evidence(rows: list[ModuleProgress], skills: list[SkillPoint], up_next: UpNext) -> list[
    tuple[str, set[str], str | None, str]
]:
    """
    What the record says the learner needs, as (query, modules, prefer, reason).

    Labs that have not passed come first, newest first, because a failed
    attempt is the most specific thing a learner can tell us. Lagging skills
    follow, but only measured ones. A record with no signal has no weakest
    skill, only skills nobody has measured yet, and the sign-up answers are a
    claim rather than a measurement: they already steer which module comes
    next, and they are not evidence that any particular lesson needs reading.
    """
    index = rag.course_index()
    found: list[tuple[str, set[str], str | None, str]] = []

    stuck = sorted(
        (
            row
            for row in rows
            if row.challenge is not None and row.challenge.attempts and not row.challenge.passed
        ),
        key=lambda row: row.challenge.last_attempt_at or datetime.min,  # type: ignore[union-attr]
        reverse=True,
    )
    for row in stuck[:2]:
        lab = row.challenge
        assert lab is not None
        upto = {module.slug for module in MODULES if module.index <= MODULE_BY_SLUG[row.slug].index}
        tries = f"{lab.attempts} attempt{'s' if lab.attempts != 1 else ''}"
        found.append(
            (
                _lab_query(index, row),
                upto,
                row.slug,
                f'"{lab.title}" has not passed yet ({tries}, best {round(lab.best_score * 100)}%)'
                " — this is the idea it turns on",
            )
        )

    measured = any(point.value > 0 for point in skills)
    if up_next.gap is not None and measured:
        open_modules = {row.slug for row in rows if row.state != "locked"}
        axes = [up_next.gap] + [
            gap for gap in up_next.weakest_axes if gap.key != up_next.gap.key
        ][:1]
        for gap in axes:
            axis = AXIS_BY_KEY.get(gap.key)
            if axis is None:
                continue
            found.append(
                (
                    f"{axis.label} {axis.topics}",
                    open_modules,
                    None,
                    f"{axis.label.lower()} is your weakest skill at {gap.value}% — "
                    "this lesson is the core of it",
                )
            )

    return found


def reading_list(
    rows: list[ModuleProgress], skills: list[SkillPoint], up_next: UpNext | None
) -> list[PathStep]:
    """Up to three lessons, each retrieved against one piece of evidence."""
    if up_next is None:
        return []
    index = rag.course_index()
    if not index.passages:
        return []

    done = {(row.slug, lesson) for row in rows for lesson in row.completed_lessons}
    # The lesson the path already sends them to is the button above the list.
    taken: set[tuple[str | None, int | None]] = set()
    if up_next.lesson_index is not None:
        taken.add((up_next.module_slug, up_next.lesson_index))
    per_module: dict[str, int] = {}
    steps: list[PathStep] = []

    for query, modules, prefer, reason in evidence(rows, skills, up_next):
        hits = index.search(
            query, k=8, kinds={"lesson"}, modules=modules, prefer_module=prefer, floor=False
        )
        if not hits:
            continue
        bar = hits[0].score * RELEVANCE
        usable = [
            hit
            for hit in hits
            if hit.score >= bar
            and (hit.passage.module, hit.passage.lesson) not in taken
            and per_module.get(hit.passage.module or "", 0) < PER_MODULE
        ]
        if not usable:
            continue
        # For a lagging skill, something not read yet beats a re-read; for a
        # failed lab the best match wins either way, read or not.
        pick = usable[0]
        if prefer is None:
            pick = next(
                (hit for hit in usable if (hit.passage.module, hit.passage.lesson) not in done),
                usable[0],
            )
        passage = pick.passage
        assert passage.module is not None and passage.lesson is not None
        taken.add((passage.module, passage.lesson))
        per_module[passage.module] = per_module.get(passage.module, 0) + 1
        steps.append(
            PathStep(
                module_slug=passage.module,
                module_title=passage.source,
                lesson_index=passage.lesson,
                title=passage.title,
                summary=passage.summary,
                url=passage.url,
                reason=reason,
                completed=(passage.module, passage.lesson) in done,
            )
        )
        if len(steps) >= MAX_STEPS:
            break

    return steps
