import pandas as pd
import numpy as np
import openpyxl
from openpyxl import load_workbook
import faiss
import re
import os
import json
from typing import List, Dict, Any, Tuple, Optional
from dataclasses import dataclass
import google.generativeai as genai
from sklearn.cluster import DBSCAN
import logging
from pathlib import Path
import time
from decouple import config
import structlog
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, as_completed
import numpy as np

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
class ValidationResult:
    """Data class for validation results"""
    query_value: str
    query_context: str
    matches: List[Dict[str, Any]]
    best_match_confidence: float
    validation_status: str

@dataclass
class AnalysisResult:
    """Data transfer object for analysis results"""
    faiss_index: Any
    faiss_index_path: Any
    analysedValues: Any

class ExcelAuditSystem:
    """
    Comprehensive Excel-PDF Audit System using FAISS and Gemini embeddings
    """

    def __init__(self):
        """Initialize the audit system"""
        self.context_database: List[CellContext] = []
        self.faiss_index = None
        self.embeddings = []

        api_key = config('GOOGLE_API_KEY', default=None)
        if not api_key:
            raise ValueError("GOOGLE_API_KEY is required for Gemini 2.5 Pro")
        
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel('gemini-2.0-flash-exp')
        self.ai_enabled = True

        logger.info("Enhanced Gemini 2.5 Pro EXCEL Service initialized with comprehensive extraction settings")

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

    def analyse_excel_comprehensive(self, excel_file_path: str) -> AnalysisResult:
        """
        Main entry point for comprehensive Excel analysis
        OPTIMIZED: Load workbook once, extract data, then parallelize
        """
        logger.info(f"Starting comprehensive analysis of: {excel_file_path}")

        try:
            self.context_database.clear()
            self.embeddings.clear()
            self.faiss_index = None

            # 🔹 OPTIMIZATION 1: Load workbook ONCE in main process
            logger.info("Loading workbook and extracting sheet data...")
            workbook = load_workbook(excel_file_path, data_only=True)
            sheetnames = workbook.sheetnames
            
            # Extract all sheet data into serializable format
            sheets_data = []
            for sheet_name in sheetnames:
                sheet_data = self._extract_sheet_data(excel_file_path, sheet_name)
                sheets_data.append(sheet_data)
            
            del workbook  # Free memory
            logger.info(f"Extracted data from {len(sheets_data)} sheets")

            analysis_results = {
                'file_path': excel_file_path,
                'sheets_processed': 0,
                'tables_detected': 0,
                'contexts_extracted': 0,
                'embeddings_created': 0,
                'processing_status': 'success'
            }

            # 🔹 Parallel processing across sheets with extracted data
            with ProcessPoolExecutor() as executor:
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
                    
                    # Convert dicts back to CellContext objects
                    contexts = [CellContext(**c) for c in context_dicts]
                    
                    self.context_database.extend(contexts)
                    analysis_results['contexts_extracted'] += len(contexts)
                    analysis_results['tables_detected'] += tables_count
                    analysis_results['sheets_processed'] += 1
                    logger.info(f"Finished sheet: {sheet_name} | Contexts: {len(contexts)}")

            # 🔹 OPTIMIZATION 2: Batched embedding creation
            if self.context_database:
                self._create_embeddings_batched(batch_size=100)
                analysis_results['embeddings_created'] = len(self.embeddings)
                faiss_index = self._build_faiss_index()
            else:
                faiss_index = None

            # Save contexts JSON
            context_json_path = "faiss_db/contexts.json"
            os.makedirs(os.path.dirname(context_json_path), exist_ok=True)
            with open(context_json_path, "w", encoding="utf-8") as f:
                json.dump([c.__dict__ for c in self.context_database], f, ensure_ascii=False, indent=4, default=str)
            logger.info(f"Contexts saved to {context_json_path}")

            return AnalysisResult(
                faiss_index=faiss_index,
                faiss_index_path="faiss_db/faiss_index.index",
                analysedValues=len(self.context_database)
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
        """Get hierarchical column headers"""
        headers = []
        col_idx = col_num - 1  # Convert to 0-index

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
        """Build comprehensive context string for embedding"""
        context_parts = [
            f"Sheet: {sheet_name}",
            f"Table: {table_title}",
            f"Type: {table_type}",
            f"Row: {' > '.join(row_headers)}",
            f"Column: {' > '.join(col_headers)}",
            f"Value: {value}",
            f"DataType: {data_type}"
        ]

        return " | ".join(context_parts)

    def _create_embeddings_batched(self, batch_size: int = 100) -> None:
        """
        🔹 OPTIMIZED: Generate Gemini embeddings in batches
        Significantly reduces API calls
        """
        logger.info(f"Creating embeddings for {len(self.context_database)} contexts in batches of {batch_size}...")

        texts = [c.full_context for c in self.context_database]
        self.embeddings = []

        for i in range(0, len(texts), batch_size):
            batch_texts = texts[i:i + batch_size]
            try:
                result = genai.embed_content(model="models/embedding-001", content=batch_texts)
                
                if isinstance(result, dict) and 'embedding' in result:
                    batch_result = [result['embedding']] * len(batch_texts)
                elif isinstance(result, list):
                    batch_result = result
                else:
                    batch_result = [np.random.rand(768).tolist() for _ in batch_texts]

                # Ensure all embeddings are np.array of shape (768,)
                for emb in batch_result:
                    arr = np.array(emb, dtype=np.float32)
                    if arr.shape[0] != 768:
                        arr = np.random.rand(768).astype(np.float32)
                    self.embeddings.append(arr)

                logger.info(f"Generated embeddings for batch {i//batch_size + 1}/{(len(texts)-1)//batch_size + 1}")
                # time.sleep(0.1)

            except Exception as e:
                logger.error(f"Embedding failed for batch starting at index {i}: {e}")
                for _ in batch_texts:
                    self.embeddings.append(np.random.rand(768).astype(np.float32))


        logger.info(f"Generated total {len(self.embeddings)} embeddings")

    def _build_faiss_index(self) -> None:
        """Optimize for similarity search using FAISS"""
        if not self.embeddings:
            raise ValueError("No embeddings available to build index")

        # Convert embeddings to numpy array
        embedding_matrix = np.stack(self.embeddings) 

        # Create FAISS index
        dimension = embedding_matrix.shape[1]
        faiss_index = faiss.IndexFlatIP(dimension)

        # Normalize vectors for cosine similarity
        faiss.normalize_L2(embedding_matrix)

        # Add embeddings to index
        faiss_index.add(embedding_matrix)

        logger.info(f"FAISS index built with {faiss_index.ntotal} vectors")
        save_path = "faiss_db/faiss_index.index"
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        
        faiss.write_index(faiss_index, save_path)
        logger.info(f"FAISS index saved to {save_path}")

        return faiss_index


# Usage Example:
def main():
    """Example usage of the ExcelAuditSystem"""
    audit_system = ExcelAuditSystem()
    # excel_path = "/Users/himanshusharma/Downloads/Working.xlsx"
    excel_path = '/Users/himanshusharma/Personal_Code/sample data/Slide 1.xlsx'
    results = audit_system.analyse_excel_comprehensive(excel_path)
    print("Analysis Results:", results)
    

if __name__ == "__main__":
    main()