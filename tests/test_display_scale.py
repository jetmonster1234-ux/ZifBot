import pytest

from zifbot.panel.app_settings import display_scale


@pytest.mark.parametrize(
    ("pixels_per_inch", "windowing_system", "expected"),
    [
        (96, "x11", 1.0),
        (192, "x11", 2.0),
        (144, "x11", 1.5),
        (120, "x11", 1.25),
        (72, "x11", 1.0),  # never smaller than 100 %
        (1000, "x11", 4.0),  # a wrong screen size in mm must not make a giant window
        (192, "win32", 1.0),  # customtkinter handles Windows
        (192, "aqua", 1.0),  # macOS scales by itself
    ],
)
def test_display_scale(pixels_per_inch, windowing_system, expected):
    assert display_scale(pixels_per_inch, windowing_system) == expected
