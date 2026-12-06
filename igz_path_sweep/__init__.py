# SPDX-License-Identifier: GPL-3.0-or-later
"""Path Sweep — entry point for IngeTrazo."""

from __future__ import annotations

import os
import sys
import traceback
import types

from PySide6.QtCore import Qt, QEvent, QObject, QSettings, QSize
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMessageBox, QToolBar

_HERE = os.path.dirname(os.path.abspath(__file__))

KEY = "path_sweep"
TITLE = "Path Sweep"
VERSION = "1.0.0"

TOOLBAR_OBJECT_NAME = f"{KEY}_toolbar"

SETTINGS_KEY_POS = f"plugins/{KEY}/toolbar_pos"
SETTINGS_KEY_VISIBLE = f"plugins/{KEY}/toolbar_visible"
SETTINGS_KEY_PLACED = f"plugins/{KEY}/toolbar_placed"


def _resolve_impl_file() -> str:
    preferred = os.path.join(_HERE, "path_sweep.py")
    if os.path.isfile(preferred):
        return preferred
    for fname in sorted(os.listdir(_HERE)):
        if fname.endswith(".py") and fname != "__init__.py":
            return os.path.join(_HERE, fname)
    return preferred


def _load_impl_module(mod_name: str, filepath: str):
    sys.modules.pop(mod_name, None)
    mod = types.ModuleType(mod_name)
    mod.__file__ = filepath
    sys.modules[mod_name] = mod

    if not os.path.isfile(filepath):
        print(f"[{KEY}] implementation file not found: {filepath}")
        return mod

    try:
        with open(filepath, "r", encoding="utf-8") as fh:
            source = fh.read()
        code = compile(source, filepath, "exec")
        exec(code, mod.__dict__)
    except Exception as exc:
        print(f"[{KEY}] failed to load {filepath}: {exc}")
        traceback.print_exc()

    return mod


_impl_path = _resolve_impl_file()
_sweep_mod = _load_impl_module("_path_sweep_impl", _impl_path)


def _fallback_tr(text: str, **kwargs) -> str:
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text


def _fallback_icon(_base_name: str, _window=None) -> QIcon:
    return QIcon()


tr = getattr(_sweep_mod, "tr", _fallback_tr)
load_icon = getattr(_sweep_mod, "load_icon", _fallback_icon)


def _run_handler(app, params=None):
    fn = getattr(_sweep_mod, "run", None)
    if not callable(fn):
        reloaded = _load_impl_module("_path_sweep_impl", _resolve_impl_file())
        globals()["_sweep_mod"] = reloaded
        fn = getattr(reloaded, "run", None)

    if callable(fn):
        return fn(app, params or {})

    QMessageBox.critical(
        getattr(app, "window", None),
        tr(TITLE),
        tr("Sweep implementation is not loaded."),
    )


COMMANDS = [
    {
        "spec": {
            "name": "Path Sweep",
            "icon": "path_sweep",
            "tip": "Sweep a circular pipe or selected polygon along joined path edges.",
        },
        "handler": _run_handler,
    },
]


class _ThemeWatch(QObject):
    def __init__(self, actions, refresh):
        super().__init__()
        self._actions = actions
        self._refresh = refresh

    def eventFilter(self, obj, event):  # noqa: N802
        if event.type() in (
            QEvent.PaletteChange,
            QEvent.ApplicationPaletteChange,
            QEvent.StyleChange,
        ):
            try:
                self._refresh(self._actions)
            except Exception:
                pass
        return False


def _refresh_icons(window, actions):
    for action, icon_name in actions:
        try:
            action.setIcon(load_icon(icon_name, window))
        except Exception:
            pass


def _area_name(area):
    if area == Qt.LeftToolBarArea:
        return "left"
    if area == Qt.RightToolBarArea:
        return "right"
    if area == Qt.BottomToolBarArea:
        return "bottom"
    return "top"


