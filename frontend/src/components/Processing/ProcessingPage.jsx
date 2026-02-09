import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import toast from 'react-hot-toast';

import apiService from '../../services/api';
import Button from '../ui/Button';
import ProcessingProgress from './ProcessingProgress';

// Resumable progress view for a whole process (extraction and matching).
// Polls the unified session summary, so closing the app and reopening this
// route re-attaches to whatever the worker is doing right now.
//
// Polling bounds: give up after 5 consecutive failed polls, or when the
// worker reports no progress change for 10 minutes (AI calls are quota-paced
// server-side, so total time is unbounded — only a stall means failure).
const POLL_INTERVAL_MS = 5000;
const POLL_STALL_MS = 10 * 60 * 1000;
const MAX_CONSECUTIVE_ERRORS = 5;

const ProcessingPage = () => {
  const { sessionId } = useParams();
  const navigate = useNavigate();

  const [session, setSession] = useState(null);
  const [clientError, setClientError] = useState(null);

  const intervalRef = useRef(null);
  const stallStartRef = useRef(Date.now());
  const lastDetailRef = useRef(null);
  const consecutiveErrorsRef = useRef(0);

  const stopPolling = useCallback(() => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
  }, []);

  const poll = useCallback(async () => {
    try {
      const data = await apiService.getSession(sessionId);
      consecutiveErrorsRef.current = 0;
      setSession(data);

      // Any change in reported progress resets the stall clock
      const detailKey = JSON.stringify(data.progress_detail ?? null);
      if (detailKey !== lastDetailRef.current) {
        lastDetailRef.current = detailKey;
        stallStartRef.current = Date.now();
      }

      if (data.phase === 'completed' && data.latest_audit_id) {
        stopPolling();
        toast.success('Audit completed successfully!');
        navigate(`/audit/${data.latest_audit_id}`);
      } else if (data.phase === 'extraction_complete') {
        stopPolling();
        toast.success('Processing completed successfully');
        navigate(`/validation/${sessionId}`);
      } else if (data.phase === 'failed') {
        stopPolling();
      } else if (Date.now() - stallStartRef.current > POLL_STALL_MS) {
        stopPolling();
        setClientError('Processing stalled — no progress from the server for 10 minutes. Please try again later.');
      }
    } catch (error) {
      if (error.status === 404) {
        stopPolling();
        toast.error('Session not found — it may have been deleted');
        navigate('/history');
        return;
      }
      consecutiveErrorsRef.current += 1;
      if (
        consecutiveErrorsRef.current >= MAX_CONSECUTIVE_ERRORS ||
        Date.now() - stallStartRef.current > POLL_STALL_MS
      ) {
        stopPolling();
        setClientError('Lost connection to the server while processing. Please try again.');
      }
    }
  }, [sessionId, navigate, stopPolling]);

  useEffect(() => {
    stallStartRef.current = Date.now();
    lastDetailRef.current = null;
    consecutiveErrorsRef.current = 0;
    setSession(null);
    setClientError(null);
    intervalRef.current = setInterval(poll, POLL_INTERVAL_MS);
    poll();
    return stopPolling;
  }, [sessionId, poll, stopPolling]);

  const failed = Boolean(clientError) || session?.phase === 'failed';

  const actions = failed ? (
    <div className="flex items-center justify-center gap-3 mt-2">
      <Button variant="secondary" onClick={() => navigate('/history')}>
        Back to History
      </Button>
      {session?.failed_phase === 'matching' && (
        <Button onClick={() => navigate(`/validation/${sessionId}`)}>
          Open review
        </Button>
      )}
    </div>
  ) : null;

  return (
    <div className="min-h-[70vh] flex items-center justify-center p-4">
      <ProcessingProgress
        phase={failed ? 'failed' : session?.phase || 'uploaded'}
        progressDetail={session?.progress_detail}
        error={clientError || session?.error}
        actions={actions}
      />
    </div>
  );
};

export default ProcessingPage;
