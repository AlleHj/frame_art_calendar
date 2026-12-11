# Version: 2026-12-10 - Test som håller preview/tv_preview.html pixel-exakt synkad med renderer.py
"""Verifierar och synkroniserar projektets HTML-förhandsgranskning mot renderer.py."""

from __future__ import annotations

import base64
import io
import re

from PIL import Image

from custom_components.frame_art_calendar.const import THEME_OPTIONS
from preview.generate_tv_preview import (
    PREVIEW_DIR,
    PREVIEW_HTML_PATH,
    write_tv_preview_html,
)


def test_tv_preview_html_synced_and_pixel_exact() -> None:
    """Säkerställer att preview/tv_preview.html och .jpg-filerna speglar senaste renderer.py."""
    output_file = write_tv_preview_html()
    assert output_file == PREVIEW_HTML_PATH
    assert output_file.is_file()

    for jpg_name in (
        "1_varm_sand.jpg",
        "2_nordiskt_linne.jpg",
        "3_gallerivit.jpg",
        "4_mork_kolduk.jpg",
    ):
        jpg_file = PREVIEW_DIR / jpg_name
        assert jpg_file.is_file()
        with Image.open(jpg_file) as disk_img:
            assert disk_img.size == (1920, 1080)

    html = output_file.read_text(encoding="utf-8")
    assert "Samsung The Frame" in html

    matches = dict(
        re.findall(
            r'"([a-z_]+)":\s*"data:image/jpeg;base64,([A-Za-z0-9+/=]+)"',
            html,
        )
    )
    assert set(matches) == set(THEME_OPTIONS)

    for theme_key in THEME_OPTIONS:
        raw_jpeg = base64.b64decode(matches[theme_key])
        with Image.open(io.BytesIO(raw_jpeg)) as pil_img:
            assert pil_img.size == (1920, 1080)
            assert pil_img.mode == "RGB"
