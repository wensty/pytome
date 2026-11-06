from __future__ import annotations

import json
import sys
from pathlib import Path

from PyQt6 import QtCore, QtGui, QtWidgets

from pytome.salty_skirt_optimizer import SaltySkirtReport

from ..common import CACHE_DATA_DIR, DB_DATA_DIR
from .compatibility_tab import CompatibilityTab
from .customer_tab import CustomerTab
from .dull_lowlander_tab import DullLowlanderTab
from .filter_tab import FilterTab
from .options_tab import OptionsTab
from .profit_tab import ProfitTab
from .salty_skirt_tab import SaltySkirtTab


class TomeApp(QtWidgets.QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Potion Craft - Alchemist's Tome")
        self.resize(1200, 900)

        self.db_path = str(DB_DATA_DIR / "tome.sqlite3")
        self.external_data_path = str(CACHE_DATA_DIR)
        self.last_results = []
        self.selector_dropdown_mode = "matrix_large"
        self.selector_icon_sizes: dict[str, int] = {
            "ingredients": 40,
            "salts": 72,
            "effects": 72,
            "bases": 72,
        }
        self.selector_text_sizes: dict[str, int] = {
            "ingredients": 12,
            "salts": 16,
            "effects": 16,
            "bases": 16,
        }
        self.selector_default_dropdown_mode = "matrix_large"
        self.selector_default_icon_sizes = dict(self.selector_icon_sizes)
        self.selector_default_text_sizes = dict(self.selector_text_sizes)
        self.query_main_text_pt = 12
        self.query_inline_icon_px = 16
        self.legendary_dropdown_icon_px = 54
        self.query_icon_view_icon_px = 36
        self.query_icon_page_size = 15
        self.compatibility_matrix_cell_px = 32
        self.dull_lowlander_icon_px = 36
        self.salty_skirt_header_height_px = 58
        self.salty_skirt_row_height_px = 40
        self.salty_skirt_divider_height_px = 28
        # "preset" | "salty_skirt" — how salt grains translate to material score (Options + material sort).
        self.salt_material_source = "preset"
        # "preset" | "salty_skirt" — how salt grains translate to gold (Options + price sort).
        self.salt_price_source = "preset"
        # "none" | "price" | "materials"
        self.query_result_sort = "none"
        self.salty_skirt_report = None
        self.salty_skirt_reports: dict[str, object] = {}
        # Salty Skirt MILP/LP objective: "materials" | "price"
        self.salty_skirt_objective = "materials"
        # Cost / material metrics for Query sort + icon view columns: "single" | "batch"
        self.recipe_production_scale = "single"
        self._option_listeners: list[object] = []
        self._option_listener_states: dict[object, str] = {}
        self._options_update_timer = QtCore.QTimer(self)
        self._options_update_timer.setSingleShot(True)
        self._options_update_timer.setInterval(150)
        self._options_update_timer.timeout.connect(self._flush_options_update)
        self._load_options_from_file()

        tabs = QtWidgets.QTabWidget()
        filter_tab = FilterTab(self)
        profit_tab = ProfitTab(self)
        compatibility_tab = CompatibilityTab(self)
        customer_tab = CustomerTab(self)
        dull_lowlander_tab = DullLowlanderTab(self)
        salty_skirt_tab = SaltySkirtTab(self)
        options_tab = OptionsTab(self)
        tabs.addTab(filter_tab, "Query")
        tabs.addTab(profit_tab, "Profit Calculator")
        tabs.addTab(compatibility_tab, "Compatibility")
        tabs.addTab(customer_tab, "Customers")
        tabs.addTab(dull_lowlander_tab, "Dull Lowlander")
        tabs.addTab(salty_skirt_tab, "Salty Skirt")
        options_idx = tabs.addTab(options_tab, "Options")
        tabs.setCurrentIndex(options_idx)
        self.setCentralWidget(tabs)
        self._option_listeners = [filter_tab, profit_tab, compatibility_tab, customer_tab, dull_lowlander_tab, salty_skirt_tab, options_tab]
        self._notify_option_listeners()

    def _notify_option_listeners(self) -> None:
        selector_keys = (
            "query_main_text_pt", "selector_dropdown_mode",
            "selector_icon_sizes", "selector_text_sizes",
        )
        dependencies = {
            FilterTab: selector_keys + ("legendary_dropdown_icon_px", "query_result_sort"),
            ProfitTab: selector_keys,
            CustomerTab: selector_keys,
            CompatibilityTab: ("compatibility_matrix_cell_px",),
            DullLowlanderTab: ("query_main_text_pt", "dull_lowlander_icon_px"),
            SaltySkirtTab: (
                "query_main_text_pt", "salty_skirt_header_height_px",
                "salty_skirt_row_height_px", "salty_skirt_divider_height_px",
                "salty_skirt_objective",
            ),
        }
        for listener in self._option_listeners:
            keys = dependencies.get(type(listener))
            if keys is not None:
                state = json.dumps([self.db_path, *[getattr(self, key) for key in keys]], sort_keys=True)
                if self._option_listener_states.get(listener) == state:
                    continue
                self._option_listener_states[listener] = state
            apply_options = getattr(listener, "apply_options", None)
            if callable(apply_options):
                apply_options()

    def _queue_options_update(self) -> None:
        # Keep model values current; coalesce disk writes and expensive widget rebuilds.
        self._options_update_timer.start()

    def _flush_options_update(self) -> None:
        self._options_update_timer.stop()
        self._save_options_to_file()
        self._notify_option_listeners()

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        if self._options_update_timer.isActive():
            self._flush_options_update()
        super().closeEvent(event)

    def _options_file_path(self) -> Path:
        return Path(self.db_path).parent / "pytome_options.json"

    def _load_options_from_file(self) -> None:
        path = self._options_file_path()
        if not path.exists():
            return
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(payload, dict):
            return
        mode = str(payload.get("selector_dropdown_mode", "")).strip()
        if mode in {"matrix_large", "list_small"}:
            self.selector_dropdown_mode = mode
        else:
            # Backward compatibility for old boolean option.
            use_icons = bool(payload.get("use_icon_selectors", True))
            self.selector_dropdown_mode = "matrix_large" if use_icons else "list_small"
        icon_payload = payload.get("selector_icon_sizes", {})
        if isinstance(icon_payload, dict):
            for folder in self.selector_icon_sizes:
                value = icon_payload.get(folder)
                if isinstance(value, int):
                    self.selector_icon_sizes[folder] = max(12, min(96, value))
        text_payload = payload.get("selector_text_sizes", {})
        if isinstance(text_payload, dict):
            for folder in self.selector_text_sizes:
                value = text_payload.get(folder)
                if isinstance(value, int):
                    self.selector_text_sizes[folder] = max(1, min(24, value))
        default_mode = str(payload.get("selector_default_dropdown_mode", "")).strip()
        if default_mode in {"matrix_large", "list_small"}:
            self.selector_default_dropdown_mode = default_mode
        default_icon_payload = payload.get("selector_default_icon_sizes", {})
        if isinstance(default_icon_payload, dict):
            for folder in self.selector_default_icon_sizes:
                value = default_icon_payload.get(folder)
                if isinstance(value, int):
                    self.selector_default_icon_sizes[folder] = max(12, min(96, value))
        default_text_payload = payload.get("selector_default_text_sizes", {})
        if isinstance(default_text_payload, dict):
            for folder in self.selector_default_text_sizes:
                value = default_text_payload.get(folder)
                if isinstance(value, int):
                    self.selector_default_text_sizes[folder] = max(1, min(24, value))

        def _safe_int(value: object, fallback: int) -> int:
            if isinstance(value, bool):
                return int(value)
            if isinstance(value, int):
                return value
            if isinstance(value, float):
                try:
                    return int(value)
                except (ValueError, OverflowError):
                    return fallback
            if isinstance(value, str):
                raw = value.strip()
                if not raw:
                    return fallback
                try:
                    return int(raw)
                except ValueError:
                    return fallback
            return fallback

        raw_main_pt = payload.get("main_text_pt") or payload.get("query_main_text_pt")
        self.query_main_text_pt = max(8, min(24, _safe_int(raw_main_pt, self.query_main_text_pt)))
        self.query_inline_icon_px = max(12, min(96, _safe_int(payload.get("query_inline_icon_px"), self.query_inline_icon_px)))
        raw_legendary = payload.get("legendary_dropdown_icon_px") or payload.get("query_potion_icon_px")
        self.legendary_dropdown_icon_px = max(12, min(96, _safe_int(raw_legendary, self.legendary_dropdown_icon_px)))
        self.query_icon_view_icon_px = max(12, min(96, _safe_int(payload.get("query_icon_view_icon_px"), self.query_icon_view_icon_px)))
        self.query_icon_page_size = max(1, min(200, _safe_int(payload.get("query_icon_page_size"), self.query_icon_page_size)))
        self.compatibility_matrix_cell_px = max(16, min(96, _safe_int(payload.get("compatibility_matrix_cell_px"), self.compatibility_matrix_cell_px)))
        self.dull_lowlander_icon_px = max(16, min(96, _safe_int(payload.get("dull_lowlander_icon_px"), self.dull_lowlander_icon_px)))
        self.salty_skirt_header_height_px = max(36, min(96, _safe_int(payload.get("salty_skirt_header_height_px"), self.salty_skirt_header_height_px)))
        self.salty_skirt_row_height_px = max(24, min(72, _safe_int(payload.get("salty_skirt_row_height_px"), self.salty_skirt_row_height_px)))
        self.salty_skirt_divider_height_px = max(20, min(56, _safe_int(payload.get("salty_skirt_divider_height_px"), self.salty_skirt_divider_height_px)))
        sms = str(payload.get("salt_material_source", "") or "").strip().lower()
        if sms in {"preset", "salty_skirt"}:
            self.salt_material_source = sms
        sps = str(payload.get("salt_price_source", "") or "").strip().lower()
        if sps in {"preset", "salty_skirt"}:
            self.salt_price_source = sps
        qrs = str(payload.get("query_result_sort", "") or "").strip().lower()
        if qrs in {"none", "price", "materials"}:
            self.query_result_sort = qrs
        rps = str(payload.get("recipe_production_scale", "") or "").strip().lower()
        if rps in {"single", "batch"}:
            self.recipe_production_scale = rps
        sso = str(payload.get("salty_skirt_objective", "") or "").strip().lower()
        if sso in {"materials", "price"}:
            self.salty_skirt_objective = sso
        self._sync_salty_skirt_material_scalars()
        self._sync_salty_skirt_gold_per_grain()

    def _save_options_to_file(self) -> None:
        path = self._options_file_path()
        payload = {
            "selector_dropdown_mode": self.selector_dropdown_mode,
            "selector_icon_sizes": self.selector_icon_sizes,
            "selector_text_sizes": self.selector_text_sizes,
            "selector_default_dropdown_mode": self.selector_default_dropdown_mode,
            "selector_default_icon_sizes": self.selector_default_icon_sizes,
            "selector_default_text_sizes": self.selector_default_text_sizes,
            "query_main_text_pt": self.query_main_text_pt,
            "query_inline_icon_px": self.query_inline_icon_px,
            "legendary_dropdown_icon_px": self.legendary_dropdown_icon_px,
            "query_icon_view_icon_px": self.query_icon_view_icon_px,
            "query_icon_page_size": self.query_icon_page_size,
            "compatibility_matrix_cell_px": self.compatibility_matrix_cell_px,
            "dull_lowlander_icon_px": self.dull_lowlander_icon_px,
            "salty_skirt_header_height_px": self.salty_skirt_header_height_px,
            "salty_skirt_row_height_px": self.salty_skirt_row_height_px,
            "salty_skirt_divider_height_px": self.salty_skirt_divider_height_px,
            "salt_material_source": self.salt_material_source,
            "salt_price_source": self.salt_price_source,
            "query_result_sort": self.query_result_sort,
            "recipe_production_scale": self.recipe_production_scale,
            "salty_skirt_objective": self.salty_skirt_objective,
        }
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload, ensure_ascii=True, indent=2), encoding="utf-8")
        except OSError:
            return

    def set_selector_dropdown_mode(self, mode: str) -> None:
        if mode not in {"matrix_large", "list_small"}:
            return
        self.selector_dropdown_mode = mode
        self._queue_options_update()

    def set_selector_icon_size(self, folder: str, value: int) -> None:
        if folder not in self.selector_icon_sizes:
            return
        self.selector_icon_sizes[folder] = max(12, min(96, int(value)))
        self._queue_options_update()

    def set_selector_text_size(self, folder: str, value: int) -> None:
        if folder not in self.selector_text_sizes:
            return
        self.selector_text_sizes[folder] = max(1, min(24, int(value)))
        self._queue_options_update()

    def save_current_as_defaults(self) -> None:
        self.selector_default_dropdown_mode = self.selector_dropdown_mode
        self.selector_default_icon_sizes = dict(self.selector_icon_sizes)
        self.selector_default_text_sizes = dict(self.selector_text_sizes)
        self._queue_options_update()

    def restore_default_selector_config(self) -> None:
        self.selector_dropdown_mode = self.selector_default_dropdown_mode
        self.selector_icon_sizes = dict(self.selector_default_icon_sizes)
        self.selector_text_sizes = dict(self.selector_default_text_sizes)
        self._queue_options_update()

    def set_query_main_text_pt(self, value: int) -> None:
        self.query_main_text_pt = max(8, min(24, int(value)))
        self._queue_options_update()

    def set_query_inline_icon_px(self, value: int) -> None:
        self.query_inline_icon_px = max(12, min(96, int(value)))
        self._queue_options_update()

    def set_legendary_dropdown_icon_px(self, value: int) -> None:
        self.legendary_dropdown_icon_px = max(12, min(96, int(value)))
        self._queue_options_update()

    def set_query_icon_view_icon_px(self, value: int) -> None:
        self.query_icon_view_icon_px = max(12, min(96, int(value)))
        self._queue_options_update()

    def set_query_icon_page_size(self, value: int) -> None:
        self.query_icon_page_size = max(1, min(200, int(value)))
        self._queue_options_update()

    def set_compatibility_matrix_cell_px(self, value: int) -> None:
        self.compatibility_matrix_cell_px = max(16, min(96, int(value)))
        self._queue_options_update()

    def set_dull_lowlander_icon_px(self, value: int) -> None:
        self.dull_lowlander_icon_px = max(16, min(96, int(value)))
        self._queue_options_update()

    def set_salty_skirt_header_height_px(self, value: int) -> None:
        self.salty_skirt_header_height_px = max(36, min(96, int(value)))
        self._queue_options_update()

    def set_salty_skirt_row_height_px(self, value: int) -> None:
        self.salty_skirt_row_height_px = max(24, min(72, int(value)))
        self._queue_options_update()

    def set_salty_skirt_divider_height_px(self, value: int) -> None:
        self.salty_skirt_divider_height_px = max(20, min(56, int(value)))
        self._queue_options_update()

    def set_salt_material_source(self, value: str) -> None:
        if value not in {"preset", "salty_skirt"}:
            return
        self.salt_material_source = value
        self._sync_salty_skirt_material_scalars()
        self._queue_options_update()

    def set_salt_price_source(self, value: str) -> None:
        if value not in {"preset", "salty_skirt"}:
            return
        self.salt_price_source = value
        self._sync_salty_skirt_gold_per_grain()
        self._queue_options_update()

    def set_query_result_sort(self, value: str) -> None:
        if value not in {"none", "price", "materials"}:
            return
        self.query_result_sort = value
        self._save_options_to_file()

    def set_recipe_production_scale(self, value: str) -> None:
        if value not in {"single", "batch"}:
            return
        self.recipe_production_scale = value
        self._queue_options_update()

    def set_salty_skirt_objective(self, value: str) -> None:
        if value not in {"materials", "price"}:
            return
        self.salty_skirt_objective = value
        self._save_options_to_file()

    def _salty_skirt_report_for(self, objective: str):
        reports = getattr(self, "salty_skirt_reports", {}) or {}
        if objective in reports:
            return reports[objective]
        last = self.salty_skirt_report
        if last is not None and str(getattr(last, "objective", "")) == objective:
            return last
        return None

    def _sync_salty_skirt_material_scalars(self) -> None:
        from ..ingredients import set_salty_skirt_material_scalar_per_grain
        from ..salty_skirt_optimizer import ingredient_material_scalar_per_grain_from_report

        report = self._salty_skirt_report_for("materials")
        if self.salt_material_source == "salty_skirt" and report is not None:
            set_salty_skirt_material_scalar_per_grain(ingredient_material_scalar_per_grain_from_report(report))
        else:
            set_salty_skirt_material_scalar_per_grain(None)

    def _sync_salty_skirt_gold_per_grain(self) -> None:
        from ..ingredients import set_salty_skirt_gold_per_grain
        from ..salty_skirt_optimizer import gold_per_grain_from_report

        report = self._salty_skirt_report_for("price")
        if self.salt_price_source == "salty_skirt" and report is not None:
            set_salty_skirt_gold_per_grain(gold_per_grain_from_report(report))
        else:
            set_salty_skirt_gold_per_grain(None)

    def apply_salty_skirt_report(self, report: SaltySkirtReport) -> None:
        """Store a Salty Skirt solve (by objective) and refresh salt→material / salt→gold tables."""
        self.salty_skirt_report = report
        objective = str(getattr(report, "objective", "materials"))
        if objective in {"materials", "price"}:
            self.salty_skirt_reports[objective] = report
        self._sync_salty_skirt_material_scalars()
        self._sync_salty_skirt_gold_per_grain()

    def set_db_path(self, value: str) -> None:
        value = value.strip()
        if not value:
            return
        if self._options_update_timer.isActive():
            self._flush_options_update()
        self.db_path = value
        self.salty_skirt_report = None
        self.salty_skirt_reports = {}
        self._load_options_from_file()
        self._notify_option_listeners()


def main() -> None:
    app = QtWidgets.QApplication(sys.argv)
    app.setStyle("Fusion")
    window = TomeApp()
    window.show()
    sys.exit(app.exec())