def _area_from_name(name):
    return {
        "left": Qt.LeftToolBarArea,
        "right": Qt.RightToolBarArea,
        "bottom": Qt.BottomToolBarArea,
    }.get(name, Qt.TopToolBarArea)


def _place_toolbar(window, toolbar):
    try:
        st = QSettings()
        pos = st.value(SETTINGS_KEY_POS, "top", type=str)
        add_toolbar = getattr(window, "addToolBar", None)
        if callable(add_toolbar):
            add_toolbar(_area_from_name(pos), toolbar)
        toolbar.setVisible(True)
        st.setValue(SETTINGS_KEY_VISIBLE, True)
        st.setValue(SETTINGS_KEY_PLACED, True)
        _install_position_saver(window, toolbar, st)
    except Exception as exc:
        print(f"[{KEY}] error placing toolbar: {exc}")
        add_toolbar = getattr(window, "addToolBar", None)
        if callable(add_toolbar):
            add_toolbar(Qt.TopToolBarArea, toolbar)
            toolbar.setVisible(True)


def _install_position_saver(window, toolbar, settings):
    class _PositionSaver(QObject):
        def __init__(self):
            super().__init__(toolbar)
            self._prev_area = window.toolBarArea(toolbar)
            self._prev_visible = toolbar.isVisible()

        def eventFilter(self, obj, event):  # noqa: N802
            try:
                if event.type() == QEvent.Move:
                    area = window.toolBarArea(toolbar)
                    if area != self._prev_area:
                        self._prev_area = area
                        settings.setValue(SETTINGS_KEY_POS, _area_name(area))
                elif event.type() == QEvent.Hide:
                    if self._prev_visible:
                        self._prev_visible = False
                        settings.setValue(SETTINGS_KEY_VISIBLE, False)
                elif event.type() == QEvent.Show:
                    if not self._prev_visible:
                        self._prev_visible = True
                        settings.setValue(SETTINGS_KEY_VISIBLE, True)
            except Exception:
                pass
            return False

    saver = _PositionSaver()
    toolbar.installEventFilter(saver)
    toolbar._path_sweep_saver = saver


def setup(app) -> None:
    window = app.window

    toolbar = QToolBar(tr(TITLE), window)
    toolbar.setObjectName(TOOLBAR_OBJECT_NAME)
    toolbar.setWindowTitle(tr(TITLE))
    toolbar.setIconSize(QSize(20, 20))

    submenu = None
    add_menu = getattr(app, "add_menu", None)
    if callable(add_menu):
        try:
            submenu = add_menu(tr(TITLE))
        except Exception:
            submenu = None

    actions_for_theme = []

    for cmd in COMMANDS:
        if cmd.get("separator_before"):
            toolbar.addSeparator()
            if submenu is not None:
                submenu.addSeparator()

        spec = cmd["spec"]
        name = spec.get("name", "Sweep")
        icon_name = spec.get("icon", "")
        tip = tr(spec.get("tip", ""))
        icon = load_icon(icon_name, window)
        action = QAction(icon, tr(name), window)

        if tip:
            action.setToolTip(tip)
            action.setStatusTip(tip)

        handler = cmd.get("handler")
        if callable(handler):
            action.triggered.connect(
                lambda _checked=False, h=handler: h(app, {})
            )
        else:
            action.triggered.connect(
                lambda _checked=False, n=name: QMessageBox.information(
                    app.window,
                    tr(TITLE),
                    tr("{name}: not implemented yet.").format(name=n),
                )
            )

        toolbar.addAction(action)
        if submenu is not None:
            submenu.addAction(action)

        if icon_name:
            actions_for_theme.append((action, icon_name))

    _place_toolbar(window, toolbar)

    try:
        watch = _ThemeWatch(
            actions_for_theme,
            lambda acts: _refresh_icons(window, acts),
        )
        window.installEventFilter(watch)
        toolbar._path_sweep_watch = watch
    except Exception:
        pass