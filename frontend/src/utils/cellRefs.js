// Parsers for Excel references produced by the audit AI.
//
// The backend contract (backend/app/services/ai/schemas.py) is:
//   Source_Sheet               — the sheet name alone (may contain spaces, "&", even commas)
//   Excel_Cell_used_for_match  — comma-joined plain cells, e.g. "B5" or "B5,O10"
// In practice the model also leaks fully-qualified refs ("Sheet1!B5",
// "'P&L Q1'!B5"), so every token is parsed individually instead of split on "!".

// One fully-qualified reference: 'Quoted Sheet'!B5 or Sheet1!B5
const QUALIFIED_REF = /^(?:'([^']+)'|([^!]+))!([A-Z]+\d+)$/i;
const CELL_ONLY = /^[A-Z]+\d+$/i;
const TOKEN_DELIMITERS = /[,;|]|\s+and\s+/i;

const stripQuotes = (value) => value.replace(/^'(.*)'$/, '$1').trim();

/** 1-based column number -> Excel letters (1 -> "A", 27 -> "AA"). */
export function colToLetter(col) {
  let letter = '';
  while (col > 0) {
    const remainder = (col - 1) % 26;
    letter = String.fromCharCode(65 + remainder) + letter;
    col = Math.floor((col - 1) / 26);
  }
  return letter;
}

/** "B5" -> { row: 5, col: 2 } (1-based), or null for anything unparsable. */
export function a1ToRC(a1) {
  const match = /^([A-Z]+)(\d+)$/i.exec(String(a1).toUpperCase());
  if (!match) return null;

  let col = 0;
  for (const ch of match[1]) {
    col = col * 26 + (ch.charCodeAt(0) - 64);
  }
  return { row: parseInt(match[2], 10), col };
}

/**
 * Parse a cell-reference string into plain A1 cells.
 *
 * Returns:
 *   validCells       — uppercase A1 cells ("B5"), sheet prefixes stripped
 *   allCells         — the raw tokens, for display
 *   embeddedSheets   — sheet names found inside qualified refs ("Sheet1!B5")
 *   hasInvalidFormat — true when any token is not a recognizable cell ref
 */
export function parseMultipleCells(cellRef) {
  if (!cellRef || typeof cellRef !== 'string') {
    return { validCells: [], allCells: [], embeddedSheets: [], hasInvalidFormat: false };
  }

  const tokens = cellRef
    .split(TOKEN_DELIMITERS)
    .map((token) => token.trim())
    .filter(Boolean);

  const validCells = [];
  const embeddedSheets = [];
  let hasInvalidFormat = false;

  for (const token of tokens) {
    if (CELL_ONLY.test(token)) {
      validCells.push(token.toUpperCase());
      continue;
    }
    const match = QUALIFIED_REF.exec(token);
    if (match) {
      validCells.push(match[3].toUpperCase());
      const sheet = stripQuotes((match[1] || match[2] || '').trim());
      if (sheet && !embeddedSheets.some((s) => s.toLowerCase() === sheet.toLowerCase())) {
        embeddedSheets.push(sheet);
      }
    } else {
      hasInvalidFormat = true;
    }
  }

  return { validCells, allCells: tokens, embeddedSheets, hasInvalidFormat };
}

/**
 * Resolve a sheet-name string (or array of names) against the workbook's
 * actual sheets.
 *
 * validSheets carries the CANONICAL casing from availableSheets — the Excel
 * viewer compares sheet names exactly, so callers must highlight with these,
 * never with the raw parsed text.
 */
export function parseMultipleSheets(sheetName, availableSheets = []) {
  const empty = { sheets: [], validSheets: [], hasMultipleSheets: false, allValid: false, someValid: false };

  const raw = Array.isArray(sheetName) ? sheetName : [sheetName];
  const cleaned = raw
    .filter((name) => typeof name === 'string')
    .map((name) => stripQuotes(name.trim()))
    .filter(Boolean);
  if (cleaned.length === 0) {
    return empty;
  }

  const canonical = (name) =>
    availableSheets.find((sheet) => sheet.toLowerCase() === name.toLowerCase());

  // Sheet names may legally contain commas or "and", so a name matching a
  // real sheet verbatim is never split further.
  const sheets = cleaned.flatMap((name) =>
    canonical(name)
      ? [name]
      : name.split(TOKEN_DELIMITERS).map((part) => stripQuotes(part.trim())).filter(Boolean)
  );

  const validSheets = sheets.map(canonical).filter(Boolean);

  return {
    sheets,
    validSheets,
    hasMultipleSheets: sheets.length > 1,
    allValid: sheets.length > 0 && validSheets.length === sheets.length,
    someValid: validSheets.length > 0,
  };
}
