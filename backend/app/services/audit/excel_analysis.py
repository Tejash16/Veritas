import re
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import structlog
from openpyxl import load_workbook
from sklearn.cluster import DBSCAN

# Configure logging
logger = structlog.get_logger()

@dataclass
class CellContext:
    """Data class to store cell context information"""
    sheet_name: str
    table_title: str
    row_headers: List[str]
    col_headers: List[str]
    value: Any
    data_type: str
    cell_address: str
    full_context: str
    confidence_score: float = 0.0

@dataclass
class AnalysisResult:
    """Data transfer object for analysis results.

    contexts: serializable cell-context dicts (embedded and stored in pgvector
    by services/ai/embeddings.py — this module does no AI work).
    """
    contexts: List[Dict[str, Any]]
    count: int

class ExcelAuditSystem:
    """
    Pure-CPU Excel structure analysis: table detection (DBSCAN) + per-cell
    context extraction. Embedding and storage happen in services/ai.
    """

    def __init__(self):
        """Initialize the audit system"""
        self.context_database: List[Dict[str, Any]] = []

        # Data type patterns (fixed regex with raw strings)
        self.data_patterns = {
            'percentage': r'^[\d.,]+%$',
            'currency': r'^[\$₹€£][\d,.]+ *[KMB]?$',
            'ratio': r'^[\d.]+:[\d.]+$|^[\d.]+x$',
            'decimal': r'^[\d.,]+$',
            'growth': r'^[+-]?[\d.,]+%?$',
            'integer': r'^[\d,]+$'
        }

    @staticmethod
    def _extract_sheet_data(excel_file_path: str, sheet_name: str) -> Dict[str, Any]:
        """
        Extract sheet data in a serializable format
        This runs in the main process before multiprocessing
        """
        workbook = load_workbook(excel_file_path, data_only=True)
        worksheet = workbook[sheet_name]
        
        # Extract all cell data with metadata
        cell_data = []
        for row in worksheet.iter_rows():
            row_data = []
            for cell in row:
                value = cell.value
                row_data.append({
                    'value': cell.value,
                    'row': cell.row,
                    'column': cell.column,
                    'column_letter': getattr(cell, 'column_letter', None) or (cell.coordinate[0] if value else None)
                })
            cell_data.append(row_data)
        
        return {
            'sheet_name': sheet_name,
            'cell_data': cell_data,
            'max_row': worksheet.max_row,
            'max_column': worksheet.max_column
        }

    @staticmethod
    def process_sheet(sheet_data: Dict[str, Any], data_patterns: Dict[str, str]) -> Tuple[str, List[Dict], int]:
        """
        Process one sheet: detect tables, extract contexts
        This is a static method that can be pickled for multiprocessing
        """
        sheet_name = sheet_data['sheet_name']
        cell_data = sheet_data['cell_data']
        
        # Detect tables using the cell data
        tables = ExcelAuditSystem._detect_tables_from_data(cell_data)
        
        # Extract contexts
        contexts = []
        for table in tables:
            contexts.extend(
                ExcelAuditSystem._extract_context_from_data(
                    cell_data, table, sheet_name, data_patterns
                )
            )
        
        # Return contexts as dicts (serializable)
        context_dicts = [
            {
                'sheet_name': c.sheet_name,
                'table_title': c.table_title,
                'row_headers': c.row_headers,
                'col_headers': c.col_headers,
                'value': c.value,
                'data_type': c.data_type,
                'cell_address': c.cell_address,
                'full_context': c.full_context,
                'confidence_score': c.confidence_score
            }
            for c in contexts
        ]
        
        return (sheet_name, context_dicts, len(tables))

    def analyse_excel_comprehensive(
        self,
        excel_file_path: str,
        progress_callback=None,
    ) -> AnalysisResult:
        """
        Main entry point for comprehensive Excel analysis
        OPTIMIZED: Load workbook once, extract data, then parallelize
        Args:
            excel_file_path: Path to Excel file
            progress_callback: Optional callback(phase, current, total, message) for progress updates
        """
        logger.info(f"Starting comprehensive analysis of: {excel_file_path}")

        try:
            self.context_database.clear()

            # 🔹 OPTIMIZATION 1: Load workbook ONCE in main process
            logger.info("Loading workbook and extracting sheet data...")
            if progress_callback:
                progress_callback("loading", 0, 0, "Loading Excel workbook...")

            workbook = load_workbook(excel_file_path, data_only=True)
            sheetnames = workbook.sheetnames
            total_sheets = len(sheetnames)

            # Extract all sheet data into serializable format
            sheets_data = []
            for idx, sheet_name in enumerate(sheetnames):
                sheet_data = self._extract_sheet_data(excel_file_path, sheet_name)
                sheets_data.append(sheet_data)
                if progress_callback:
                    progress_callback(
                        "extracting_sheets",
                        idx + 1,
                        total_sheets,
                        f"Extracting sheet {idx + 1}/{total_sheets}: {sheet_name}"
                    )

            del workbook  # Free memory
            logger.info(f"Extracted data from {len(sheets_data)} sheets")

            analysis_results = {
                'file_path': excel_file_path,
                'sheets_processed': 0,
                'tables_detected': 0,
                'contexts_extracted': 0,
                'processing_status': 'success'
            }

            # 🔹 Parallel processing across sheets with extracted data
            if progress_callback:
                progress_callback("processing_sheets", 0, total_sheets, "Processing Excel sheets...")

            with ProcessPoolExecutor(max_workers=2) as executor:
                futures = {
                    executor.submit(
                        ExcelAuditSystem.process_sheet,
                        sheet_data,
                        self.data_patterns
                    ): sheet_data['sheet_name']
                    for sheet_data in sheets_data
                }

                for f in as_completed(futures):
                    sheet_name, context_dicts, tables_count = f.result()

                    # Contexts stay as serializable dicts — the caller embeds
                    # and stores them via services/ai/embeddings.py.
                    contexts = context_dicts

                    self.context_database.extend(contexts)
                    analysis_results['contexts_extracted'] += len(contexts)
                    analysis_results['tables_detected'] += tables_count
                    analysis_results['sheets_processed'] += 1
                    logger.info(f"Finished sheet: {sheet_name} | Contexts: {len(contexts)}")

                    # Update progress
                    if progress_callback:
                        progress_callback(
                            "processing_sheets",
                            analysis_results['sheets_processed'],
                            total_sheets,
                            f"Processed {analysis_results['sheets_processed']}/{total_sheets} sheets ({analysis_results['contexts_extracted']} cells extracted)"
                        )

            return AnalysisResult(
                contexts=list(self.context_database),
                count=len(self.context_database),
            )

        except Exception as e:
            logger.error(f"Error in comprehensive analysis: {str(e)}")
            raise

    @staticmethod
    def _detect_tables_from_data(cell_data: List[List[Dict]]) -> List[Dict[str, Any]]:
        """Multi-stage table detection from cell data"""
        tables = []

        # Get all non-empty cells
        non_empty_cells = []
        for row_idx, row in enumerate(cell_data):
            for col_idx, cell in enumerate(row):
                if cell['value'] is not None and str(cell['value']).strip():
                    non_empty_cells.append((
                        cell['row'], 
                        cell['column'], 
                        cell['value']
                    ))

        if not non_empty_cells:
            return tables

        # Stage 1: Find data regions using clustering
        coordinates = np.array([(row, col) for row, col, _ in non_empty_cells])

        if len(coordinates) > 5:
            try:
                clustering = DBSCAN(eps=3, min_samples=3).fit(coordinates)
                labels = clustering.labels_

                # Group cells by cluster
                clusters = {}
                for i, label in enumerate(labels):
                    if label != -1:
                        if label not in clusters:
                            clusters[label] = []
                        clusters[label].append(non_empty_cells[i])

                # Extract table boundaries for each cluster
                for cluster_id, cells in clusters.items():
                    if len(cells) >= 6:
                        table = ExcelAuditSystem._extract_table_boundaries(cells)
                        if table:
                            table['type'] = ExcelAuditSystem._classify_table_type(cells)
                            tables.append(table)

            except Exception as e:
                logger.warning(f"Clustering failed, using fallback method: {str(e)}")
                table = ExcelAuditSystem._extract_table_boundaries(non_empty_cells)
                if table:
                    table['type'] = 'mixed'
                    tables.append(table)

        return tables

    @staticmethod
    def _extract_table_boundaries(cells: List[Tuple]) -> Optional[Dict[str, Any]]:
        """Extract table boundaries from cell list"""
        if not cells:
            return None

        rows = [cell[0] for cell in cells]
        cols = [cell[1] for cell in cells]

        return {
            'min_row': min(rows),
            'max_row': max(rows),
            'min_col': min(cols),
            'max_col': max(cols),
            'cells': cells,
            'size': len(cells)
        }

    @staticmethod
    def _classify_table_type(cells: List[Tuple]) -> str:
        """Classify table type based on content patterns"""
        values = [str(cell[2]).lower() for cell in cells if cell[2] is not None]

        financial_keywords = ['ratio', 'growth', 'mix', 'profit', 'revenue', 'pbt']
        percentage_count = sum(1 for v in values if '%' in v)

        if any(keyword in ' '.join(values) for keyword in financial_keywords):
            if percentage_count > len(values) * 0.3:
                return 'financial_ratios'
            else:
                return 'financial_summary'
        elif percentage_count > len(values) * 0.5:
            return 'percentage_table'
        else:
            return 'data_table'

    @staticmethod
    def _extract_context_from_data(cell_data: List[List[Dict]], table: Dict[str, Any], 
                                   sheet_name: str, data_patterns: Dict[str, str]) -> List[CellContext]:
        """Hierarchical context building for each cell"""
        contexts = []

        # Find table title
        table_title = ExcelAuditSystem._get_table_title_from_data(cell_data, table)

        # Process each cell in the table
        for row_idx in range(table['min_row'] - 1, table['max_row']):  # -1 for 0-indexing
            if row_idx >= len(cell_data):
                continue
                
            for col_idx in range(table['min_col'] - 1, table['max_col']):  # -1 for 0-indexing
                if col_idx >= len(cell_data[row_idx]):
                    continue
                    
                cell = cell_data[row_idx][col_idx]

                if cell['value'] is not None:
                    # Get hierarchical headers
                    row_headers = ExcelAuditSystem._get_row_hierarchy_from_data(
                        cell_data, table, cell['row']
                    )
                    col_headers = ExcelAuditSystem._get_col_hierarchy_from_data(
                        cell_data, table, cell['column']
                    )

                    # Classify data type
                    data_type = ExcelAuditSystem._classify_data_types_static(
                        cell['value'], data_patterns
                    )

                    # Build full context string
                    full_context = ExcelAuditSystem._build_context_string(
                        sheet_name, table_title, row_headers, col_headers,
                        cell['value'], data_type, table['type']
                    )

                    context = CellContext(
                        sheet_name=sheet_name,
                        table_title=table_title,
                        row_headers=row_headers,
                        col_headers=col_headers,
                        value=cell['value'],
                        data_type=data_type,
                        cell_address=f"{cell['column_letter']}{cell['row']}",
                        full_context=full_context
                    )

                    contexts.append(context)

        return contexts

    @staticmethod
    def _get_table_title_from_data(cell_data: List[List[Dict]], table: Dict[str, Any]) -> str:
        """Extract table title from above the table region"""
        for row_offset in range(1, 4):
            title_row = table['min_row'] - row_offset - 1  # -1 for 0-indexing
            if title_row >= 0 and title_row < len(cell_data):
                for col_idx in range(table['min_col'] - 1, table['max_col']):
                    if col_idx < len(cell_data[title_row]):
                        cell = cell_data[title_row][col_idx]
                        if cell['value'] and isinstance(cell['value'], str):
                            title = str(cell['value']).strip()
                            if len(title) > 3 and not title.replace('.', '').isdigit():
                                return title

        return f"Table_{table['min_row']}_{table['min_col']}"

    @staticmethod
    def _get_row_hierarchy_from_data(cell_data: List[List[Dict]], table: Dict[str, Any], 
                                    row_num: int) -> List[str]:
        """Get hierarchical row headers"""
        headers = []
        row_idx = row_num - 1  # Convert to 0-index

        if row_idx < len(cell_data):
            for col_offset in range(min(3, table['max_col'] - table['min_col'] + 1)):
                col_idx = table['min_col'] - 1 + col_offset
                if col_idx < len(cell_data[row_idx]):
                    cell = cell_data[row_idx][col_idx]
                    if cell['value'] and isinstance(cell['value'], str):
                        header = str(cell['value']).strip()
                        if header and not ExcelAuditSystem._is_numeric_value_static(header):
                            headers.append(header)
                            break

        return headers if headers else ['Unknown_Row']

    @staticmethod
    def _get_col_hierarchy_from_data(cell_data: List[List[Dict]], table: Dict[str, Any], 
                                    col_num: int) -> List[str]:
        """
        Improved column header extraction:
        - Detect the 'Column Labels' row in the table (if present)
        - Collect header text from a few rows below it (header depth)
        - If the exact (row, col) header cell is empty/numeric, search left then right
        across the same header row to find the nearest non-numeric header (handles merged/blank header cells)
        - Also look above the 'Column Labels' row for a higher-level label (e.g. 'Sum of GWP') and prepend it
        """
        headers: List[str] = []
        col_idx = col_num - 1  # Convert to 0-index

        # Helper to test a cell value as candidate header
        def is_valid_header(val):
            return isinstance(val, str) and val.strip() and not ExcelAuditSystem._is_numeric_value_static(val.strip())

        # 1) Find any 'Column Labels' marker within table bounds (case-insensitive)
        found_col_label_row = None
        for row_idx in range(table['min_row'] - 1, table['max_row']):
            if row_idx < len(cell_data):
                # Search across the table columns in this row for marker
                for scan_col in range(table['min_col'] - 1, table['max_col']):
                    if scan_col < len(cell_data[row_idx]):
                        v = cell_data[row_idx][scan_col]['value']
                        if isinstance(v, str) and 'column label' in v.lower():
                            found_col_label_row = row_idx
                            break
            if found_col_label_row is not None:
                break

        # 2) If found, consider N rows below the marker as header rows (header depth)
        header_depth = 2  # you can increase to 3 if needed
        if found_col_label_row is not None:
            first_header_row = found_col_label_row + 1
            last_header_row = min(found_col_label_row + header_depth, table['max_row'] - 1)

            # For each header row (top-to-bottom), try to get header for this column
            for header_row_idx in range(first_header_row, last_header_row + 1):
                if header_row_idx < len(cell_data):
                    # direct cell first
                    if col_idx < len(cell_data[header_row_idx]):
                        val = cell_data[header_row_idx][col_idx]['value']
                        if is_valid_header(val):
                            headers.append(str(val).strip())
                            # continue to collect lower-level headers if any
                            continue

                    # If direct cell not valid, search left then right across the row within table bounds
                    found_nearest = None
                    # left search
                    for c in range(col_idx - 1, table['min_col'] - 2, -1):
                        if c < 0 or c >= len(cell_data[header_row_idx]):
                            continue
                        v = cell_data[header_row_idx][c]['value']
                        if is_valid_header(v):
                            found_nearest = str(v).strip()
                            break
                    # right search if not found on left
                    if found_nearest is None:
                        for c in range(col_idx + 1, table['max_col']):
                            if c < 0 or c >= len(cell_data[header_row_idx]):
                                continue
                            v = cell_data[header_row_idx][c]['value']
                            if is_valid_header(v):
                                found_nearest = str(v).strip()
                                break
                    if found_nearest:
                        headers.append(found_nearest)
                        continue

        # 3) Try to capture a higher-level header above the Column Labels marker (e.g., 'Sum of GWP')
        if found_col_label_row is not None:
            for look_up in range(1, 4):  # check up to 3 rows above the marker
                candidate_row = found_col_label_row - look_up
                if candidate_row >= 0 and candidate_row < len(cell_data):
                    # Prefer the cell in the same column; otherwise try nearest non-numeric in that row
                    if col_idx < len(cell_data[candidate_row]):
                        v = cell_data[candidate_row][col_idx]['value']
                        if is_valid_header(v):
                            headers.insert(0, str(v).strip())  # prepend as higher-level header
                            break
                    # otherwise search left/right in that row
                    found_higher = None
                    for c in range(table['min_col'] - 1, table['max_col']):
                        if c < len(cell_data[candidate_row]):
                            v = cell_data[candidate_row][c]['value']
                            if is_valid_header(v):
                                found_higher = str(v).strip()
                                break
                    if found_higher:
                        headers.insert(0, found_higher)
                        break

        # 4) Fallback to original lightweight logic if still nothing found
        if not headers:
            for row_offset in range(min(3, table['max_row'] - table['min_row'] + 1)):
                row_idx = table['min_row'] - 1 + row_offset
                if row_idx < len(cell_data) and col_idx < len(cell_data[row_idx]):
                    cell = cell_data[row_idx][col_idx]
                    if cell['value'] and isinstance(cell['value'], str):
                        header = str(cell['value']).strip()
                        if header and not ExcelAuditSystem._is_numeric_value_static(header):
                            headers.append(header)
                            break

        return headers if headers else ['Unknown_Col']


    @staticmethod
    def _classify_data_types_static(value: Any, data_patterns: Dict[str, str]) -> str:
        """Handle percentages, ratios, amounts classification"""
        if value is None:
            return 'empty'

        value_str = str(value).strip()

        for data_type, pattern in data_patterns.items():
            if re.match(pattern, value_str, re.IGNORECASE):
                return data_type

        if isinstance(value, str) and not value_str.replace(' ', '').replace('.', '').replace(',', '').isdigit():
            return 'text'

        return 'unknown'

    @staticmethod
    def _is_numeric_value_static(value_str: str) -> bool:
        """Check if string represents a numeric value"""
        patterns = [
            r'^[\d.,]+%$',
            r'^[\$₹€£][\d,.]+ *[KMB]?$',
            r'^[\d.]+:[\d.]+$|^[\d.]+x$',
            r'^[\d.,]+$',
            r'^[+-]?[\d.,]+%?$',
            r'^[\d,]+$'
        ]
        for pattern in patterns:
            if re.match(pattern, value_str, re.IGNORECASE):
                return True
        return False

    @staticmethod
    def _build_context_string(sheet_name: str, table_title: str,
                            row_headers: List[str], col_headers: List[str],
                            value: Any, data_type: str, table_type: str) -> str:
        """Builds a semantically rich context string for embedding."""
        parts = []
        
        # Add meaningful row context
        if row_headers:
            parts.append(" ".join(row_headers))
        
        # Add meaningful column context  
        if col_headers:
            parts.append(" ".join(col_headers))
        
        # Add table context if meaningful
        if table_title and not table_title.startswith("Table_"):
            parts.append(table_title)
        
        # Add value with its type context
        if data_type in ['percentage', 'growth']:
            parts.append(f"{value} percentage")
        elif data_type == 'currency':
            parts.append(f"{value} amount")
        
        return " ".join(parts)

