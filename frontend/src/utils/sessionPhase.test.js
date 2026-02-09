import { describe, expect, it } from 'vitest';
import { ACTIVE_PHASES, PHASE_BADGES, phaseRoute, progressHint } from './sessionPhase';

const base = { session_id: 'sid-1', latest_audit_id: null, progress_detail: {} };

describe('phaseRoute', () => {
  it('opens the audit dashboard for a completed process', () => {
    expect(phaseRoute({ ...base, phase: 'completed', latest_audit_id: 'aid-9' }))
      .toBe('/audit/aid-9');
  });

  it('falls back to the processing page when completed lacks an audit id', () => {
    expect(phaseRoute({ ...base, phase: 'completed' })).toBe('/processing/sid-1');
  });

  it('opens the validation review after extraction completes', () => {
    expect(phaseRoute({ ...base, phase: 'extraction_complete' })).toBe('/validation/sid-1');
  });

  it.each(['uploaded', 'extracting', 'matching', 'failed'])(
    'opens the processing page for %s',
    (phase) => {
      expect(phaseRoute({ ...base, phase })).toBe('/processing/sid-1');
    },
  );
});

describe('progressHint', () => {
  it('shows page progress while extracting', () => {
    expect(progressHint({
      ...base,
      phase: 'extracting',
      progress_detail: { total_pages: 30, pages_completed: 12 },
    })).toBe('12/30 pages');
  });

  it('defaults missing pages_completed to 0', () => {
    expect(progressHint({
      ...base,
      phase: 'extracting',
      progress_detail: { total_pages: 30 },
    })).toBe('0/30 pages');
  });

  it('shows batch progress while matching', () => {
    expect(progressHint({
      ...base,
      phase: 'matching',
      progress_detail: { current_batch: 3, total_batches: 9 },
    })).toBe('batch 3 of 9');
  });

  it('returns null without totals or for terminal phases', () => {
    expect(progressHint({ ...base, phase: 'extracting' })).toBeNull();
    expect(progressHint({ ...base, phase: 'matching', progress_detail: {} })).toBeNull();
    expect(progressHint({
      ...base,
      phase: 'completed',
      progress_detail: { total_pages: 30, pages_completed: 30 },
    })).toBeNull();
    expect(progressHint({ ...base, phase: 'failed' })).toBeNull();
  });

  it('tolerates a missing progress_detail', () => {
    expect(progressHint({ session_id: 'x', phase: 'extracting' })).toBeNull();
  });
});

describe('phase metadata', () => {
  it('marks exactly the in-flight phases active', () => {
    expect(ACTIVE_PHASES).toEqual(['extracting', 'matching']);
  });

  it('has a badge for every phase the API can derive', () => {
    for (const phase of ['uploaded', 'extracting', 'extraction_complete', 'matching', 'completed', 'failed']) {
      expect(PHASE_BADGES[phase]).toBeTruthy();
      expect(PHASE_BADGES[phase].label).toBeTruthy();
      expect(PHASE_BADGES[phase].variant).toBeTruthy();
    }
  });
});
