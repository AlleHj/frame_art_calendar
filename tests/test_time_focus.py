# Version: 2026-12-11 - Enhetstester för punkt 11: Levande tidsfokus under dagen i IDAG-kolumnen
"""Enhetstester för klassificering past/active/next, övergångstimer och rendering i IDAG-kolumnen."""

from __future__ import annotations

import io
from datetime import date, datetime

from PIL import Image

from custom_components.frame_art_calendar.coordinator import (
    _annotate_today_time_status,
)
from custom_components.frame_art_calendar.renderer import (
    CalendarRenderPayload,
    RenderDayColumn,
    RenderEvent,
    RenderPersonRow,
    render_calendar_image,
)


def test_annotate_today_time_status_past_active_and_next() -> None:
    """Verifierar past/active/next-märkning och beräkning av nästa övergångstidpunkt."""
    ev_past = RenderEvent(
        summary="Morgonmöte",
        start=datetime(2026, 12, 11, 8, 0),
        end=datetime(2026, 12, 11, 9, 0),
        all_day=False,
        accent_colors=("#C86D51",),
    )
    ev_mid = RenderEvent(
        summary="Lunch",
        start=datetime(2026, 12, 11, 12, 0),
        end=datetime(2026, 12, 11, 13, 0),
        all_day=False,
        accent_colors=("#C86D51",),
    )
    ev_late = RenderEvent(
        summary="Fotbollsträning",
        start=datetime(2026, 12, 11, 17, 30),
        end=datetime(2026, 12, 11, 19, 0),
        all_day=False,
        accent_colors=("#C86D51",),
    )

    # Kl 10:30 -> ev_past=past, ev_mid=next, ev_late=None, nästa övergång 12:00
    res1, next1 = _annotate_today_time_status(
        (ev_past, ev_mid, ev_late), datetime(2026, 12, 11, 10, 30)
    )
    assert [e.time_status for e in res1] == ["past", "next", None]
    assert next1 == datetime(2026, 12, 11, 12, 0)

    # Kl 12:15 -> ev_past=past, ev_mid=active, ev_late=None, nästa övergång 13:00
    res2, next2 = _annotate_today_time_status(
        (ev_past, ev_mid, ev_late), datetime(2026, 12, 11, 12, 15)
    )
    assert [e.time_status for e in res2] == ["past", "active", None]
    assert next2 == datetime(2026, 12, 11, 13, 0)

    # Kl 20:00 -> alla passerade, ingen mer övergång idag
    res3, next3 = _annotate_today_time_status(
        (ev_past, ev_mid, ev_late), datetime(2026, 12, 11, 20, 0)
    )
    assert [e.time_status for e in res3] == ["past", "past", "past"]
    assert next3 is None


def test_renderer_draws_past_and_active_focus_differently() -> None:
    """Verifierar att passerade och aktiva händelser i IDAG-kolumnen renderas visuellt distinkt."""
    today = date(2026, 12, 11)
    events_annotated = (
        RenderEvent(
            summary="Morgonmöte",
            start=datetime(2026, 12, 11, 8, 0),
            end=datetime(2026, 12, 11, 9, 0),
            all_day=False,
            accent_colors=("#C86D51",),
            time_status="past",
        ),
        RenderEvent(
            summary="Lunchmöte",
            start=datetime(2026, 12, 11, 12, 0),
            end=datetime(2026, 12, 11, 13, 0),
            all_day=False,
            accent_colors=("#C86D51",),
            time_status="active",
        ),
    )
    events_plain = tuple(
        RenderEvent(
            summary=e.summary,
            start=e.start,
            end=e.end,
            all_day=e.all_day,
            accent_colors=e.accent_colors,
            time_status=None,
        )
        for e in events_annotated
    )

    img_a = render_calendar_image(
        CalendarRenderPayload(
            today=today,
            rendered_at=datetime(2026, 12, 11, 12, 15),
            days=(),
            person_rows=(
                RenderPersonRow(
                    label="Anna",
                    color="#C86D51",
                    day_cells=(
                        RenderDayColumn(
                            target_date=today, timed_events=events_annotated
                        ),
                    ),
                ),
            ),
        )
    )
    img_b = render_calendar_image(
        CalendarRenderPayload(
            today=today,
            rendered_at=datetime(2026, 12, 11, 12, 15),
            days=(),
            person_rows=(
                RenderPersonRow(
                    label="Anna",
                    color="#C86D51",
                    day_cells=(
                        RenderDayColumn(target_date=today, timed_events=events_plain),
                    ),
                ),
            ),
        )
    )
    assert img_a != img_b
    with Image.open(io.BytesIO(img_a)) as img:
        assert img.size == (1920, 1080)
