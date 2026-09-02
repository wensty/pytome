from __future__ import annotations

from pathlib import Path

from PyQt6 import QtCore, QtGui, QtWidgets

from ..effects import Effects, PotionBases
from ..ingredients import Ingredients, Salts
from ..salty_skirt_optimizer import (
    OBJECTIVE_MATERIALS,
    OrderRecipeChoice,
    SaltySkirtReport,
    build_salty_skirt_report,
    cache_path,
    ingredient_objective_weights,
    weighted_ingredient_total,
)
from .icons import IconCache


class SkirtSolveThread(QtCore.QThread):
    succeeded = QtCore.pyqtSignal(object)
    failed = QtCore.pyqtSignal(str)

    def __init__(self, db_path: Path, max_iter: int | None, force_refresh: bool, objective: str) -> None:
        super().__init__()
        self._db_path = db_path
        self._max_iter = max_iter
        self._force_refresh = force_refresh
        self._objective = objective

    def run(self) -> None:
        try:
            report = build_salty_skirt_report(
                self._db_path,
                max_iterations=self._max_iter,
                force_refresh=self._force_refresh,
                objective=self._objective,
            )
            self.succeeded.emit(report)
        except Exception as exc:
            self.failed.emit(str(exc))


class SaltySkirtTab(QtWidgets.QWidget):
    def __init__(self, app) -> None:
        super().__init__()
        self.app = app
        self.icon_cache = IconCache()
        self._report: SaltySkirtReport | None = None
        self._reports: dict[str, SaltySkirtReport] = {}
        self._solve_thread: SkirtSolveThread | None = None
        self._pending_run_mode = "cache"
        self._build_ui()

    def _main_text_pt(self) -> int:
        return max(8, min(24, getattr(self.app, "query_main_text_pt", 12)))

    def _header_height(self) -> int:
        return max(36, min(96, getattr(self.app, "salty_skirt_header_height_px", 58)))

    def _row_height(self) -> int:
        return max(24, min(72, getattr(self.app, "salty_skirt_row_height_px", 40)))

    def _divider_height(self) -> int:
        return max(20, min(56, getattr(self.app, "salty_skirt_divider_height_px", 28)))

    def _divider_text_pt(self) -> int:
        return max(8, min(14, (self._divider_height() * 3) // 12))

    def _header_icon_px(self) -> int:
        return max(16, min(48, self._header_height() - 6))

    def _header_text_pt(self) -> int:
        return max(9, min(16, (self._header_height() * 3) // 12))

    def _row_icon_px(self) -> int:
        return max(12, min(36, self._row_height() - 6))

    def _row_text_pt(self) -> int:
        return max(9, min(16, (self._row_height() * 3) // 12))

    def _apply_main_text_style(self) -> None:
        pt = self._main_text_pt()
        font = QtGui.QFont()
        font.setPointSize(pt)
        for w in (
            self.target_salt_select,
            self.objective_combo,
            self.max_iter_edit,
            self.cache_btn,
            self.force_btn,
            self.status_label,
        ):
            w.setFont(font)
        for label in self.findChildren(QtWidgets.QLabel):
            if label.parent() is self:
                label.setFont(font)
        for box in self.findChildren(QtWidgets.QGroupBox):
            box.setFont(font)

    def _make_table(self) -> QtWidgets.QTableWidget:
        table = QtWidgets.QTableWidget()
        table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setWordWrap(False)
        table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        table.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        table.setShowGrid(True)
        table.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table.setSizeAdjustPolicy(QtWidgets.QAbstractScrollArea.SizeAdjustPolicy.AdjustIgnored)
        v_header = table.verticalHeader()
        if v_header is not None:
            v_header.setVisible(False)
        h_header = table.horizontalHeader()
        if h_header is not None:
            h_header.setVisible(False)
        return table

    def _install_frozen_grid(
        self,
        grid: QtWidgets.QGridLayout,
        left_header: QtWidgets.QTableWidget,
        right_header: QtWidgets.QTableWidget,
        left_body: QtWidgets.QTableWidget,
        right_body: QtWidgets.QTableWidget,
        h_scroll: QtWidgets.QScrollBar,
        v_scroll: QtWidgets.QScrollBar | None,
    ) -> None:
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(0)
        grid.setColumnStretch(0, 0)
        grid.setColumnStretch(1, 1)
        grid.setRowStretch(0, 0)
        grid.setRowStretch(1, 1)
        grid.addWidget(left_header, 0, 0)
        grid.addWidget(right_header, 0, 1)
        grid.addWidget(left_body, 1, 0)
        grid.addWidget(right_body, 1, 1)
        if v_scroll is not None:
            grid.addWidget(v_scroll, 0, 2, 2, 1)
        grid.addWidget(h_scroll, 2, 0, 1, 2)

        left_header.setSizePolicy(QtWidgets.QSizePolicy.Policy.Fixed, QtWidgets.QSizePolicy.Policy.Fixed)
        left_body.setSizePolicy(QtWidgets.QSizePolicy.Policy.Fixed, QtWidgets.QSizePolicy.Policy.Expanding)
        right_header.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        right_body.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Expanding)

        body_h = right_body.horizontalScrollBar()
        header_h = right_header.horizontalScrollBar()
        if body_h is not None and header_h is not None:
            body_h.valueChanged.connect(header_h.setValue)
            header_h.valueChanged.connect(body_h.setValue)
            body_h.valueChanged.connect(h_scroll.setValue)
            h_scroll.valueChanged.connect(body_h.setValue)

            def _sync_h_range(minimum: int, maximum: int, bar: QtWidgets.QScrollBar = body_h) -> None:
                h_scroll.setRange(minimum, maximum)
                h_scroll.setPageStep(bar.pageStep())
                h_scroll.setVisible(maximum > minimum)

            body_h.rangeChanged.connect(_sync_h_range)
        h_scroll.setVisible(False)

        if v_scroll is not None:
            left_v = left_body.verticalScrollBar()
            right_v = right_body.verticalScrollBar()
            if left_v is not None and right_v is not None:
                left_v.valueChanged.connect(right_v.setValue)
                right_v.valueChanged.connect(left_v.setValue)
                right_v.valueChanged.connect(v_scroll.setValue)
                v_scroll.valueChanged.connect(right_v.setValue)

                def _sync_v_range(minimum: int, maximum: int, bar: QtWidgets.QScrollBar = right_v) -> None:
                    v_scroll.setRange(minimum, maximum)
                    v_scroll.setPageStep(bar.pageStep())

                right_v.rangeChanged.connect(_sync_v_range)

    def _style_frozen_tables(
        self,
        tables: tuple[QtWidgets.QTableWidget, ...],
        *,
        header_tables: tuple[QtWidgets.QTableWidget, ...],
        body_tables: tuple[QtWidgets.QTableWidget, ...],
        body_alternating: bool,
    ) -> None:
        h_px = self._header_height()
        r_px = self._row_height()
        font = QtGui.QFont()
        font.setPointSize(self._row_text_pt())
        for table in tables:
            table.setFont(font)
            v_header = table.verticalHeader()
            if v_header is not None:
                v_header.setDefaultSectionSize(r_px)
        for table in header_tables:
            table.setIconSize(QtCore.QSize(self._header_icon_px(), self._header_icon_px()))
            table.setFixedHeight(h_px)
            table.setRowCount(1)
            if table.rowCount() > 0:
                table.setRowHeight(0, h_px)
        for table in body_tables:
            table.setAlternatingRowColors(body_alternating)

    def _build_ui(self) -> None:
        layout = QtWidgets.QVBoxLayout(self)

        controls = QtWidgets.QHBoxLayout()
        controls.addWidget(QtWidgets.QLabel("Target salt"))
        self.target_salt_select = QtWidgets.QComboBox()
        self.target_salt_select.addItems([salt.salt_name for salt in Salts])
        controls.addWidget(self.target_salt_select)
        controls.addWidget(QtWidgets.QLabel("Objective"))
        self.objective_combo = QtWidgets.QComboBox()
        self.objective_combo.addItem("Materials (count)", "materials")
        self.objective_combo.addItem("Price (shop gold)", "price")
        self.objective_combo.setToolTip(
            "Minimize a non-negative linear function of the herb table.\n"
            "Materials: weight 1 per herb. Price: shop gold per herb.\n"
            "Each objective has its own cache file."
        )
        controls.addWidget(self.objective_combo)
        controls.addWidget(QtWidgets.QLabel("Max iterations"))
        self.max_iter_edit = QtWidgets.QLineEdit("")
        self.max_iter_edit.setPlaceholderText("unlimited")
        self.max_iter_edit.setFixedWidth(120)
        controls.addWidget(self.max_iter_edit)
        self.cache_btn = QtWidgets.QPushButton("Load Cache")
        self.force_btn = QtWidgets.QPushButton("Recompute")
        controls.addWidget(self.cache_btn)
        controls.addWidget(self.force_btn)
        controls.addStretch(1)
        layout.addLayout(controls)

        self.status_label = QtWidgets.QLabel("No optimization result yet.")
        layout.addWidget(self.status_label)

        summary_box = QtWidgets.QGroupBox("Order Summary (per batch order)")
        summary_grid = QtWidgets.QGridLayout(summary_box)
        self.summary_left_header = self._make_table()
        self.summary_right_header = self._make_table()
        self.summary_left = self._make_table()
        self.summary_right = self._make_table()
        self.summary_h_scroll = QtWidgets.QScrollBar(QtCore.Qt.Orientation.Horizontal)
        self._install_frozen_grid(
            summary_grid,
            self.summary_left_header,
            self.summary_right_header,
            self.summary_left,
            self.summary_right,
            self.summary_h_scroll,
            None,
        )
        self.summary_left.setSizePolicy(QtWidgets.QSizePolicy.Policy.Fixed, QtWidgets.QSizePolicy.Policy.Fixed)
        self.summary_right.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        layout.addWidget(summary_box)

        detail_box = QtWidgets.QGroupBox("Selected Salt Recipe List")
        detail_grid = QtWidgets.QGridLayout(detail_box)
        self.detail_left_header = self._make_table()
        self.detail_right_header = self._make_table()
        self.detail_left = self._make_table()
        self.detail_right = self._make_table()
        self.detail_h_scroll = QtWidgets.QScrollBar(QtCore.Qt.Orientation.Horizontal)
        self.detail_v_scroll = QtWidgets.QScrollBar(QtCore.Qt.Orientation.Vertical)
        self._install_frozen_grid(
            detail_grid,
            self.detail_left_header,
            self.detail_right_header,
            self.detail_left,
            self.detail_right,
            self.detail_h_scroll,
            self.detail_v_scroll,
        )
        layout.addWidget(detail_box, 1)

        self._apply_table_metrics()
        self.cache_btn.clicked.connect(self._load_cache)
        self.force_btn.clicked.connect(self._force_update)
        self.target_salt_select.currentIndexChanged.connect(self._refresh_selected_details)
        self.objective_combo.currentIndexChanged.connect(self._on_objective_changed)
        self._sync_objective_combo()
        self._update_cache_button_style()

    def _apply_table_metrics(self) -> None:
        self._style_frozen_tables(
            (
                self.summary_left_header,
                self.summary_right_header,
                self.summary_left,
                self.summary_right,
            ),
            header_tables=(self.summary_left_header, self.summary_right_header),
            body_tables=(self.summary_left, self.summary_right),
            body_alternating=True,
        )
        self._style_frozen_tables(
            (
                self.detail_left_header,
                self.detail_right_header,
                self.detail_left,
                self.detail_right,
            ),
            header_tables=(self.detail_left_header, self.detail_right_header),
            body_tables=(self.detail_left, self.detail_right),
            body_alternating=True,
        )

    def _force_update(self) -> None:
        self._calculate(force_refresh=True, run_mode="force")

    def _load_cache(self) -> None:
        self._calculate(force_refresh=False, run_mode="cache")

    def apply_options(self) -> None:
        self._apply_main_text_style()
        self._apply_table_metrics()
        self._sync_objective_combo()
        self._update_cache_button_style()
        if self._report is not None:
            self._refresh_tables(run_mode="cache" if self._report.from_cache else "force")
            self._refresh_selected_details()

    def _selected_objective(self) -> str:
        return str(self.objective_combo.currentData() or getattr(self.app, "salty_skirt_objective", OBJECTIVE_MATERIALS))

    def _sync_objective_combo(self) -> None:
        mode = str(getattr(self.app, "salty_skirt_objective", OBJECTIVE_MATERIALS))
        self.objective_combo.blockSignals(True)
        idx = self.objective_combo.findData(mode)
        if idx >= 0:
            self.objective_combo.setCurrentIndex(idx)
        self.objective_combo.blockSignals(False)

    def _on_objective_changed(self, index: int) -> None:
        mode = str(self.objective_combo.itemData(index) or OBJECTIVE_MATERIALS)
        self.app.set_salty_skirt_objective(mode)
        self._show_objective(mode)

    def _clear_result_tables(self) -> None:
        for table in (
            self.summary_left,
            self.summary_right,
            self.detail_left,
            self.detail_right,
        ):
            table.clearSpans()
            table.setRowCount(0)
        self.summary_h_scroll.setVisible(False)
        self.detail_h_scroll.setVisible(False)

    def _show_objective(self, mode: str) -> None:
        self._update_cache_button_style()
        report = self._reports.get(mode)
        self._report = report
        if report is None:
            self._clear_result_tables()
            self.status_label.setText("No optimization result yet for this objective. Load cache or recompute.")
            return
        self.app.apply_salty_skirt_report(report)
        self._refresh_tables(run_mode="cache" if report.from_cache else "force")
        self._refresh_selected_details()

    def _update_cache_button_style(self) -> None:
        path = cache_path(Path(self.app.db_path), self._selected_objective())
        if path.exists():
            self.cache_btn.setStyleSheet("background-color: #c6f6c6;")
        else:
            self.cache_btn.setStyleSheet("background-color: #ffd6d6;")

    def _calculate(self, force_refresh: bool, run_mode: str) -> None:
        if self._solve_thread is not None and self._solve_thread.isRunning():
            QtWidgets.QMessageBox.information(self, "Salty Skirt", "A solve is already running in the background.")
            return
        max_iter: int | None = None
        raw = self.max_iter_edit.text().strip()
        if raw:
            try:
                parsed = int(raw)
            except ValueError:
                QtWidgets.QMessageBox.warning(self, "Salty Skirt", "Max iterations must be an integer.")
                return
            if parsed <= 0:
                QtWidgets.QMessageBox.warning(self, "Salty Skirt", "Max iterations must be > 0.")
                return
            max_iter = parsed

        self._pending_run_mode = run_mode
        self.status_label.setText("Solving in background… (UI stays responsive)")
        self.cache_btn.setEnabled(False)
        self.force_btn.setEnabled(False)
        self.objective_combo.setEnabled(False)

        self._solve_thread = SkirtSolveThread(Path(self.app.db_path), max_iter, force_refresh, self._selected_objective())
        self._solve_thread.succeeded.connect(self._on_skirt_solve_finished)
        self._solve_thread.failed.connect(self._on_skirt_solve_failed)
        self._solve_thread.finished.connect(self._on_skirt_thread_finished)
        self._solve_thread.start()

    def _on_skirt_solve_finished(self, report: object) -> None:
        if not isinstance(report, SaltySkirtReport):
            return
        objective = str(getattr(report, "objective", OBJECTIVE_MATERIALS))
        self._reports[objective] = report
        self._update_cache_button_style()
        if objective != self._selected_objective():
            self.status_label.setText(f"Finished {objective} solve ({report.iteration_count} iterations); switch Objective to view.")
            return
        self._report = report
        self.app.apply_salty_skirt_report(report)
        self._refresh_tables(run_mode=getattr(self, "_pending_run_mode", "cache"))
        self._refresh_selected_details()

    def _on_skirt_solve_failed(self, message: str) -> None:
        QtWidgets.QMessageBox.warning(self, "Salty Skirt", message)

    def _on_skirt_thread_finished(self) -> None:
        self.cache_btn.setEnabled(True)
        self.force_btn.setEnabled(True)
        self.objective_combo.setEnabled(True)
        self._solve_thread = None

    def _refresh_tables(self, run_mode: str) -> None:
        report = self._report
        if report is None:
            return

        relevant_ingredients, relevant_salts = self._collect_relevant_axes(report)
        self._build_summary_columns(relevant_ingredients, relevant_salts)

        salt_price = {salt: float(report.equilibrium_salt_prices[salt]) for salt in Salts}
        r_px = self._row_height()
        for table in (self.summary_left, self.summary_right):
            table.clearSpans()
            table.setRowCount(len(Salts))
            for row in range(len(Salts)):
                table.setRowHeight(row, r_px)
        for salt in Salts:
            row = int(salt)
            vector = report.order_vectors[salt]

            ingredient_total = float(vector.ingredient_cost)
            salt_cost_equiv = 0.0
            for idx, consumed in enumerate(vector.salt_consumption):
                salt_cost_equiv += float(consumed) * float(salt_price[Salts(idx)])
            total_equiv = ingredient_total + salt_cost_equiv
            yield_per_ingredient = (float(vector.produced_units) / total_equiv) if total_equiv > 0 else 0.0

            self._set_center_item(self.summary_left, row, 0, salt.salt_name)
            self._set_center_item(self.summary_left, row, 1, self._format_number(float(vector.produced_units)))
            self._set_center_item(self.summary_left, row, 2, self._format_number(total_equiv))
            self._set_center_item(self.summary_left, row, 3, self._format_number(yield_per_ingredient))
            col = 0
            for ingredient in relevant_ingredients:
                amount = float(vector.ingredient_consumption[int(ingredient)])
                self._set_center_item(self.summary_right, row, col, self._format_number(amount))
                col += 1
            for salt_enum in relevant_salts:
                amount = float(vector.salt_consumption[int(salt_enum)])
                self._set_center_item(self.summary_right, row, col, self._format_number(amount))
                col += 1

        if run_mode == "force":
            status_prefix = "Forced recalculation"
        elif report.from_cache:
            status_prefix = "Loaded cache"
        else:
            status_prefix = "Cache miss; calculated fresh"
        self.status_label.setText(
            f"{status_prefix} (objective={getattr(report, 'objective', OBJECTIVE_MATERIALS)}, " f"iterations={report.iteration_count}, hidden recipes ignored)."
        )
        h_px = self._header_height()
        scroll_reserve = 4
        body_h = len(Salts) * r_px + scroll_reserve
        self.summary_left.setFixedHeight(body_h)
        self.summary_right.setFixedHeight(body_h)
        self.summary_left_header.setFixedHeight(h_px)
        self.summary_right_header.setFixedHeight(h_px)
        QtCore.QTimer.singleShot(0, lambda: self._sync_h_scroll(self.summary_h_scroll, self.summary_right))

    def _base_icon_widget(self, base: int) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(widget)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        base_enum = PotionBases(base)
        base_name = base_enum.name
        icon_label = QtWidgets.QLabel()
        pixmap = self.icon_cache.pixmap("bases", base_name, self._row_icon_px())
        if pixmap is not None:
            icon_label.setPixmap(pixmap)
        icon_label.setToolTip(base_name)
        layout.addWidget(icon_label)
        return widget

    def _effect_widget(self, tiers: tuple[int, ...]) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(widget)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(4)
        icon_count = 0
        max_icons = 5
        for idx, tier in enumerate(tiers):
            if int(tier) <= 0:
                continue
            effect = Effects(idx)
            for _ in range(int(tier)):
                if icon_count >= max_icons:
                    break
                icon_label = QtWidgets.QLabel()
                pixmap = self.icon_cache.pixmap("effects", effect.effect_name, self._row_icon_px())
                if pixmap is not None:
                    icon_label.setPixmap(pixmap)
                icon_label.setToolTip(effect.effect_name)
                layout.addWidget(icon_label)
                icon_count += 1
            if icon_count >= max_icons:
                break
        layout.addStretch(1)
        return widget

    def _refresh_selected_details(self) -> None:
        report = self._report
        if report is None:
            self.detail_left.clearSpans()
            self.detail_right.clearSpans()
            self.detail_left.setRowCount(0)
            self.detail_right.setRowCount(0)
            return
        selected = Salts(self.target_salt_select.currentIndex())
        vector = report.order_vectors[selected]
        relevant_ingredients, relevant_salts = self._collect_relevant_axes(report)
        self._build_detail_columns(relevant_ingredients, relevant_salts)
        salt_price = {salt: float(report.equilibrium_salt_prices[salt]) for salt in Salts}
        weights = ingredient_objective_weights(str(getattr(report, "objective", OBJECTIVE_MATERIALS)))

        rows: list[tuple[str, OrderRecipeChoice | str]] = []
        last_group = ""
        for choice in vector.choices:
            if choice.component_group != last_group:
                rows.append(("group", choice.component_group))
                last_group = choice.component_group
            rows.append(("choice", choice))

        self.detail_left.clearSpans()
        self.detail_right.clearSpans()
        self.detail_left.setRowCount(len(rows))
        self.detail_right.setRowCount(len(rows))
        left_cols = max(1, self.detail_left.columnCount())
        right_cols = max(1, self.detail_right.columnCount())
        displayed_choice_id = 0
        for row, (row_type, payload) in enumerate(rows):
            if row_type == "group":
                group_name = str(payload)
                self.detail_left.setSpan(row, 0, 1, left_cols)
                self.detail_right.setSpan(row, 0, 1, right_cols)
                self._set_center_item(self.detail_left, row, 0, group_name, divider=True)
                self._set_center_item(self.detail_right, row, 0, "", divider=True)
                self.detail_left.setRowHeight(row, self._divider_height())
                self.detail_right.setRowHeight(row, self._divider_height())
                continue
            choice = payload
            assert isinstance(choice, OrderRecipeChoice)
            displayed_choice_id += 1
            recipe = choice.recipe
            salt_equiv = 0.0
            for idx, grains in enumerate(recipe.salt_grain_list):
                if float(grains) <= 0:
                    continue
                salt_equiv += float(grains) * float(salt_price[Salts(idx)])
            recipe_ingredient_equiv = weighted_ingredient_total(recipe.ingredient_num_list, weights) + salt_equiv

            self._set_center_item(self.detail_left, row, 0, str(displayed_choice_id))
            self.detail_left.setCellWidget(row, 1, self._base_icon_widget(recipe.base))
            self.detail_left.setCellWidget(row, 2, self._effect_widget(tuple(int(v) for v in recipe.effect_tier_list)))
            self._set_center_item(self.detail_left, row, 3, self._format_number(recipe_ingredient_equiv))
            col = 0
            for ingredient in relevant_ingredients:
                amount = float(recipe.ingredient_num_list[int(ingredient)])
                self._set_center_item(self.detail_right, row, col, self._format_number(amount))
                col += 1
            for salt_enum in relevant_salts:
                amount = float(recipe.salt_grain_list[int(salt_enum)])
                self._set_center_item(self.detail_right, row, col, self._format_number(amount))
                col += 1
            self.detail_left.setRowHeight(row, self._row_height())
            self.detail_right.setRowHeight(row, self._row_height())
        QtCore.QTimer.singleShot(0, lambda: self._sync_h_scroll(self.detail_h_scroll, self.detail_right))

    def _cost_header_text(self) -> str:
        if self._report is not None:
            objective = str(getattr(self._report, "objective", OBJECTIVE_MATERIALS))
        else:
            objective = self._selected_objective()
        return "Gold" if objective == "price" else "Ings"

    def _format_number(self, value: float) -> str:
        if abs(value) <= 1e-9:
            return ""
        rounded = round(value)
        if abs(value - rounded) <= 1e-9:
            return str(int(rounded))
        return f"{value:.3f}"

    def _text_width(self, text: str, pt: int) -> int:
        font = QtGui.QFont()
        font.setPointSize(max(1, min(24, pt)))
        return QtGui.QFontMetrics(font).horizontalAdvance(text) + 8

    def _summary_left_widths(self) -> list[int]:
        r_pt = self._row_text_pt()
        h_pt = self._header_text_pt()
        cost_header = self._cost_header_text()
        return [
            max(self._text_width("Philosopher's Salt", r_pt), self._text_width("Salt", h_pt)),
            max(self._text_width("99999", r_pt), self._text_width("Produced", h_pt)),
            max(self._text_width("999999.99", r_pt), self._text_width(cost_header, h_pt)),
            max(self._text_width("9999.999", r_pt), self._text_width("Yield", h_pt)),
        ]

    def _detail_left_widths(self) -> list[int]:
        r_pt = self._row_text_pt()
        h_pt = self._header_text_pt()
        cost_header = self._cost_header_text()
        return [
            max(self._text_width("99", r_pt), self._text_width("#", h_pt)),
            max(self._row_icon_px() + 8, self._text_width("Base", h_pt)),
            max(self._row_icon_px() * 5 + 16, self._text_width("Recipe", h_pt)),
            max(self._text_width(cost_header, h_pt), self._text_width("9999.99", r_pt), 70),
        ]

    def _set_center_item(self, table: QtWidgets.QTableWidget, row: int, col: int, text: str, *, divider: bool = False) -> None:
        item = QtWidgets.QTableWidgetItem(text)
        item.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        if divider:
            font = QtGui.QFont()
            font.setPointSize(self._divider_text_pt())
            item.setFont(font)
        else:
            font = QtGui.QFont()
            font.setPointSize(self._row_text_pt())
            item.setFont(font)
        table.setItem(row, col, item)

    def _collect_relevant_axes(self, report: SaltySkirtReport) -> tuple[list[Ingredients], list[Salts]]:
        ingredient_set: set[Ingredients] = set()
        salt_set: set[Salts] = set()
        for vector in report.order_vectors.values():
            for idx, amount in enumerate(vector.ingredient_consumption):
                if float(amount) > 1e-9:
                    ingredient_set.add(Ingredients(idx))
            for idx, amount in enumerate(vector.salt_consumption):
                if float(amount) > 1e-9:
                    salt_set.add(Salts(idx))
        return sorted(ingredient_set, key=int), sorted(salt_set, key=int)

    def _set_header_icon(
        self,
        header_table: QtWidgets.QTableWidget,
        body_table: QtWidgets.QTableWidget,
        col: int,
        folder: str,
        name: str,
        width: int,
    ) -> None:
        label = QtWidgets.QLabel()
        label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        icon = self.icon_cache.pixmap(folder, name, self._header_icon_px())
        if icon is not None:
            label.setPixmap(icon)
        label.setToolTip(name)
        header_table.setCellWidget(0, col, label)
        header_table.setColumnWidth(col, width)
        body_table.setColumnWidth(col, width)

    def _set_header_text(
        self,
        header_table: QtWidgets.QTableWidget,
        body_table: QtWidgets.QTableWidget,
        col: int,
        text: str,
        width: int,
    ) -> None:
        label = QtWidgets.QLabel(text)
        label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        font = label.font()
        font.setPointSize(self._header_text_pt())
        label.setFont(font)
        header_table.setCellWidget(0, col, label)
        header_table.setColumnWidth(col, width)
        body_table.setColumnWidth(col, width)

    def _sync_h_scroll(self, h_scroll: QtWidgets.QScrollBar, body: QtWidgets.QTableWidget) -> None:
        bar = body.horizontalScrollBar()
        if bar is None:
            h_scroll.setVisible(False)
            return
        h_scroll.setRange(bar.minimum(), bar.maximum())
        h_scroll.setPageStep(bar.pageStep())
        h_scroll.setVisible(bar.maximum() > bar.minimum())

    def _lock_left_width(self, header: QtWidgets.QTableWidget, body: QtWidgets.QTableWidget) -> None:
        total = sum(header.columnWidth(c) for c in range(header.columnCount()))
        extra = 4
        header.setFixedWidth(total + extra)
        body.setFixedWidth(total + extra)

    def _build_summary_columns(self, relevant_ingredients: list[Ingredients], relevant_salts: list[Salts]) -> None:
        left_headers = ["Salt", "Produced", self._cost_header_text(), "Yield"]
        left_widths = self._summary_left_widths()
        self.summary_left_header.setColumnCount(len(left_headers))
        self.summary_left_header.setRowCount(1)
        self.summary_left_header.setRowHeight(0, self._header_height())
        self.summary_left.setColumnCount(len(left_headers))
        for idx, text in enumerate(left_headers):
            self._set_header_text(self.summary_left_header, self.summary_left, idx, text, left_widths[idx])
        self._lock_left_width(self.summary_left_header, self.summary_left)

        right_count = len(relevant_ingredients) + len(relevant_salts)
        self.summary_right_header.setColumnCount(right_count)
        self.summary_right_header.setRowCount(1)
        self.summary_right_header.setRowHeight(0, self._header_height())
        self.summary_right.setColumnCount(right_count)
        r_pt = self._row_text_pt()
        icon_w = max(self._header_icon_px() + 8, 50)
        col = 0
        for ingredient in relevant_ingredients:
            w = max(icon_w, self._text_width("999", r_pt))
            self._set_header_icon(
                self.summary_right_header,
                self.summary_right,
                col,
                "ingredients",
                ingredient.ingredient_name,
                w,
            )
            col += 1
        for salt in relevant_salts:
            w = max(icon_w, self._text_width("999999", r_pt))
            self._set_header_icon(
                self.summary_right_header,
                self.summary_right,
                col,
                "salts",
                salt.salt_name,
                w,
            )
            col += 1

    def _build_detail_columns(self, relevant_ingredients: list[Ingredients], relevant_salts: list[Salts]) -> None:
        left_headers = ["#", "Base", "Recipe", self._cost_header_text()]
        left_widths = self._detail_left_widths()
        self.detail_left_header.setColumnCount(len(left_headers))
        self.detail_left_header.setRowCount(1)
        self.detail_left_header.setRowHeight(0, self._header_height())
        self.detail_left.setColumnCount(len(left_headers))
        for idx, text in enumerate(left_headers):
            self._set_header_text(self.detail_left_header, self.detail_left, idx, text, left_widths[idx])
        self._lock_left_width(self.detail_left_header, self.detail_left)

        right_count = len(relevant_ingredients) + len(relevant_salts)
        self.detail_right_header.setColumnCount(right_count)
        self.detail_right_header.setRowCount(1)
        self.detail_right_header.setRowHeight(0, self._header_height())
        self.detail_right.setColumnCount(right_count)
        r_pt = self._row_text_pt()
        icon_w = max(self._header_icon_px() + 8, 50)
        col = 0
        for ingredient in relevant_ingredients:
            w = max(icon_w, self._text_width("9", r_pt))
            self._set_header_icon(
                self.detail_right_header,
                self.detail_right,
                col,
                "ingredients",
                ingredient.ingredient_name,
                w,
            )
            col += 1
        for salt in relevant_salts:
            w = max(icon_w, self._text_width("9999", r_pt))
            self._set_header_icon(
                self.detail_right_header,
                self.detail_right,
                col,
                "salts",
                salt.salt_name,
                w,
            )
            col += 1
