import { describe, it, expect } from 'vitest';
import { a1ToRC, colToLetter, parseMultipleCells, parseMultipleSheets } from './cellRefs';

describe('colToLetter', () => {
  it('handles the base-26 boundaries', () => {
    expect(colToLetter(1)).toBe('A');
    expect(colToLetter(26)).toBe('Z');
    expect(colToLetter(27)).toBe('AA');
    expect(colToLetter(52)).toBe('AZ');
    expect(colToLetter(53)).toBe('BA');
    expect(colToLetter(120)).toBe('DP');
    expect(colToLetter(702)).toBe('ZZ');
    expect(colToLetter(703)).toBe('AAA');
  });
});

describe('a1ToRC', () => {
  it('parses valid refs case-insensitively', () => {
    expect(a1ToRC('B5')).toEqual({ row: 5, col: 2 });
    expect(a1ToRC('aa10')).toEqual({ row: 10, col: 27 });
    expect(a1ToRC('AZ1')).toEqual({ row: 1, col: 52 });
  });

  it('round-trips with colToLetter', () => {
    for (const col of [1, 26, 27, 52, 120, 703]) {
      expect(a1ToRC(`${colToLetter(col)}7`)).toEqual({ row: 7, col });
    }
  });

  it('rejects invalid refs', () => {
    expect(a1ToRC('B')).toBeNull();
    expect(a1ToRC('5')).toBeNull();
    expect(a1ToRC('B5C')).toBeNull();
    expect(a1ToRC('Sheet1!B5')).toBeNull();
    expect(a1ToRC('')).toBeNull();
    expect(a1ToRC(null)).toBeNull();
  });
});

describe('parseMultipleCells', () => {
  it('parses a single plain cell', () => {
    expect(parseMultipleCells('B5')).toEqual({
      validCells: ['B5'],
      allCells: ['B5'],
      embeddedSheets: [],
      hasInvalidFormat: false,
    });
  });

  it('parses comma-joined cells (the backend contract), with and without spaces', () => {
    expect(parseMultipleCells('B5,O10').validCells).toEqual(['B5', 'O10']);
    expect(parseMultipleCells('B5, O10').validCells).toEqual(['B5', 'O10']);
  });

  it('supports semicolons, pipes and "and" as separators', () => {
    expect(parseMultipleCells('B5; O10').validCells).toEqual(['B5', 'O10']);
    expect(parseMultipleCells('B5|O10').validCells).toEqual(['B5', 'O10']);
    expect(parseMultipleCells('B5 and O10').validCells).toEqual(['B5', 'O10']);
  });

  it('uppercases cell letters for the viewer contract', () => {
    expect(parseMultipleCells('b5').validCells).toEqual(['B5']);
  });

  it('keeps a qualified ref intact instead of splitting on "!"', () => {
    // The old parser split "Sheet1!B5" into ["Sheet1","B5"] and flagged it invalid
    const result = parseMultipleCells('Sheet1!B5');
    expect(result.validCells).toEqual(['B5']);
    expect(result.embeddedSheets).toEqual(['Sheet1']);
    expect(result.hasInvalidFormat).toBe(false);
  });

  it('handles quoted sheet names with spaces and symbols', () => {
    const result = parseMultipleCells("'P&L Q1'!B5");
    expect(result.validCells).toEqual(['B5']);
    expect(result.embeddedSheets).toEqual(['P&L Q1']);
    expect(result.hasInvalidFormat).toBe(false);
  });

  it('handles unquoted sheet names containing symbols', () => {
    const result = parseMultipleCells('P&L!B5');
    expect(result.validCells).toEqual(['B5']);
    expect(result.embeddedSheets).toEqual(['P&L']);
  });

  it('dedupes embedded sheets across multiple qualified refs', () => {
    const result = parseMultipleCells('Sheet1!B5,Sheet1!O10');
    expect(result.validCells).toEqual(['B5', 'O10']);
    expect(result.embeddedSheets).toEqual(['Sheet1']);
  });

  it('flags unparseable tokens without losing the valid ones', () => {
    const result = parseMultipleCells('B5, garbage');
    expect(result.validCells).toEqual(['B5']);
    expect(result.allCells).toEqual(['B5', 'garbage']);
    expect(result.hasInvalidFormat).toBe(true);
  });

  it('is safe on empty and non-string input', () => {
    for (const input of ['', null, undefined, 42, {}]) {
      expect(parseMultipleCells(input)).toEqual({
        validCells: [],
        allCells: [],
        embeddedSheets: [],
        hasInvalidFormat: false,
      });
    }
  });
});

