from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter

from agent_tools.common.io import fingerprint
from agent_tools.common.table import headers
from agent_tools.verification import cell_values_match
from core.logger import get_logger
from .excel_decorators import handle_excel_operation
from .excel_exceptions import ExcelWriteError
from .workbook_write import create_workbook, excel_value, verified_edit

logger = get_logger(__name__)


@dataclass
class CellUpdate:
    """单元格更新信息"""
    sheet_name: str
    row: int
    column: int | str  # 可以是列索引或列名
    value: Any
    preserve_style: bool = True


# ==================== Excel 编辑器（高级功能） ====================
class ExcelEditor:
    """
    Excel写入器（高级功能）
    提供更复杂的Excel写入功能，如样式、公式、命名区域等
    Windows 使用独立 Excel 写入副本，openpyxl 独立回读。
    """
    
    def __init__(self):
        """初始化Excel写入器"""
        self.last_update_status = "not_run"
    
    @handle_excel_operation
    def create_validation_template(self, output_path: Path, sheet_name: str = "Sheet1",
                                   columns=None, *, template=None) -> bool:
        labels = [name or f"Column{i}" for i, name in enumerate(columns or (), 1)]
        create_workbook(output_path, sheet_name=sheet_name or "Sheet1", columns=labels, template=template)
        return True

    @handle_excel_operation
    def update_parameter_sheet(
        self,
        file_path: Path,
        sheet_name: str,
        parameter_data: Dict[str, List[str]],
        create_named_ranges: bool = True
    ) -> bool:
        """
        更新参数表工作表并创建命名区域
        
        Args:
            file_path: Excel文件路径
            sheet_name: 工作表名称（如"参数表"）
            parameter_data: 参数数据 {参数类型: [参数值列表]}
            create_named_ranges: 是否创建命名区域
            
        Returns:
            bool: 是否更新成功
        """
        self.last_update_status = "failed"
        digest = fingerprint(file_path)
        with closing(load_workbook(file_path)) as source:
            names = list(source.sheetnames)
            if sheet_name in names and self._parameter_sheet_matches(
                source, source[sheet_name], sheet_name, parameter_data, create_named_ranges
            ):
                self.last_update_status = "unchanged"
                return True
        adding = sheet_name not in names
        if adding:
            names.append(sheet_name)
        formulas = {
            key + "List": self._named_range_formula(sheet_name, i)
            for i, (key, values) in enumerate(parameter_data.items(), 1)
            if create_named_ranges and values
        }

        def edit_excel(book):
            import pythoncom
            from win32com.client import VARIANT
            from agent_tools.workbook.excel import select_single_worksheet
            active = book.ActiveSheet
            if adding:
                # Late-bound Excel may execute Add as a property before it sees After.
                sheets = book.Worksheets
                sheets._FlagAsMethod("Add")
                missing = VARIANT(pythoncom.VT_ERROR, -2147352572)  # DISP_E_PARAMNOTFOUND
                sheet = sheets.Add(missing, book.Sheets.Item(book.Sheets.Count), 1, -4167)
                sheet.Name = sheet_name
            else:
                sheet = book.Worksheets.Item(sheet_name)
                if sheet.Visible == -1:
                    select_single_worksheet(sheet)
                sheet.UsedRange.ClearContents()
            for col, (key, values) in enumerate(parameter_data.items(), 1):
                cells = sheet.Range(sheet.Cells(1, col), sheet.Cells(len(values) + 1, col))
                cells.Value2 = tuple((excel_value(v),) for v in [key, *values])
                cells.HorizontalAlignment = -4108
                cells.VerticalAlignment = -4108
            for name, formula in formulas.items():
                book.Names.Add(Name=name, RefersTo="=" + formula)
            active.Activate()

        def edit_portable(book):
            from openpyxl.workbook.defined_name import DefinedName
            sheet = book.create_sheet(sheet_name) if adding else book[sheet_name]
            for cell in sheet._cells.values():
                cell.value = None
            for col, (key, values) in enumerate(parameter_data.items(), 1):
                for row, value in enumerate([key, *values], 1):
                    cell = sheet.cell(row, col, value)
                    if isinstance(value, str):
                        cell.data_type = 's'
                    cell.alignment = Alignment(horizontal='center', vertical='center')
            for name, formula in formulas.items():
                book.defined_names[name] = DefinedName(name=name, attr_text=formula)

        def verify(book):
            if book.sheetnames != names or not self._parameter_sheet_matches(
                book, book[sheet_name], sheet_name, parameter_data, create_named_ranges
            ):
                raise ExcelWriteError("参数表、命名区域或工作表顺序回读不一致")

        verified_edit(file_path, digest, [{"sheet": sheet_name, "op": "sync_parameters"}],
                      edit_excel, edit_portable, verify)
        self.last_update_status = "updated"
        return True

    def _parameter_sheet_matches(
        self,
        wb: Workbook,
        ws,
        sheet_name: str,
        parameter_data: Dict[str, List[str]],
        create_named_ranges: bool,
    ) -> bool:
        """检查参数表内容及预期命名区域是否与目标状态完全一致。"""
        expected_columns = list(parameter_data.items())
        expected_column_count = len(expected_columns)
        expected_row_count = max(
            (len(values) + 1 for _, values in expected_columns),
            default=0,
        )

        for col_idx, (param_type, param_values) in enumerate(expected_columns, 1):
            if ws.cell(row=1, column=col_idx).value != param_type:
                return False
            for row_idx, expected_value in enumerate(param_values, 2):
                if ws.cell(row=row_idx, column=col_idx).value != expected_value:
                    return False

        for row in ws.iter_rows(
            min_row=1,
            max_row=max(ws.max_row, expected_row_count, 1),
            min_col=1,
            max_col=max(ws.max_column, expected_column_count, 1),
        ):
            for cell in row:
                if cell.row <= expected_row_count and cell.column <= expected_column_count:
                    _, values = expected_columns[cell.column - 1]
                    allowed_row_count = len(values) + 1
                    if cell.row <= allowed_row_count:
                        continue
                if cell.value is not None:
                    return False

        if create_named_ranges:
            for col_idx, (param_type, param_values) in enumerate(expected_columns, 1):
                if not param_values:
                    continue
                range_name = f"{param_type}List"
                defined_name = wb.defined_names.get(range_name)
                if (
                    defined_name is None
                    or defined_name.attr_text
                    != self._named_range_formula(sheet_name, col_idx)
                ):
                    return False

        return True

    @staticmethod
    def _named_range_formula(sheet_name: str, col_idx: int) -> str:
        col_letter = get_column_letter(col_idx)
        return (
            f"OFFSET({sheet_name}!${col_letter}$2,0,0,"
            f"COUNTA({sheet_name}!${col_letter}:${col_letter})-1,1)"
        )

    def get_header_row(self, file_path: Path, sheet_name: str) -> List[str]:
        """
        获取工作表的表头（第一行）
        
        Args:
            file_path: Excel 文件路径
            sheet_name: 工作表名称
            
        Returns:
            List[str]: 表头列名列表
        """
        try:
            wb = load_workbook(file_path, read_only=True, data_only=True)
            
            if sheet_name not in wb.sheetnames:
                wb.close()
                logger.error(f"工作表不存在：{sheet_name}")
                return []
            
            ws = wb[sheet_name]
            
            # 读取第一行作为表头
            headers = []
            for cell in ws[1]:
                value = cell.value
                headers.append(str(value).strip() if value else "")
            
            wb.close()
            logger.debug(f"获取表头：{sheet_name}, 列数：{len(headers)}")
            
            return headers
            
        except Exception as e:
            logger.error(f"获取表头失败：{file_path} -> {sheet_name}", exc_info=True)
            return []

    def find_column_index(self, file_path: Path, sheet_name: str, column_name: str) -> Optional[int]:
        """
        通过表头查找列索引（从 1 开始，openpyxl 格式）
        
        Args:
            file_path: Excel 文件路径
            sheet_name: 工作表名称
            column_name: 列名（表头中的名称）
            
        Returns:
            Optional[int]: 列索引（从 1 开始），未找到返回 None
        """
        try:
            headers = self.get_header_row(file_path, sheet_name)
            
            # 查找匹配的列
            for idx, header in enumerate(headers, 1):
                if header == column_name:
                    logger.debug(f"找到列 '{column_name}' 在位置 {idx}")
                    return idx
            
            logger.debug(f"未找到列 '{column_name}'，可用列：{headers}")
            return None
            
        except Exception as e:
            logger.error(f"查找列索引失败：{column_name}", exc_info=True)
            return None

    def get_cell_value(self, file_path: Path, sheet_name: str, row: int, column: int | str) -> Any:
        """
        获取单元格值
        
        Args:
            file_path: Excel 文件路径
            sheet_name: 工作表名称
            row: 行号（从 1 开始）
            column: 列索引（从 1 开始）或列名
            
        Returns:
            Any: 单元格值，如果单元格为空则返回 None
        """
        try:
            # 如果是列名，先转换为索引
            if isinstance(column, str):
                col_idx = self.find_column_index(file_path, sheet_name, column)
                if col_idx is None:
                    return None
            else:
                col_idx = column
            
            wb = load_workbook(file_path, read_only=True, data_only=True)
            
            if sheet_name not in wb.sheetnames:
                wb.close()
                return None
            
            ws = wb[sheet_name]
            cell_value = ws.cell(row=row, column=col_idx).value
            
            wb.close()
            return cell_value
            
        except Exception as e:
            logger.error(f"获取单元格值失败：{file_path} -> ({row}, {column})", exc_info=True)
            return None

    def get_row_data(self, file_path: Path, sheet_name: str, row: int) -> Dict[str, Any]:
        """
        获取整行数据（字典格式）
        
        Args:
            file_path: Excel 文件路径
            sheet_name: 工作表名称
            row: 行号（从 1 开始）
            
        Returns:
            Dict[str, Any]: {列名：单元格值} 的字典
        """
        try:
            headers = self.get_header_row(file_path, sheet_name)
            row_data = {}
            
            wb = load_workbook(file_path, read_only=True, data_only=True)
            
            if sheet_name not in wb.sheetnames:
                wb.close()
                return {}
            
            ws = wb[sheet_name]
            
            # 读取该行的所有单元格
            for col_idx, header in enumerate(headers, 1):
                if header:  # 只读取有表头的列
                    cell_value = ws.cell(row=row, column=col_idx).value
                    row_data[header] = cell_value
            
            wb.close()
            return row_data
            
        except Exception as e:
            logger.error(f"获取行数据失败：{file_path} -> row {row}", exc_info=True)
            return {}

    @handle_excel_operation
    def update_cell(self, 
                   file_path: Path, 
                   sheet_name: str,
                   row: int, 
                   column: int | str, 
                   value: Any,
                   preserve_style: bool = True) -> bool:
        """
        精确修改单个单元格
        
        Args:
            file_path: Excel 文件路径
            sheet_name: 工作表名称
            row: 行号（从 1 开始）
            column: 列索引（从 1 开始）或列名
            value: 新的值
            preserve_style: 是否保留原有样式（默认 True）
            
        Returns:
            bool: 是否更新成功
        """
        return self.update_cells_batch(file_path, [CellUpdate(sheet_name, row, column, value, preserve_style)])

    @handle_excel_operation
    def update_cells_batch(self, file_path: Path, updates: List[CellUpdate]) -> bool:
        if not updates:
            return True
        digest = fingerprint(file_path)
        targets = defaultdict(dict)
        with closing(load_workbook(file_path)) as source:
            names = source.sheetnames
            columns = {}
            for update in updates:
                name = update.sheet_name
                if name not in names:
                    raise ExcelWriteError(f"工作表不存在：{name}")
                col = update.column
                if isinstance(col, str):
                    if name not in columns:
                        columns[name] = headers(source[name])
                    if col not in columns[name]:
                        raise ExcelWriteError(f"列不存在：{name}/{col}")
                    col = columns[name][col]
                if not 1 <= col <= 16384 or not 1 <= update.row <= 1048576:
                    raise ExcelWriteError(f"超出 Excel 范围：{name} ({update.row}, {col})")
                address = f"{get_column_letter(col)}{update.row}"
                targets[name][address] = None if update.value == "" else update.value
            operations = []
            for name, cells in targets.items():
                for address, value in list(cells.items()):
                    if cell_values_match(source[name][address].value, value):
                        del cells[address]
                    else:
                        operations.append({"sheet": name, "cell": address})
        if not operations:
            return True

        def edit_excel(book):
            from agent_tools.workbook.excel import select_single_worksheet
            active = book.ActiveSheet
            for name, cells in targets.items():
                if not cells:
                    continue
                sheet = book.Worksheets.Item(name)
                select_single_worksheet(sheet)
                for address, value in cells.items():
                    if value is None:
                        sheet.Range(address).ClearContents()
                    else:
                        sheet.Range(address).Value2 = excel_value(value)
            active.Activate()

        def edit_portable(book):
            for name, cells in targets.items():
                for address, value in cells.items():
                    cell = book[name][address]
                    cell.value = value
                    if isinstance(value, str):
                        cell.data_type = 's'

        def verify(book):
            if book.sheetnames != names:
                raise ExcelWriteError("工作表名称或顺序发生变化")
            for name, cells in targets.items():
                for address, value in cells.items():
                    cell = book[name][address]
                    if cell.data_type == 'f' or not cell_values_match(cell.value, value):
                        raise ExcelWriteError(f"目标值回读不一致：{name}!{address}")

        verified_edit(file_path, digest, operations, edit_excel, edit_portable, verify)
        return True
