import sys
import os
import pandas as pd
import numpy as np
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, Tuple, List, Set

def setup_qt_plugins():
    try:
        import PySide6
        pyside_dir = os.path.dirname(PySide6.__file__)
        plugins_dir = os.path.join(pyside_dir, 'plugins')
        if os.path.exists(plugins_dir):
            os.environ['QT_PLUGIN_PATH'] = plugins_dir
            platforms_dir = os.path.join(plugins_dir, 'platforms')
            if os.path.exists(platforms_dir):
                os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = platforms_dir
    except ImportError:
        pass

import re
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QSplitter, QPushButton, QLabel, QTableWidget, QTableWidgetItem,
    QTableView, QHeaderView, QFileDialog, QMessageBox, QGroupBox, QScrollArea,
    QFrame, QStatusBar, QSizePolicy, QSpacerItem, QDialog, QFormLayout,
    QComboBox, QSpinBox, QDoubleSpinBox, QCheckBox, QLineEdit, QDialogButtonBox
)
from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex, QSize
from PySide6.QtGui import (
    QFont, QColor, QBrush, QIcon, QPixmap, QPainter,
    QPen, QLinearGradient
)


class ValidationRule:
    def __init__(self):
        self.not_empty = False
        self.numeric_range = None
        self.email_format = False
        self.text_length = None
        self.custom_pattern = None

    def validate(self, value) -> List[str]:
        issues = []
        
        if self.not_empty:
            if pd.isna(value) or value == '' or (isinstance(value, str) and value.strip() == ''):
                issues.append('不能为空')
        
        if pd.isna(value) or value == '':
            return issues
        
        if self.email_format:
            if isinstance(value, str):
                email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
                if not re.match(email_pattern, value.strip()):
                    issues.append('邮箱格式错误')
        
        if self.numeric_range is not None:
            try:
                num_val = float(value)
                min_val, max_val = self.numeric_range
                if min_val is not None and num_val < min_val:
                    issues.append(f'数值小于最小值 {min_val}')
                if max_val is not None and num_val > max_val:
                    issues.append(f'数值大于最大值 {max_val}')
            except (ValueError, TypeError):
                issues.append('非数值类型')
        
        if self.text_length is not None:
            if isinstance(value, str):
                min_len, max_len = self.text_length
                text_len = len(value.strip())
                if min_len is not None and text_len < min_len:
                    issues.append(f'文本长度小于最小值 {min_len}')
                if max_len is not None and text_len > max_len:
                    issues.append(f'文本长度大于最大值 {max_len}')
        
        if self.custom_pattern is not None:
            if isinstance(value, str):
                try:
                    if not re.match(self.custom_pattern, value):
                        issues.append('不匹配自定义模式')
                except re.error:
                    pass
        
        return issues


class DataFrameModel(QAbstractTableModel):
    def __init__(self, df: pd.DataFrame, quality_stats: Optional[Dict] = None):
        super().__init__()
        self._df = df.copy()
        self._quality_stats = quality_stats or {}
        self._highlight_cells: Set[Tuple[int, int]] = set()
        self._highlight_rows: Set[int] = set()
        self._cell_tags: Dict[Tuple[int, int], str] = {}
        self._custom_rules: Dict[str, ValidationRule] = {}
        self._analyze_issues()

    def set_custom_rules(self, rules: Dict[str, ValidationRule]):
        self._custom_rules = rules
        self._analyze_issues()
        self.dataChanged.emit(self.index(0, 0), self.index(self.rowCount()-1, self.columnCount()-1))

    def _analyze_issues(self):
        self._highlight_cells.clear()
        self._highlight_rows.clear()
        self._cell_tags.clear()

        if self._df.empty:
            return

        duplicates = self._df.duplicated(keep=False)
        for idx in duplicates[duplicates].index:
            self._highlight_rows.add(idx)

        for col_idx, col_name in enumerate(self._df.columns):
            for row_idx, value in enumerate(self._df[col_name]):
                cell_key = (row_idx, col_idx)
                issues = []

                if pd.isna(value) or value == '' or (isinstance(value, str) and value.strip() == ''):
                    self._highlight_cells.add(cell_key)
                    issues.append('空值')
                elif isinstance(value, str):
                    if value.startswith(' ') or value.endswith(' '):
                        self._highlight_cells.add(cell_key)
                        issues.append('含空格')

                if col_name == '年龄':
                    try:
                        val = float(value) if not pd.isna(value) else None
                        if val is not None and val < 0:
                            self._highlight_cells.add(cell_key)
                            issues.append('年龄异常')
                    except (ValueError, TypeError):
                        pass

                if col_name == '分数':
                    try:
                        val = float(value) if not pd.isna(value) else None
                        if val is not None and val > 100:
                            self._highlight_cells.add(cell_key)
                            issues.append('分数异常')
                    except (ValueError, TypeError):
                        pass

                if col_name == '金额':
                    try:
                        val = float(value) if not pd.isna(value) else None
                        if val is not None and val < 0:
                            self._highlight_cells.add(cell_key)
                            issues.append('金额异常')
                    except (ValueError, TypeError):
                        pass

                if col_name in self._custom_rules:
                    rule = self._custom_rules[col_name]
                    custom_issues = rule.validate(value)
                    for issue in custom_issues:
                        if issue not in issues:
                            issues.append(issue)
                    if custom_issues:
                        self._highlight_cells.add(cell_key)

                if issues:
                    self._cell_tags[cell_key] = '、'.join(issues)

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self._df)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self._df.columns)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole) -> Any:
        if not index.isValid():
            return None

        row = index.row()
        col = index.column()
        cell_key = (row, col)
        value = self._df.iloc[row, col]

        if role == Qt.DisplayRole:
            if pd.isna(value):
                return ''
            return str(value)

        elif role == Qt.BackgroundRole:
            if row in self._highlight_rows:
                return QBrush(QColor('#FFF0F0'))
            if cell_key in self._highlight_cells:
                return QBrush(QColor('#FFF8E1'))
            return None

        elif role == Qt.ForegroundRole:
            if cell_key in self._highlight_cells:
                return QBrush(QColor('#C62828'))
            return None

        elif role == Qt.ToolTipRole:
            if cell_key in self._cell_tags:
                return self._cell_tags[cell_key]
            if row in self._highlight_rows:
                return '重复行'
            return None

        return None

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.DisplayRole) -> Any:
        if role == Qt.DisplayRole:
            if orientation == Qt.Horizontal:
                return str(self._df.columns[section])
            else:
                return str(section + 1)
        elif role == Qt.FontRole:
            font = QFont()
            font.setBold(True)
            return font
        return None

    def update_data(self, df: pd.DataFrame, quality_stats: Optional[Dict] = None):
        self.beginResetModel()
        self._df = df.copy()
        self._quality_stats = quality_stats or {}
        self._analyze_issues()
        self.endResetModel()

    def get_dataframe(self) -> pd.DataFrame:
        return self._df.copy()

    def get_highlight_info(self) -> Dict[str, Any]:
        return {
            'highlight_cells': self._highlight_cells.copy(),
            'highlight_rows': self._highlight_rows.copy(),
            'cell_tags': self._cell_tags.copy()
        }


