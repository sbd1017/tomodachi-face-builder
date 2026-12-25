"""The nearest hair colour to a shade the palette lacks is judged in Lab (2026-12-01)."""
import numpy as np

from tfb import portrait as P
from tfb.copier import hair as H


def test_ginger_is_nearest_ginger_not_tan(monkeypatch):
    monkeypatch.setenv("HAIR_NEAR_LAB", "1")
    grid, _ = P._palette()
    most = np.array([211.0, 136.0, 43.0])  # 72466's painted ginger
    assert min(grid, key=lambda i: H._near(P._render(grid[i]), most)) == 41


def test_in_rgb_it_was_tan(monkeypatch):
    monkeypatch.setenv("HAIR_NEAR_LAB", "0")
    grid, _ = P._palette()
    most = np.array([211.0, 136.0, 43.0])
    assert min(grid, key=lambda i: H._near(P._render(grid[i]), most)) == 21
