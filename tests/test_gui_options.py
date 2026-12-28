"""Run with PYTHONPATH=src python -m unittest discover -s tests -v."""
import json
import gzip
import pickle
import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import _support  # Initialize isolated caches before importing the app.

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6 import QtCore, QtGui, QtTest, QtWidgets


class GuiOptionsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pytome.gui import app as app_module
        cls.module = app_module
        cls.qt = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        cls.qt.setStyle("Fusion")

    def setUp(self):
        self.data = tempfile.TemporaryDirectory()
        self.addCleanup(self.data.cleanup)
        directory = patch.object(self.module, "DB_DATA_DIR", Path(self.data.name))
        directory.start()
        self.addCleanup(directory.stop)
        self.window = self.module.TomeApp()
        self.query = self.window._option_listeners[0]

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.qt.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)

    def test_compatibility_columns_exclude_selected_effects(self):
        from pytome.effects import Effects

        tab = self.window._option_listeners[2]
        for effect in (Effects.Healing, Effects.Frost):
            tab.checkbox_map[tab.ordered_effects.index(effect)].click()
        highlighted = {effect for effect, label in zip(tab.ordered_effects, tab.top_icon_labels) if label.styleSheet()}
        self.assertEqual(len(highlighted), 12)
        self.assertIn(Effects.Light, highlighted)
        self.assertNotIn(Effects.Frost, highlighted)

    def test_profit_tab_displays_separate_offer_and_settlement(self):
        tab = self.window._option_listeners[1]
        tab.profit_difficulty.setCurrentText("Classic")
        tab.profit_recipe_effects.setText("Fire:2")
        tab.profit_required_effects.setText("Fire")
        for field in (tab.profit_trading, tab.profit_potion_promotion, tab.profit_sold_yesterday, tab.profit_popularity):
            field.setText("0")
        with patch.object(QtWidgets.QMessageBox, "warning") as warning:
            tab._calculate_profit()
            warning.assert_not_called()
        self.assertIn("42.7500 G", tab.profit_output.text())
        self.assertIn("42 G", tab.profit_output.text())
        tab.profit_base.setCurrentText("Water")
        tab.profit_exclude_ingredient.setCurrentIndex(0)
        tab.apply_options()
        self.assertEqual(tab.profit_base.currentData(), "Water")
        self.assertFalse(tab.profit_not_base.currentData())
        with patch.object(QtWidgets.QMessageBox, "warning") as warning:
            tab._calculate_profit()
            warning.assert_not_called()
        self.assertIn("128.2500 G", tab.profit_output.text())

    def test_separate_haggle_levels_and_sale_only(self):
        tab = self.window._option_listeners[1]
        tab.profit_difficulty.setCurrentText("Classic")
        tab.profit_recipe_effects.setText("Healing:3")
        tab.profit_required_effects.setText("Healing")
        tab.profit_recipe_ingredients.setText("Healers Heather:1")
        for field in (tab.profit_trading, tab.profit_potion_promotion, tab.profit_sold_yesterday, tab.profit_popularity):
            field.setText("0")
        tab.profit_sell_haggle.setCurrentIndex(3)
        with patch.object(QtWidgets.QMessageBox, "warning") as warning:
            tab._calculate_profit()
            self.assertIn("Single sale: 35 G", tab.profit_output.text())
            self.assertNotIn("Net profit", tab.profit_output.text())
            self.assertTrue(tab.profit_buy_haggle.isHidden())
            tab.profit_sale_only.setChecked(False)
            self.assertFalse(tab.profit_buy_haggle.isHidden())
            tab.profit_buy_haggle.setCurrentIndex(5)
            tab._calculate_profit()
            warning.assert_not_called()
            self.assertIn("Net profit: -5.00 G", tab.profit_output.text())

    def test_continuous_changes_save_and_refresh_once(self):
        with patch.object(self.window, "_save_options_to_file") as save, \
             patch.object(self.query, "apply_options", wraps=self.query.apply_options) as refresh:
            for value in range(12, 97):
                self.window.set_legendary_dropdown_icon_px(value)
            self.assertEqual(self.window.legendary_dropdown_icon_px, 96)
            save.assert_not_called()
            refresh.assert_not_called()
            QtTest.QTest.qWait(220)
            save.assert_called_once()
            refresh.assert_called_once()

    def test_unrelated_tabs_and_unchanged_values_skip_refresh(self):
        compatibility = self.window._option_listeners[2]
        with patch.object(compatibility, "apply_options") as refresh:
            self.window.set_legendary_dropdown_icon_px(80)
            self.window._flush_options_update()
            refresh.assert_not_called()
        with patch.object(self.query, "apply_options") as refresh:
            self.window.set_legendary_dropdown_icon_px(80)
            self.window._flush_options_update()
            refresh.assert_not_called()

    def test_close_saves_pending_value(self):
        self.window.set_legendary_dropdown_icon_px(73)
        self.window.close()
        payload = json.loads(self.window._options_file_path().read_text(encoding="utf-8"))
        self.assertEqual(payload["legendary_dropdown_icon_px"], 73)
        self.assertFalse(self.window._options_update_timer.isActive())

    def test_relevant_tab_still_refreshes(self):
        compatibility = self.window._option_listeners[2]
        with patch.object(compatibility, "apply_options", wraps=compatibility.apply_options) as refresh:
            self.window.set_compatibility_matrix_cell_px(65)
            self.window._flush_options_update()
            refresh.assert_called_once()

    def test_selector_change_reuses_legendary_icons(self):
        with patch.object(self.query, "_build_potion_group_icon") as build:
            self.window.set_selector_icon_size("ingredients", 61)
            self.window._flush_options_update()
            build.assert_not_called()

    def test_database_switch_saves_pending_settings_to_old_location(self):
        old_options = self.window._options_file_path()
        self.window.set_legendary_dropdown_icon_px(67)
        new_db = old_options.parent / "other" / "tome.sqlite3"
        self.window.set_db_path(str(new_db))
        payload = json.loads(old_options.read_text(encoding="utf-8"))
        self.assertEqual(payload["legendary_dropdown_icon_px"], 67)
        self.assertFalse(self.window._options_update_timer.isActive())
        self.assertFalse(self.window._options_file_path().exists())

    def test_invalid_settings_files_do_not_crash(self):
        for payload in ([], None, 7, {"query_main_text_pt": float("nan")}, {"query_main_text_pt": float("inf")}):
            with self.subTest(payload=payload):
                self.window._options_file_path().write_text(json.dumps(payload), encoding="utf-8")
                self.window._load_options_from_file()
                self.assertGreaterEqual(self.window.query_main_text_pt, 8)
        self.window._options_file_path().write_bytes(b"\xff\xfe")
        self.window._load_options_from_file()

    def test_dull_cache_rejects_changed_database_and_malformed_payload(self):
        from _support import recipe
        from pytome.recipe_database import add_recipe
        tab = self.window._option_listeners[4]
        tab._save_cache()
        self.assertTrue(tab._load_cache())
        add_recipe(recipe(), Path(self.window.db_path))
        self.assertFalse(tab._load_cache())
        with gzip.open(tab._cache_path(), "wb") as stream:
            pickle.dump([], stream)
        self.assertFalse(tab._load_cache())

    def test_dropdown_rows_fit_icons_in_both_modes(self):
        combo = self.query.potion_select
        combo.setCurrentIndex(min(3, combo.count() - 1))
        key = combo.currentData()
        for mode in ("matrix_large", "list_small", "matrix_large"):
            for size in (12, 54, 96):
                with self.subTest(mode=mode, size=size):
                    self.window.set_selector_dropdown_mode(mode)
                    self.window.set_legendary_dropdown_icon_px(size)
                    self.window._flush_options_update()
                    self.assertEqual(combo.currentData(), key)
                    view = combo.view()
                    view.doItemsLayout()
                    previous = None
                    for row in range(combo.count()):
                        index = combo.model().index(row, 0)
                        rect = view.visualRect(index)
                        self.assertGreaterEqual(rect.height(), size + 6)
                        if previous is not None:
                            self.assertGreater(rect.top(), previous.bottom())
                        previous = rect

    def test_delegate_never_paints_outside_row(self):
        from pytome.gui.filter_tab import _LegendaryDropdownDelegate, _LEGENDARY_DROPDOWN_ICON_ROLE
        model = QtGui.QStandardItemModel()
        item = QtGui.QStandardItem()
        icon = QtGui.QPixmap(500, 96)
        icon.fill(QtCore.Qt.GlobalColor.red)
        item.setData(QtGui.QIcon(icon), _LEGENDARY_DROPDOWN_ICON_ROLE)
        model.appendRow(item)
        canvas = QtGui.QImage(120, 120, QtGui.QImage.Format.Format_ARGB32)
        canvas.fill(QtCore.Qt.GlobalColor.transparent)
        option = QtWidgets.QStyleOptionViewItem()
        option.rect = QtCore.QRect(10, 40, 100, 20)
        painter = QtGui.QPainter(canvas)
        _LegendaryDropdownDelegate(96).paint(painter, option, model.index(0, 0))
        painter.end()
        for y in range(canvas.height()):
            for x in range(canvas.width()):
                if not option.rect.contains(x, y):
                    self.assertEqual(canvas.pixelColor(x, y).alpha(), 0)


if __name__ == "__main__":
    unittest.main()
