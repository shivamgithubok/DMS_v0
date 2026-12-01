"""Talk still asks the cabin. Watch does not draw Accept or Deny."""

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cloud"))
sys.path.insert(0, str(ROOT))


def test_cabin_accept_and_deny_are_hit_targets():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from dms.alerts import AlertBus
    from dms.state import SharedState
    from dms.ui.dashboard import Dashboard

    app = QApplication.instance() or QApplication([])
    shared = SharedState()
    dash = Dashboard(shared, AlertBus("orin-nano-01"), cfg=None, fps=5)
    dash.show()
    dash.activateWindow()
    dash.setFocus()
    app.processEvents()
    assert dash.timer.isActive()
    shared.consent.watch_request = "Priya"
    assert dash._prompt() is None
    assert dash._consent_rects() == []
    shared.consent.talk_request = "Kabir"
    accept = dash._consent_rects()[0][0].center()
    assert dash.hit(accept.x(), accept.y()) == "talk:accept"
    assert shared.consent.talking is True
    assert shared.consent.talk_request == ""
    shared.consent.talk_request = "Kabir"
    deny = dash._consent_rects()[1][0].center()
    assert dash.hit(deny.x(), deny.y()) == "talk:deny"
    assert shared.consent.talking is False
    QTest.keyClick(dash, Qt.Key.Key_2)
    app.processEvents()
    if dash.mode != "cms":
        dash._shortcuts[1].activated.emit()
    assert dash.mode == "cms"
    dash._shortcuts[2].activated.emit()
    assert dash.mode == "split"
    dash._shortcuts[0].activated.emit()
    assert dash.mode == "dms"
    dash.close()
    app.processEvents()
