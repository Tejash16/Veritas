// Pure helpers around the unified session `phase` the sessions API derives
// across the whole pipeline (extraction + matching). One history row per
// process; these decide its badge, its inline progress hint, and where
// "Open" should land.

export const ACTIVE_PHASES = ['extracting', 'matching'];

export const PHASE_BADGES = {
  uploaded: { label: 'Uploaded', variant: 'neutral' },
  extracting: { label: 'Extracting', variant: 'warning' },
  extraction_complete: { label: 'Extraction complete', variant: 'info' },
  matching: { label: 'Matching', variant: 'warning' },
  completed: { label: 'Completed', variant: 'success' },
  failed: { label: 'Failed', variant: 'error' },
};

// Where "Open" takes the user for a given session summary.
export function phaseRoute(session) {
  if (session.phase === 'completed' && session.latest_audit_id) {
    return `/audit/${session.latest_audit_id}`;
  }
  if (session.phase === 'extraction_complete') {
    return `/validation/${session.session_id}`;
  }
  // uploaded | extracting | matching | failed — the processing page shows
  // the live bars, or the failure with its error message.
  return `/processing/${session.session_id}`;
}

// Short inline progress line for active history rows ("12/30 pages",
// "batch 3 of 9"), or null when there is nothing meaningful to show.
export function progressHint(session) {
  const detail = session.progress_detail || {};
  if (session.phase === 'extracting' && detail.total_pages > 0) {
    return `${detail.pages_completed || 0}/${detail.total_pages} pages`;
  }
  if (session.phase === 'matching' && detail.total_batches > 0) {
    return `batch ${detail.current_batch || 0} of ${detail.total_batches}`;
  }
  return null;
}