describe('parseMultipleSheets', () => {
  const AVAILABLE = ['Sheet1', 'P&L Q1', 'Q1, Q2 combined'];

  it('accepts a single valid sheet', () => {
    const result = parseMultipleSheets('Sheet1', AVAILABLE);
    expect(result.sheets).toEqual(['Sheet1']);
    expect(result.validSheets).toEqual(['Sheet1']);
    expect(result.hasMultipleSheets).toBe(false);
    expect(result.allValid).toBe(true);
    expect(result.someValid).toBe(true);
  });

  it('returns canonical casing so the viewer matches exactly', () => {
    expect(parseMultipleSheets('sheet1', AVAILABLE).validSheets).toEqual(['Sheet1']);
    expect(parseMultipleSheets('p&l q1', AVAILABLE).validSheets).toEqual(['P&L Q1']);
  });

  it('strips wrapping quotes', () => {
    expect(parseMultipleSheets("'P&L Q1'", AVAILABLE).validSheets).toEqual(['P&L Q1']);
  });

  it('never splits a name that matches a real sheet verbatim, even with a comma in it', () => {
    const result = parseMultipleSheets('Q1, Q2 combined', AVAILABLE);
    expect(result.sheets).toEqual(['Q1, Q2 combined']);
    expect(result.hasMultipleSheets).toBe(false);
    expect(result.allValid).toBe(true);
  });

  it('detects multiple sheets when the string does not match a sheet as-is', () => {
    // The old implementation split on /$^/ which never matches — multi-sheet
    // strings were silently treated as one (invalid) sheet name
    const result = parseMultipleSheets('Sheet1, P&L Q1', AVAILABLE);
    expect(result.sheets).toEqual(['Sheet1', 'P&L Q1']);
    expect(result.hasMultipleSheets).toBe(true);
    expect(result.allValid).toBe(true);
  });

  it('marks unknown sheets invalid but keeps someValid for partial matches', () => {
    const result = parseMultipleSheets('Sheet1, Nope', AVAILABLE);
    expect(result.validSheets).toEqual(['Sheet1']);
    expect(result.allValid).toBe(false);
    expect(result.someValid).toBe(true);
  });

  it('accepts an array of names (embedded sheets from qualified cell refs)', () => {
    const result = parseMultipleSheets(['Sheet1'], AVAILABLE);
    expect(result.validSheets).toEqual(['Sheet1']);
    expect(result.allValid).toBe(true);
  });

  it('always returns validSheets, even for empty input', () => {
    // The old early-return omitted validSheets and crashed the caller on
    // sheetInfo.validSheets.length when Source_Sheet was empty
    for (const input of ['', null, undefined, [], ['']]) {
      const result = parseMultipleSheets(input, AVAILABLE);
      expect(result.validSheets).toEqual([]);
      expect(result.sheets).toEqual([]);
      expect(result.allValid).toBe(false);
      expect(result.someValid).toBe(false);
    }
  });

  it('is safe with no availableSheets argument', () => {
    const result = parseMultipleSheets('Sheet1');
    expect(result.sheets).toEqual(['Sheet1']);
    expect(result.validSheets).toEqual([]);
    expect(result.someValid).toBe(false);
  });
});