class RuleSettingsDialog(QDialog):
    def __init__(self, columns: List[str], existing_rules: Optional[Dict[str, ValidationRule]] = None, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle('自定义质检规则设置')
        self.setMinimumSize(600, 500)
        self._columns = columns
        self._existing_rules = existing_rules or {}
        self._current_rules: Dict[str, ValidationRule] = {}
        
        for col in columns:
            if col in self._existing_rules:
                self._current_rules[col] = self._copy_rule(self._existing_rules[col])
            else:
                self._current_rules[col] = ValidationRule()
        
        self._setup_ui()

    def _copy_rule(self, rule: ValidationRule) -> ValidationRule:
        new_rule = ValidationRule()
        new_rule.not_empty = rule.not_empty
        new_rule.email_format = rule.email_format
        new_rule.numeric_range = rule.numeric_range
        new_rule.text_length = rule.text_length
        new_rule.custom_pattern = rule.custom_pattern
        return new_rule

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(20, 20, 20, 20)

        header = QLabel('按列设置质检规则')
        header.setStyleSheet('font-size: 16px; font-weight: bold; color: #212121;')
        layout.addWidget(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet('QScrollArea { border: 1px solid #E0E0E0; border-radius: 6px; }')
        
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_layout.setSpacing(12)

        self._rule_widgets: Dict[str, Dict] = {}

        for col in self._columns:
            col_group = QGroupBox(f'列: {col}')
            col_group.setStyleSheet('''
                QGroupBox {
                    font-weight: bold;
                    border: 1px solid #BDBDBD;
                    border-radius: 6px;
                    margin-top: 12px;
                    padding-top: 10px;
                }
                QGroupBox::title {
                    subcontrol-origin: margin;
                    left: 10px;
                    padding: 0 5px;
                }
            ''')
            
            form_layout = QFormLayout(col_group)
            form_layout.setSpacing(8)
            
            current_rule = self._current_rules[col]
            self._rule_widgets[col] = {}

            not_empty_cb = QCheckBox('不能为空')
            not_empty_cb.setChecked(current_rule.not_empty)
            form_layout.addRow(not_empty_cb)
            self._rule_widgets[col]['not_empty'] = not_empty_cb

            email_cb = QCheckBox('邮箱格式验证')
            email_cb.setChecked(current_rule.email_format)
            form_layout.addRow(email_cb)
            self._rule_widgets[col]['email'] = email_cb

            numeric_group = QWidget()
            numeric_layout = QHBoxLayout(numeric_group)
            numeric_layout.setContentsMargins(0, 0, 0, 0)
            
            numeric_cb = QCheckBox('数值范围:')
            numeric_layout.addWidget(numeric_cb)
            
            min_spin = QDoubleSpinBox()
            min_spin.setRange(-1000000, 1000000)
            min_spin.setValue(0 if current_rule.numeric_range and current_rule.numeric_range[0] is None else current_rule.numeric_range[0] if current_rule.numeric_range else 0)
            min_spin.setEnabled(False)
            numeric_layout.addWidget(QLabel('最小值:'))
            numeric_layout.addWidget(min_spin)
            
            max_spin = QDoubleSpinBox()
            max_spin.setRange(-1000000, 1000000)
            max_spin.setValue(100 if current_rule.numeric_range and current_rule.numeric_range[1] is None else current_rule.numeric_range[1] if current_rule.numeric_range else 100)
            max_spin.setEnabled(False)
            numeric_layout.addWidget(QLabel('最大值:'))
            numeric_layout.addWidget(max_spin)
            
            numeric_layout.addStretch()
            
            form_layout.addRow(numeric_group)
            self._rule_widgets[col]['numeric_cb'] = numeric_cb
            self._rule_widgets[col]['numeric_min'] = min_spin
            self._rule_widgets[col]['numeric_max'] = max_spin

            def toggle_numeric(checked, min_spin=min_spin, max_spin=max_spin):
                min_spin.setEnabled(checked)
                max_spin.setEnabled(checked)
            
            numeric_cb.toggled.connect(toggle_numeric)
            if current_rule.numeric_range is not None:
                numeric_cb.setChecked(True)

            text_group = QWidget()
            text_layout = QHBoxLayout(text_group)
            text_layout.setContentsMargins(0, 0, 0, 0)
            
            text_cb = QCheckBox('文本长度:')
            text_layout.addWidget(text_cb)
            
            min_len_spin = QSpinBox()
            min_len_spin.setRange(0, 10000)
            min_len_spin.setValue(0 if current_rule.text_length and current_rule.text_length[0] is None else current_rule.text_length[0] if current_rule.text_length else 0)
            min_len_spin.setEnabled(False)
            text_layout.addWidget(QLabel('最小长度:'))
            text_layout.addWidget(min_len_spin)
            
            max_len_spin = QSpinBox()
            max_len_spin.setRange(0, 10000)
            max_len_spin.setValue(100 if current_rule.text_length and current_rule.text_length[1] is None else current_rule.text_length[1] if current_rule.text_length else 100)
            max_len_spin.setEnabled(False)
            text_layout.addWidget(QLabel('最大长度:'))
            text_layout.addWidget(max_len_spin)
            
            text_layout.addStretch()
            
            form_layout.addRow(text_group)
            self._rule_widgets[col]['text_cb'] = text_cb
            self._rule_widgets[col]['text_min'] = min_len_spin
            self._rule_widgets[col]['text_max'] = max_len_spin

            def toggle_text(checked, min_spin=min_len_spin, max_spin=max_len_spin):
                min_spin.setEnabled(checked)
                max_spin.setEnabled(checked)
            
            text_cb.toggled.connect(toggle_text)
            if current_rule.text_length is not None:
                text_cb.setChecked(True)

            scroll_layout.addWidget(col_group)

        scroll_layout.addStretch()
        scroll.setWidget(scroll_content)
        layout.addWidget(scroll, stretch=1)

        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.Reset)
        button_box.accepted.connect(self._accept)
        button_box.rejected.connect(self.reject)
        button_box.button(QDialogButtonBox.Reset).clicked.connect(self._reset_rules)
        layout.addWidget(button_box)

    def _reset_rules(self):
        for col in self._columns:
            self._rule_widgets[col]['not_empty'].setChecked(False)
            self._rule_widgets[col]['email'].setChecked(False)
            self._rule_widgets[col]['numeric_cb'].setChecked(False)
            self._rule_widgets[col]['text_cb'].setChecked(False)

    def _accept(self):
        for col in self._columns:
            rule = ValidationRule()
            rule.not_empty = self._rule_widgets[col]['not_empty'].isChecked()
            rule.email_format = self._rule_widgets[col]['email'].isChecked()
            
            if self._rule_widgets[col]['numeric_cb'].isChecked():
                min_val = self._rule_widgets[col]['numeric_min'].value()
                max_val = self._rule_widgets[col]['numeric_max'].value()
                rule.numeric_range = (min_val, max_val)
            
            if self._rule_widgets[col]['text_cb'].isChecked():
                min_len = self._rule_widgets[col]['text_min'].value()
                max_len = self._rule_widgets[col]['text_max'].value()
                rule.text_length = (min_len, max_len)
            
            self._current_rules[col] = rule
        
        self.accept()

    def get_rules(self) -> Dict[str, ValidationRule]:
        return {col: rule for col, rule in self._current_rules.items() 
                if rule.not_empty or rule.email_format or rule.numeric_range is not None or rule.text_length is not None}


class StyledCard(QFrame):
    def __init__(self, title: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFrameShape(QFrame.StyledPanel)
        self.setStyleSheet("""
            StyledCard {
                background-color: #FFFFFF;
                border: 1px solid #E0E0E0;
                border-radius: 8px;
            }
        """)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(16, 12, 16, 12)
        self._layout.setSpacing(8)

        self._title_label = QLabel(title)
        self._title_label.setStyleSheet("""
            QLabel {
                font-size: 14px;
                font-weight: bold;
                color: #212121;
                border-bottom: 2px solid #2196F3;
                padding-bottom: 6px;
            }
        """)
        self._layout.addWidget(self._title_label)

    def add_widget(self, widget: QWidget):
        self._layout.addWidget(widget)

    def add_layout(self, layout: QVBoxLayout):
        self._layout.addLayout(layout)


class StatCard(QFrame):
    def __init__(self, label: str, value: str = '0', color: str = '#2196F3', parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFrameShape(QFrame.StyledPanel)
        self._color = color
        self.setStyleSheet(f"""
            StatCard {{
                background-color: #FAFAFA;
                border: 1px solid #E0E0E0;
                border-radius: 6px;
                border-left: 4px solid {color};
            }}
        """)
        self.setMinimumHeight(55)
        self.setMinimumWidth(160)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)

        self._value_label = QLabel(value)
        self._value_label.setStyleSheet(f"""
            QLabel {{
                font-size: 22px;
                font-weight: bold;
                color: {color};
            }}
        """)
        self._value_label.setAlignment(Qt.AlignCenter)
        self._value_label.setMinimumWidth(50)
        layout.addWidget(self._value_label)

        self._label = QLabel(label)
        self._label.setStyleSheet("""
            QLabel {
                font-size: 12px;
                font-weight: 600;
                color: #424242;
            }
        """)
        self._label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self._label.setWordWrap(True)
        layout.addWidget(self._label, stretch=1)

    def set_value(self, value: str):
        self._value_label.setText(value)


class ComparisonCard(QFrame):
    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFrameShape(QFrame.StyledPanel)
        self.setStyleSheet("""
            ComparisonCard {
                background-color: #F5F5F5;
                border: 1px solid #BDBDBD;
                border-radius: 6px;
            }
        """)
        self.setMinimumHeight(80)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(6)

        title = QLabel('清洗对比')
        title.setStyleSheet("""
            QLabel {
                font-size: 12px;
                font-weight: bold;
                color: #424242;
            }
        """)
        layout.addWidget(title)

        self._content_label = QLabel('暂无操作记录')
        self._content_label.setStyleSheet("""
            QLabel {
                font-size: 11px;
                color: #616161;
            }
        """)
        layout.addWidget(self._content_label)

    def update_comparison(self, operation: str, before: int, after: int, details: str = ''):
        diff = before - after
        text = f'{operation}\n'
        text += f'操作前: {before} 行 → 操作后: {after} 行'
        if diff > 0:
            text += f'\n共处理: {diff} 行'
        if details:
            text += f'\n{details}'
        self._content_label.setText(text)


class CleaningButton(QPushButton):
    def __init__(self, text: str, icon_text: str = '', primary: bool = False, parent: Optional[QWidget] = None):
        super().__init__(text, parent)
        self.setMinimumHeight(36)
        self.setCursor(Qt.PointingHandCursor)

        if primary:
            self.setStyleSheet("""
                QPushButton {
                    background-color: #2196F3;
                    color: white;
                    border: none;
                    border-radius: 6px;
                    font-size: 13px;
                    font-weight: bold;
                    padding: 8px 16px;
                }
                QPushButton:hover {
                    background-color: #1976D2;
                }
                QPushButton:pressed {
                    background-color: #1565C0;
                }
                QPushButton:disabled {
                    background-color: #BDBDBD;
                    color: #757575;
                }
            """)
        else:
            self.setStyleSheet("""
                QPushButton {
                    background-color: #FFFFFF;
                    color: #424242;
                    border: 1px solid #BDBDBD;
                    border-radius: 6px;
                    font-size: 13px;
                    padding: 8px 16px;
                }
                QPushButton:hover {
                    background-color: #F5F5F5;
                    border-color: #9E9E9E;
                }
                QPushButton:pressed {
                    background-color: #EEEEEE;
                }
                QPushButton:disabled {
                    background-color: #FAFAFA;
                    color: #9E9E9E;
                    border-color: #E0E0E0;
                }
            """)


class DataCleaningAssistant(QMainWindow):
    def __init__(self):
        super().__init__()
        self._df: Optional[pd.DataFrame] = None
        self._original_df: Optional[pd.DataFrame] = None
        self._display_df: Optional[pd.DataFrame] = None
        self._last_operation: str = ''
        self._operation_history: List[Dict] = []
        self._undo_stack: List[pd.DataFrame] = []
        self._redo_stack: List[pd.DataFrame] = []
        self._custom_rules: Dict[str, ValidationRule] = {}
        self._current_filter: Optional[str] = None

        self.setWindowTitle('脏数据清洗助手')
        self.setMinimumSize(1400, 900)
        self.resize(1600, 950)

        self._setup_ui()
        self._connect_signals()
        self._update_ui_state(has_data=False)

    def _setup_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(16)

        header = self._create_header()
        main_layout.addWidget(header)

        content_splitter = QSplitter(Qt.Horizontal)
        content_splitter.setStyleSheet("""
            QSplitter::handle {
                background-color: #E0E0E0;
                width: 2px;
            }
        """)

        left_panel = self._create_left_panel()
        content_splitter.addWidget(left_panel)

        middle_panel = self._create_middle_panel()
        content_splitter.addWidget(middle_panel)

        right_panel = self._create_right_panel()
        content_splitter.addWidget(right_panel)

        content_splitter.setSizes([300, 650, 420])
        main_layout.addWidget(content_splitter, stretch=1)

        bottom_panel = self._create_bottom_panel()
        main_layout.addWidget(bottom_panel)

        self._status_bar = QStatusBar()
        self.setStatusBar(self._status_bar)
        self._status_bar.showMessage('就绪 - 请导入 CSV 文件开始')

    def _create_header(self) -> QWidget:
        header = QFrame()
        header.setStyleSheet("""
            QFrame {
                background-color: #1565C0;
                border-radius: 8px;
            }
        """)
        header.setMinimumHeight(60)

        layout = QHBoxLayout(header)
        layout.setContentsMargins(24, 12, 24, 12)
        layout.setSpacing(16)

        title_label = QLabel('脏数据清洗助手')
        title_label.setStyleSheet("""
            QLabel {
                font-size: 20px;
                font-weight: bold;
                color: white;
            }
        """)
        layout.addWidget(title_label)

        layout.addStretch()

        self._btn_undo = CleaningButton('↩️ 撤销')
        self._btn_undo.setMinimumWidth(80)
        self._btn_undo.setEnabled(False)
        layout.addWidget(self._btn_undo)

        self._btn_redo = CleaningButton('↪️ 重做')
        self._btn_redo.setMinimumWidth(80)
        self._btn_redo.setEnabled(False)
        layout.addWidget(self._btn_redo)

        self._btn_rules = CleaningButton('⚙️ 质检规则')
        self._btn_rules.setMinimumWidth(100)
        layout.addWidget(self._btn_rules)

        self._btn_import = CleaningButton('📁 导入 CSV', primary=True)
        self._btn_import.setMinimumWidth(120)
        layout.addWidget(self._btn_import)

        self._btn_export = CleaningButton('💾 导出 CSV')
        self._btn_export.setMinimumWidth(120)
        layout.addWidget(self._btn_export)

        self._btn_export_report = CleaningButton('📄 导出报告')
        self._btn_export_report.setMinimumWidth(100)
        layout.addWidget(self._btn_export_report)

        return header

    def _create_left_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        import_card = StyledCard('📂 文件导入')
        import_info = QLabel('点击上方"导入 CSV"按钮\n选择数据文件开始')
        import_info.setStyleSheet("""
            QLabel {
                font-size: 12px;
                color: #757575;
                line-height: 1.6;
            }
        """)
        import_info.setWordWrap(True)
        import_card.add_widget(import_info)
        layout.addWidget(import_card)

        cleaning_card = StyledCard('🧹 清洗操作')
        cleaning_layout = QVBoxLayout()
        cleaning_layout.setSpacing(10)

        self._btn_dedup = CleaningButton('🗑️ 删除重复行')
        self._btn_dedup.setToolTip('删除所有重复的行，只保留第一条')
        cleaning_layout.addWidget(self._btn_dedup)

        self._btn_strip = CleaningButton('✂️ 去除文本空格')
        self._btn_strip.setToolTip('去除所有文本列中值的前后空格')
        cleaning_layout.addWidget(self._btn_strip)

        self._btn_lowercase = CleaningButton('🔤 统一转小写')
        self._btn_lowercase.setToolTip('将所有英文文本统一转换为小写')
        cleaning_layout.addWidget(self._btn_lowercase)

        self._btn_uppercase = CleaningButton('🔤 统一转大写')
        self._btn_uppercase.setToolTip('将所有英文文本统一转换为大写')
        cleaning_layout.addWidget(self._btn_uppercase)

        self._btn_fill_na = CleaningButton('📝 空值替换为"未知"')
        self._btn_fill_na.setToolTip('将所有空值（NaN、空字符串）替换为"未知"')
        cleaning_layout.addWidget(self._btn_fill_na)

        self._btn_drop_na = CleaningButton('🚫 删除含空值行')
        self._btn_drop_na.setToolTip('删除任何包含空值的行')
        cleaning_layout.addWidget(self._btn_drop_na)

        cleaning_layout.addStretch()
        cleaning_card.add_layout(cleaning_layout)
        layout.addWidget(cleaning_card, stretch=1)

        return panel

    def _create_middle_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        data_card = StyledCard('📊 数据预览')

        filter_layout = QHBoxLayout()
        filter_label = QLabel('问题数据筛选:')
        filter_label.setStyleSheet('font-size: 12px; font-weight: bold; color: #424242;')
        filter_layout.addWidget(filter_label)

        self._btn_filter_all = CleaningButton('🔍 全部数据')
        self._btn_filter_all.setMinimumWidth(90)
        self._btn_filter_all.setEnabled(False)
        filter_layout.addWidget(self._btn_filter_all)

        self._btn_filter_missing = CleaningButton('⚠️ 缺失值')
        self._btn_filter_missing.setMinimumWidth(80)
        self._btn_filter_missing.setEnabled(False)
        filter_layout.addWidget(self._btn_filter_missing)

        self._btn_filter_duplicates = CleaningButton('🔄 重复行')
        self._btn_filter_duplicates.setMinimumWidth(80)
        self._btn_filter_duplicates.setEnabled(False)
        filter_layout.addWidget(self._btn_filter_duplicates)

        self._btn_filter_anomalies = CleaningButton('❌ 异常值')
        self._btn_filter_anomalies.setMinimumWidth(80)
        self._btn_filter_anomalies.setEnabled(False)
        filter_layout.addWidget(self._btn_filter_anomalies)

        self._filter_status_label = QLabel('当前显示: 全部数据')
        self._filter_status_label.setStyleSheet('font-size: 11px; color: #757575; padding-left: 10px;')
        filter_layout.addWidget(self._filter_status_label)

        filter_layout.addStretch()
        data_card.add_layout(filter_layout)

        self._table = QTableView()
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(QTableView.SelectRows)
        self._table.setSelectionMode(QTableView.ExtendedSelection)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self._table.setStyleSheet("""
            QTableView {
                background-color: white;
                border: 1px solid #E0E0E0;
                border-radius: 4px;
                gridline-color: #EEEEEE;
            }
            QTableView::item {
                padding: 4px;
            }
            QTableView::item:selected {
                background-color: #BBDEFB;
                color: #212121;
            }
            QHeaderView::section {
                background-color: #F5F5F5;
                padding: 8px;
                border: none;
                border-bottom: 2px solid #E0E0E0;
                font-weight: bold;
            }
            QTableView QTableCornerButton::section {
                background-color: #F5F5F5;
                border: none;
                border-bottom: 2px solid #E0E0E0;
            }
        """)

        self._empty_model = DataFrameModel(pd.DataFrame())
        self._table.setModel(self._empty_model)

        data_card.add_widget(self._table)

        info_layout = QHBoxLayout()
        self._file_label = QLabel('当前文件: 无')
        self._file_label.setStyleSheet("""
            QLabel {
                font-size: 12px;
                color: #757575;
            }
        """)
        info_layout.addWidget(self._file_label)
        info_layout.addStretch()

        self._row_count_label = QLabel('行数: 0')
        self._row_count_label.setStyleSheet("""
            QLabel {
                font-size: 12px;
                color: #757575;
            }
        """)
        info_layout.addWidget(self._row_count_label)
        data_card.add_layout(info_layout)

        layout.addWidget(data_card, stretch=1)

        return panel

    def _create_right_panel(self) -> QWidget:
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll_area.setMinimumWidth(380)
        scroll_area.setStyleSheet("""
            QScrollArea {
                border: none;
                background-color: transparent;
            }
            QScrollBar:vertical {
                background-color: #F5F5F5;
                width: 10px;
                border-radius: 5px;
            }
            QScrollBar::handle:vertical {
                background-color: #BDBDBD;
                border-radius: 5px;
                min-height: 30px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #9E9E9E;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
        """)

        content_widget = QWidget()
        content_widget.setStyleSheet("background-color: transparent;")
        layout = QVBoxLayout(content_widget)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(12)

        overview_card = StyledCard('📈 数据概况')
        overview_layout = QVBoxLayout()
        overview_layout.setSpacing(8)

        row1_layout = QHBoxLayout()
        row1_layout.setSpacing(8)
        self._stat_rows = StatCard('总行数', '0', '#2196F3')
        self._stat_cols = StatCard('总列数', '0', '#4CAF50')
        row1_layout.addWidget(self._stat_rows)
        row1_layout.addWidget(self._stat_cols)
        overview_layout.addLayout(row1_layout)

        row2_layout = QHBoxLayout()
        row2_layout.setSpacing(8)
        self._stat_missing = StatCard('缺失值数量', '0', '#FF5722')
        self._stat_duplicates = StatCard('重复行数量', '0', '#FF9800')
        row2_layout.addWidget(self._stat_missing)
        row2_layout.addWidget(self._stat_duplicates)
        overview_layout.addLayout(row2_layout)

        self._stat_anomalies = StatCard('异常值数量', '0', '#E91E63')
        overview_layout.addWidget(self._stat_anomalies)

        overview_card.add_layout(overview_layout)
        layout.addWidget(overview_card)

        detail_card = StyledCard('📋 详细统计')
        self._detail_text = QLabel('导入数据后显示详细统计信息...')
        self._detail_text.setStyleSheet("""
            QLabel {
                font-size: 11px;
                color: #616161;
                line-height: 1.6;
                padding: 4px;
            }
        """)
        self._detail_text.setWordWrap(True)
        self._detail_text.setMinimumHeight(60)
        self._detail_text.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        detail_card.add_widget(self._detail_text)
        layout.addWidget(detail_card)

        comparison_card = StyledCard('🔄 清洗对比')
        self._comparison_card = ComparisonCard()
        comparison_card.add_widget(self._comparison_card)
        layout.addWidget(comparison_card)

        legend_card = StyledCard('🔍 图例说明')
        legend_layout = QVBoxLayout()
        legend_layout.setSpacing(6)

        legend_items = [
            ('🟡 浅黄色', '空值、空格等问题'),
            ('🔴 红色', '异常值（负金额、超龄等）'),
            ('🌸 浅粉', '重复数据行'),
            ('💡 悬停', '查看具体描述')
        ]

        for label_text, desc in legend_items:
            item_layout = QHBoxLayout()
            item_layout.setSpacing(6)
            color_label = QLabel(label_text)
            color_label.setStyleSheet("font-size: 11px; min-width: 70px;")
            desc_label = QLabel(desc)
            desc_label.setStyleSheet("font-size: 10px; color: #757575;")
            desc_label.setWordWrap(True)
            item_layout.addWidget(color_label)
            item_layout.addWidget(desc_label, stretch=1)
            legend_layout.addLayout(item_layout)

        legend_card.add_layout(legend_layout)
        layout.addWidget(legend_card)

        layout.addStretch()

        scroll_area.setWidget(content_widget)
        return scroll_area

    def _create_bottom_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        log_label = QLabel('📜 操作日志')
        log_label.setStyleSheet("""
            QLabel {
                font-size: 13px;
                font-weight: bold;
                color: #424242;
            }
        """)
        layout.addWidget(log_label)

        log_frame = QFrame()
        log_frame.setStyleSheet("""
            QFrame {
                background-color: #263238;
                border-radius: 6px;
            }
        """)
        log_frame.setMinimumHeight(120)
        log_frame.setMaximumHeight(150)

        log_layout = QVBoxLayout(log_frame)
        log_layout.setContentsMargins(12, 12, 12, 12)

        self._log_text = QLabel('等待数据导入...')
        self._log_text.setStyleSheet("""
            QLabel {
                font-family: Consolas, Monaco, monospace;
                font-size: 12px;
                color: #B0BEC5;
                line-height: 1.5;
            }
        """)
        self._log_text.setWordWrap(True)
        self._log_text.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        log_layout.addWidget(self._log_text)

        layout.addWidget(log_frame)

        return panel

    def _connect_signals(self):
        self._btn_import.clicked.connect(self._import_csv)
        self._btn_export.clicked.connect(self._export_csv)
        self._btn_export_report.clicked.connect(self._export_quality_report)

        self._btn_dedup.clicked.connect(lambda: self._execute_operation('dedup'))
        self._btn_strip.clicked.connect(lambda: self._execute_operation('strip'))
        self._btn_lowercase.clicked.connect(lambda: self._execute_operation('lowercase'))
        self._btn_uppercase.clicked.connect(lambda: self._execute_operation('uppercase'))
        self._btn_fill_na.clicked.connect(lambda: self._execute_operation('fill_na'))
        self._btn_drop_na.clicked.connect(lambda: self._execute_operation('drop_na'))

        self._btn_undo.clicked.connect(self._undo)
        self._btn_redo.clicked.connect(self._redo)
        self._btn_rules.clicked.connect(self._open_rule_settings)

        self._btn_filter_all.clicked.connect(lambda: self._filter_data('all'))
        self._btn_filter_missing.clicked.connect(lambda: self._filter_data('missing'))
        self._btn_filter_duplicates.clicked.connect(lambda: self._filter_data('duplicates'))
        self._btn_filter_anomalies.clicked.connect(lambda: self._filter_data('anomalies'))

    def _update_ui_state(self, has_data: bool):
        self._btn_export.setEnabled(has_data)
        self._btn_export_report.setEnabled(has_data)
        self._btn_rules.setEnabled(has_data)
        self._btn_dedup.setEnabled(has_data)
        self._btn_strip.setEnabled(has_data)
        self._btn_lowercase.setEnabled(has_data)
        self._btn_uppercase.setEnabled(has_data)
        self._btn_fill_na.setEnabled(has_data)
        self._btn_drop_na.setEnabled(has_data)

        self._btn_filter_all.setEnabled(has_data)
        self._btn_filter_missing.setEnabled(has_data)
        self._btn_filter_duplicates.setEnabled(has_data)
        self._btn_filter_anomalies.setEnabled(has_data)

        self._update_undo_redo_buttons()

    def _update_undo_redo_buttons(self):
        self._btn_undo.setEnabled(len(self._undo_stack) > 0)
        self._btn_redo.setEnabled(len(self._redo_stack) > 0)

    def _save_state_for_undo(self):
        if self._df is not None:
            self._undo_stack.append(self._df.copy())
            self._redo_stack.clear()
            if len(self._undo_stack) > 50:
                self._undo_stack = self._undo_stack[-50:]
            self._update_undo_redo_buttons()

    def _undo(self):
        if not self._undo_stack:
            return

        try:
            self._log_message('执行撤销操作', 'info')
            
            if self._df is not None:
                self._redo_stack.append(self._df.copy())
            
            self._df = self._undo_stack.pop()
            self._display_df = None
            self._current_filter = None
            
            self._update_table()
            self._update_stats()
            self._update_undo_redo_buttons()
            self._filter_status_label.setText('当前显示: 全部数据')
            
            self._log_message('撤销操作完成', 'success')
            self._status_bar.showMessage('撤销操作完成')

        except Exception as e:
            self._log_message(f'撤销操作失败: {str(e)}', 'error')
            QMessageBox.critical(self, '操作错误', f'撤销操作时发生错误:\n{str(e)}')

    def _redo(self):
        if not self._redo_stack:
            return

        try:
            self._log_message('执行重做操作', 'info')
            
            if self._df is not None:
                self._undo_stack.append(self._df.copy())
            
            self._df = self._redo_stack.pop()
            self._display_df = None
            self._current_filter = None
            
            self._update_table()
            self._update_stats()
            self._update_undo_redo_buttons()
            self._filter_status_label.setText('当前显示: 全部数据')
            
            self._log_message('重做操作完成', 'success')
            self._status_bar.showMessage('重做操作完成')

        except Exception as e:
            self._log_message(f'重做操作失败: {str(e)}', 'error')
            QMessageBox.critical(self, '操作错误', f'重做操作时发生错误:\n{str(e)}')

    def _open_rule_settings(self):
        if self._df is None or self._df.empty:
            return

        try:
            dialog = RuleSettingsDialog(list(self._df.columns), self._custom_rules, self)
            if dialog.exec() == QDialog.Accepted:
                new_rules = dialog.get_rules()
                self._custom_rules = new_rules
                
                model = self._table.model()
                if isinstance(model, DataFrameModel):
                    model.set_custom_rules(new_rules)
                
                rule_count = len(new_rules)
                if rule_count > 0:
                    self._log_message(f'已应用 {rule_count} 个自定义质检规则', 'success')
                else:
                    self._log_message('已清除所有自定义质检规则', 'info')
                
                self._update_stats()
                self._status_bar.showMessage(f'已应用 {rule_count} 个自定义规则')

        except Exception as e:
            self._log_message(f'规则设置失败: {str(e)}', 'error')
            QMessageBox.critical(self, '操作错误', f'规则设置时发生错误:\n{str(e)}')

    def _filter_data(self, filter_type: str):
        if self._df is None or self._df.empty:
            return

        try:
            self._current_filter = filter_type
            model = self._table.model()
            
            if not isinstance(model, DataFrameModel):
                return

            highlight_info = model.get_highlight_info()
            highlight_cells = highlight_info['highlight_cells']
            highlight_rows = highlight_info['highlight_rows']
            cell_tags = highlight_info['cell_tags']

            if filter_type == 'all':
                self._display_df = None
                self._filter_status_label.setText('当前显示: 全部数据')
                self._log_message('显示全部数据', 'info')
            elif filter_type == 'missing':
                missing_rows = set()
                for (row, col), tag in cell_tags.items():
                    if '空值' in tag:
                        missing_rows.add(row)
                missing_indices = sorted(missing_rows)
                
                if missing_indices:
                    self._display_df = self._df.iloc[missing_indices].copy()
                    self._filter_status_label.setText(f'当前显示: 缺失值 ({len(missing_indices)} 行)')
                    self._log_message(f'筛选出 {len(missing_indices)} 行含缺失值的数据', 'info')
                else:
                    self._display_df = pd.DataFrame(columns=self._df.columns)
                    self._filter_status_label.setText('当前显示: 缺失值 (0 行)')
                    self._log_message('没有找到含缺失值的数据', 'warning')
            elif filter_type == 'duplicates':
                duplicate_indices = sorted(highlight_rows)
                
                if duplicate_indices:
                    self._display_df = self._df.iloc[duplicate_indices].copy()
                    self._filter_status_label.setText(f'当前显示: 重复行 ({len(duplicate_indices)} 行)')
                    self._log_message(f'筛选出 {len(duplicate_indices)} 行重复数据', 'info')
                else:
                    self._display_df = pd.DataFrame(columns=self._df.columns)
                    self._filter_status_label.setText('当前显示: 重复行 (0 行)')
                    self._log_message('没有找到重复数据', 'warning')
            elif filter_type == 'anomalies':
                anomaly_rows = set()
                for (row, col), tag in cell_tags.items():
                    if '异常' in tag or '小于' in tag or '大于' in tag or '格式错误' in tag or '非数值' in tag or '不能为空' in tag:
                        anomaly_rows.add(row)
                anomaly_indices = sorted(anomaly_rows - highlight_rows)
                
                if anomaly_indices:
                    self._display_df = self._df.iloc[anomaly_indices].copy()
                    self._filter_status_label.setText(f'当前显示: 异常值 ({len(anomaly_indices)} 行)')
                    self._log_message(f'筛选出 {len(anomaly_indices)} 行含异常值的数据', 'info')
                else:
                    self._display_df = pd.DataFrame(columns=self._df.columns)
                    self._filter_status_label.setText('当前显示: 异常值 (0 行)')
                    self._log_message('没有找到含异常值的数据', 'warning')

            self._update_table()

        except Exception as e:
            self._log_message(f'筛选操作失败: {str(e)}', 'error')
            QMessageBox.critical(self, '操作错误', f'筛选操作时发生错误:\n{str(e)}')

    def _log_message(self, message: str, level: str = 'info'):
        timestamp = datetime.now().strftime('%H:%M:%S')
        level_colors = {
            'info': '#81C784',
            'warning': '#FFB74D',
            'error': '#E57373',
            'success': '#64B5F6'
        }
        level_labels = {
            'info': 'INFO',
            'warning': 'WARN',
            'error': 'ERROR',
            'success': 'OK'
        }
        color = level_colors.get(level, '#B0BEC5')
        label = level_labels.get(level, 'INFO')

        log_entry = f'<span style="color: #78909C">[{timestamp}]</span> '
        log_entry += f'<span style="color: {color}">[{label}]</span> '
        log_entry += f'<span style="color: #CFD8DC">{message}</span>'

        current_text = self._log_text.text()
        if current_text == '等待数据导入...':
            self._log_text.setText(log_entry)
        else:
            self._log_text.setText(current_text + '<br>' + log_entry)

        scroll_area = self._log_text.parentWidget()
        if scroll_area:
            scroll_area.update()

    def _import_csv(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            '选择 CSV 文件',
            str(Path.cwd()),
            'CSV 文件 (*.csv);;所有文件 (*.*)'
        )

        if not file_path:
            return

        try:
            self._log_message(f'开始导入文件: {Path(file_path).name}', 'info')

            self._df = pd.read_csv(file_path, dtype=str, na_filter=False)
            self._df = self._df.replace(['', 'NaN', 'nan', 'N/A', 'n/a'], np.nan)
            self._original_df = self._df.copy()

            self._undo_stack.clear()
            self._redo_stack.clear()
            self._custom_rules.clear()
            self._display_df = None
            self._current_filter = None
            self._filter_status_label.setText('当前显示: 全部数据')
            self._operation_history.clear()

            self._file_label.setText(f'当前文件: {Path(file_path).name}')
            self._update_table()
            self._update_stats()
            self._update_ui_state(has_data=True)

            row_count = len(self._df)
            col_count = len(self._df.columns)
            self._row_count_label.setText(f'行数: {row_count}')
            self._status_bar.showMessage(f'已导入 {row_count} 行数据，共 {col_count} 列')
            self._log_message(f'导入成功: {row_count} 行，{col_count} 列', 'success')

        except Exception as e:
            self._log_message(f'导入失败: {str(e)}', 'error')
            QMessageBox.critical(self, '导入错误', f'无法读取 CSV 文件:\n{str(e)}')

    def _update_table(self):
        if self._df is not None:
            display_df = self._display_df if self._display_df is not None else self._df
            model = DataFrameModel(display_df)
            if self._custom_rules:
                model.set_custom_rules(self._custom_rules)
            self._table.setModel(model)
            self._table.horizontalHeader().resizeSections(QHeaderView.ResizeToContents)
            self._row_count_label.setText(f'行数: {len(display_df)}')

    def _calculate_stats(self) -> Dict[str, Any]:
        if self._df is None or self._df.empty:
            return {
                'total_rows': 0,
                'total_cols': 0,
                'missing_cells': 0,
                'missing_rows': 0,
                'duplicate_rows': 0,
                'anomalies': 0,
                'columns': []
            }

        total_rows = len(self._df)
        total_cols = len(self._df.columns)

        missing_cells = int(self._df.isna().sum().sum())
        missing_rows = int(self._df.isna().any(axis=1).sum())

        duplicate_rows = int(self._df.duplicated().sum())

        anomalies = 0
        column_stats = []

        for col_name in self._df.columns:
            col_data = self._df[col_name]
            col_missing = int(col_data.isna().sum())

            col_anomalies = 0
            col_details = []

            if col_name == '年龄':
                for val in col_data.dropna():
                    try:
                        num_val = float(val)
                        if num_val < 0:
                            col_anomalies += 1
                            col_details.append(f'负年龄: {val}')
                    except (ValueError, TypeError):
                        pass

            if col_name == '分数':
                for val in col_data.dropna():
                    try:
                        num_val = float(val)
                        if num_val > 100:
                            col_anomalies += 1
                            col_details.append(f'超100分: {val}')
                    except (ValueError, TypeError):
                        pass

            if col_name == '金额':
                for val in col_data.dropna():
                    try:
                        num_val = float(val)
                        if num_val < 0:
                            col_anomalies += 1
                            col_details.append(f'负金额: {val}')
                    except (ValueError, TypeError):
                        pass

            anomalies += col_anomalies

            column_stats.append({
                'name': col_name,
                'missing': col_missing,
                'anomalies': col_anomalies,
                'details': col_details
            })

        return {
            'total_rows': total_rows,
            'total_cols': total_cols,
            'missing_cells': missing_cells,
            'missing_rows': missing_rows,
            'duplicate_rows': duplicate_rows,
            'anomalies': anomalies,
            'columns': column_stats
        }

    def _update_stats(self):
        stats = self._calculate_stats()

        self._stat_rows.set_value(str(stats['total_rows']))
        self._stat_cols.set_value(str(stats['total_cols']))
        self._stat_missing.set_value(str(stats['missing_cells']))
        self._stat_duplicates.set_value(str(stats['duplicate_rows']))
        self._stat_anomalies.set_value(str(stats['anomalies']))

        detail_text = f'📊 详细数据质量报告:\n\n'
        detail_text += f'  • 总行数: {stats["total_rows"]}\n'
        detail_text += f'  • 总列数: {stats["total_cols"]}\n'
        detail_text += f'  • 缺失值单元格: {stats["missing_cells"]}\n'
        detail_text += f'  • 含缺失值的行: {stats["missing_rows"]}\n'
        detail_text += f'  • 重复行: {stats["duplicate_rows"]}\n'
        detail_text += f'  • 异常值: {stats["anomalies"]}\n\n'

        detail_text += '📋 各列统计:\n'
        for col in stats['columns']:
            issues = []
            if col['missing'] > 0:
                issues.append(f'{col["missing"]}个缺失')
            if col['anomalies'] > 0:
                issues.append(f'{col["anomalies"]}个异常')

            if issues:
                detail_text += f'  • {col["name"]}: {", ".join(issues)}\n'
            else:
                detail_text += f'  • {col["name"]}: 正常\n'

        self._detail_text.setText(detail_text.replace('\n', '<br>'))

    def _execute_operation(self, operation: str):
        if self._df is None:
            return

        operation_names = {
            'dedup': '删除重复行',
            'strip': '去除文本空格',
            'lowercase': '统一转小写',
            'uppercase': '统一转大写',
            'fill_na': '空值替换为"未知"',
            'drop_na': '删除含空值行'
        }

        op_name = operation_names.get(operation, operation)
        self._log_message(f'开始执行: {op_name}', 'info')

        details = ''
        modified = False

        try:
            self._save_state_for_undo()
            
            before_rows = len(self._df)

            if operation == 'dedup':
                duplicates_before = int(self._df.duplicated().sum())
                if duplicates_before > 0:
                    self._df = self._df.drop_duplicates(keep='first')
                    duplicates_after = int(self._df.duplicated().sum())
                    removed = duplicates_before - duplicates_after
                    details = f'删除了 {removed} 条重复行'
                    modified = True
                else:
                    self._undo_stack.pop()
                    details = '没有发现重复行'
                    self._log_message(details, 'warning')
                    return

            elif operation == 'strip':
                stripped_count = 0
                for col in self._df.columns:
                    if self._df[col].dtype == 'object':
                        for idx, val in enumerate(self._df[col]):
                            if isinstance(val, str) and (val.startswith(' ') or val.endswith(' ')):
                                self._df.at[idx, col] = val.strip()
                                stripped_count += 1
                if stripped_count > 0:
                    details = f'处理了 {stripped_count} 个含前后空格的值'
                    modified = True
                else:
                    self._undo_stack.pop()
                    details = '没有发现需要去除空格的值'
                    self._log_message(details, 'warning')
                    return

            elif operation == 'lowercase':
                converted_count = 0
                for col in self._df.columns:
                    if self._df[col].dtype == 'object':
                        for idx, val in enumerate(self._df[col]):
                            if isinstance(val, str) and val != val.lower():
                                self._df.at[idx, col] = val.lower()
                                converted_count += 1
                if converted_count > 0:
                    details = f'转换了 {converted_count} 个文本为小写'
                    modified = True
                else:
                    self._undo_stack.pop()
                    details = '没有发现需要转换为小写的值'
                    self._log_message(details, 'warning')
                    return

            elif operation == 'uppercase':
                converted_count = 0
                for col in self._df.columns:
                    if self._df[col].dtype == 'object':
                        for idx, val in enumerate(self._df[col]):
                            if isinstance(val, str) and val != val.upper():
                                self._df.at[idx, col] = val.upper()
                                converted_count += 1
                if converted_count > 0:
                    details = f'转换了 {converted_count} 个文本为大写'
                    modified = True
                else:
                    self._undo_stack.pop()
                    details = '没有发现需要转换为大写的值'
                    self._log_message(details, 'warning')
                    return

            elif operation == 'fill_na':
                na_count = int(self._df.isna().sum().sum())
                if na_count > 0:
                    self._df = self._df.fillna('未知')
                    details = f'替换了 {na_count} 个空值为"未知"'
                    modified = True
                else:
                    self._undo_stack.pop()
                    details = '没有发现需要替换的空值'
                    self._log_message(details, 'warning')
                    return

            elif operation == 'drop_na':
                na_rows_before = int(self._df.isna().any(axis=1).sum())
                if na_rows_before > 0:
                    self._df = self._df.dropna(how='any')
                    na_rows_after = int(self._df.isna().any(axis=1).sum())
                    removed = na_rows_before - na_rows_after
                    details = f'删除了 {removed} 行含空值的数据'
                    modified = True
                else:
                    self._undo_stack.pop()
                    details = '没有发现含空值的行'
                    self._log_message(details, 'warning')
                    return

            if modified:
                after_rows = len(self._df)
                self._operation_history.append({
                    'operation': operation,
                    'before': before_rows,
                    'after': after_rows,
                    'details': details
                })

                self._display_df = None
                self._current_filter = None
                self._filter_status_label.setText('当前显示: 全部数据')

                self._update_table()
                self._update_stats()
                self._comparison_card.update_comparison(op_name, before_rows, after_rows, details)
                self._log_message(f'{op_name}完成: {details}', 'success')
                self._status_bar.showMessage(f'{op_name}完成')

        except Exception as e:
            self._log_message(f'{op_name}失败: {str(e)}', 'error')
            QMessageBox.critical(self, '操作错误', f'{op_name}时发生错误:\n{str(e)}')

    def _export_csv(self):
        if self._df is None:
            QMessageBox.warning(self, '警告', '没有数据可导出')
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            '保存 CSV 文件',
            str(Path.cwd() / 'cleaned_data.csv'),
            'CSV 文件 (*.csv);;所有文件 (*.*)'
        )

        if not file_path:
            return

        reply = QMessageBox.question(
            self,
            '确认导出',
            f'确定要将 {len(self._df)} 行数据导出到以下位置吗？\n\n{file_path}',
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply == QMessageBox.No:
            return

        try:
            self._log_message(f'开始导出数据到: {Path(file_path).name}', 'info')
            self._df.to_csv(file_path, index=False, encoding='utf-8-sig')
            self._log_message(f'导出成功: {file_path}', 'success')
            self._status_bar.showMessage(f'导出成功: {Path(file_path).name}')
            QMessageBox.information(self, '导出成功', f'数据已成功导出到:\n{file_path}')

        except Exception as e:
            self._log_message(f'导出失败: {str(e)}', 'error')
            QMessageBox.critical(self, '导出错误', f'无法导出 CSV 文件:\n{str(e)}')

    def _export_quality_report(self):
        if self._df is None:
            QMessageBox.warning(self, '警告', '没有数据可导出报告')
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            '保存数据质量报告',
            str(Path.cwd() / 'data_quality_report.txt'),
            '文本文件 (*.txt);;所有文件 (*.*)'
        )

        if not file_path:
            return

        try:
            self._log_message(f'开始导出数据质量报告: {Path(file_path).name}', 'info')

            report_lines = []
            report_lines.append('=' * 80)
            report_lines.append('                        数据质量报告')
            report_lines.append('=' * 80)
            report_lines.append('')
            report_lines.append(f'生成时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
            report_lines.append('')

            stats = self._calculate_stats()

            report_lines.append('-' * 80)
            report_lines.append('一、数据概况')
            report_lines.append('-' * 80)
            report_lines.append(f'  总行数: {stats["total_rows"]}')
            report_lines.append(f'  总列数: {stats["total_cols"]}')
            report_lines.append(f'  列名: {", ".join(self._df.columns)}')
            report_lines.append('')

            report_lines.append('-' * 80)
            report_lines.append('二、数据质量统计')
            report_lines.append('-' * 80)
            report_lines.append(f'  缺失值单元格数量: {stats["missing_cells"]}')
            report_lines.append(f'  含缺失值的行数: {stats["missing_rows"]}')
            report_lines.append(f'  重复行数量: {stats["duplicate_rows"]}')
            report_lines.append(f'  异常值数量: {stats["anomalies"]}')
            report_lines.append('')

            report_lines.append('-' * 80)
            report_lines.append('三、各列详细统计')
            report_lines.append('-' * 80)
            for col in stats['columns']:
                report_lines.append(f'  【列: {col["name"]}】')
                if col['missing'] > 0:
                    report_lines.append(f'    - 缺失值: {col["missing"]} 个')
                if col['anomalies'] > 0:
                    report_lines.append(f'    - 异常值: {col["anomalies"]} 个')
                    for detail in col['details']:
                        report_lines.append(f'      * {detail}')
                if col['missing'] == 0 and col['anomalies'] == 0:
                    report_lines.append(f'    - 状态: 正常')
                report_lines.append('')

            model = self._table.model()
            if isinstance(model, DataFrameModel):
                highlight_info = model.get_highlight_info()
                cell_tags = highlight_info['cell_tags']
                highlight_rows = highlight_info['highlight_rows']

                report_lines.append('-' * 80)
                report_lines.append('四、缺失值明细')
                report_lines.append('-' * 80)
                missing_details = []
                for (row, col), tag in cell_tags.items():
                    if '空值' in tag:
                        col_name = self._df.columns[col]
                        row_num = row + 1
                        missing_details.append(f'  行 {row_num}, 列 {col_name}: {tag}')
                if missing_details:
                    for line in missing_details:
                        report_lines.append(line)
                else:
                    report_lines.append('  无缺失值')
                report_lines.append('')

                report_lines.append('-' * 80)
                report_lines.append('五、重复行明细')
                report_lines.append('-' * 80)
                if highlight_rows:
                    duplicate_rows = sorted(highlight_rows)
                    report_lines.append(f'  重复行号 (从1开始): {", ".join(str(r+1) for r in duplicate_rows)}')
                    
                    seen_groups = {}
                    for row_idx in duplicate_rows:
                        row_key = tuple(str(v) for v in self._df.iloc[row_idx])
                        if row_key not in seen_groups:
                            seen_groups[row_key] = []
                        seen_groups[row_key].append(row_idx + 1)
                    
                    report_lines.append('')
                    report_lines.append('  重复分组详情:')
                    for i, (key, rows) in enumerate(seen_groups.items(), 1):
                        if len(rows) > 1:
                            report_lines.append(f'    第 {i} 组: 行 {", ".join(map(str, rows))} 重复')
                else:
                    report_lines.append('  无重复行')
                report_lines.append('')

                report_lines.append('-' * 80)
                report_lines.append('六、异常值明细')
                report_lines.append('-' * 80)
                anomaly_details = []
                for (row, col), tag in cell_tags.items():
                    if '异常' in tag or '小于' in tag or '大于' in tag or '格式错误' in tag or '非数值' in tag or '不能为空' in tag:
                        if '空值' not in tag:
                            col_name = self._df.columns[col]
                            row_num = row + 1
                            anomaly_details.append(f'  行 {row_num}, 列 {col_name}: {tag}')
                if anomaly_details:
                    for line in anomaly_details:
                        report_lines.append(line)
                else:
                    report_lines.append('  无异常值')
                report_lines.append('')

            report_lines.append('-' * 80)
            report_lines.append('七、自定义质检规则')
            report_lines.append('-' * 80)
            if self._custom_rules:
                for col_name, rule in self._custom_rules.items():
                    report_lines.append(f'  【列: {col_name}】')
                    if rule.not_empty:
                        report_lines.append(f'    - 不能为空: 是')
                    if rule.email_format:
                        report_lines.append(f'    - 邮箱格式验证: 是')
                    if rule.numeric_range:
                        report_lines.append(f'    - 数值范围: {rule.numeric_range[0]} ~ {rule.numeric_range[1]}')
                    if rule.text_length:
                        report_lines.append(f'    - 文本长度: {rule.text_length[0]} ~ {rule.text_length[1]}')
                    report_lines.append('')
            else:
                report_lines.append('  未设置自定义质检规则')
            report_lines.append('')

            report_lines.append('-' * 80)
            report_lines.append('八、清洗操作历史')
            report_lines.append('-' * 80)
            if self._operation_history:
                operation_names = {
                    'dedup': '删除重复行',
                    'strip': '去除文本空格',
                    'lowercase': '统一转小写',
                    'uppercase': '统一转大写',
                    'fill_na': '空值替换为"未知"',
                    'drop_na': '删除含空值行'
                }
                for i, op in enumerate(self._operation_history, 1):
                    op_name = operation_names.get(op['operation'], op['operation'])
                    report_lines.append(f'  步骤 {i}: {op_name}')
                    report_lines.append(f'    - 操作前: {op["before"]} 行')
                    report_lines.append(f'    - 操作后: {op["after"]} 行')
                    report_lines.append(f'    - 详情: {op["details"]}')
                    report_lines.append('')
            else:
                report_lines.append('  暂无清洗操作记录')
            report_lines.append('')

            report_lines.append('-' * 80)
            report_lines.append('九、最终数据状态')
            report_lines.append('-' * 80)
            report_lines.append(f'  当前数据行数: {len(self._df)}')
            report_lines.append(f'  当前数据列数: {len(self._df.columns)}')
            report_lines.append(f'  最终缺失值数量: {int(self._df.isna().sum().sum())}')
            report_lines.append(f'  最终重复行数量: {int(self._df.duplicated().sum())}')
            report_lines.append('')

            report_lines.append('=' * 80)
            report_lines.append('                              报告结束')
            report_lines.append('=' * 80)

            report_content = '\n'.join(report_lines)

            with open(file_path, 'w', encoding='utf-8-sig') as f:
                f.write(report_content)

            self._log_message(f'数据质量报告导出成功: {file_path}', 'success')
            self._status_bar.showMessage(f'报告导出成功: {Path(file_path).name}')
            QMessageBox.information(self, '导出成功', f'数据质量报告已成功导出到:\n{file_path}')

        except Exception as e:
            self._log_message(f'报告导出失败: {str(e)}', 'error')
            QMessageBox.critical(self, '导出错误', f'无法导出数据质量报告:\n{str(e)}')


def main():
    setup_qt_plugins()
    app = QApplication(sys.argv)

    app.setStyle('Fusion')

    try:
        palette = app.palette()
        from PySide6.QtGui import QPalette
        palette.setColor(QPalette.ColorRole.Window, QColor('#FAFAFA'))
        palette.setColor(QPalette.ColorRole.WindowText, QColor('#212121'))
        palette.setColor(QPalette.ColorRole.Base, QColor('#FFFFFF'))
        palette.setColor(QPalette.ColorRole.AlternateBase, QColor('#F5F5F5'))
        palette.setColor(QPalette.ColorRole.ToolTipBase, QColor('#FFFFFF'))
        palette.setColor(QPalette.ColorRole.ToolTipText, QColor('#212121'))
        palette.setColor(QPalette.ColorRole.Text, QColor('#212121'))
        palette.setColor(QPalette.ColorRole.Button, QColor('#F5F5F5'))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor('#212121'))
        palette.setColor(QPalette.ColorRole.BrightText, QColor('#FFFFFF'))
        palette.setColor(QPalette.ColorRole.Highlight, QColor('#2196F3'))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor('#FFFFFF'))
        app.setPalette(palette)
    except Exception:
        pass

    window = DataCleaningAssistant()
    window.show()

    sys.exit(app.exec())


if __name__ == '__main__':
    main()
