import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { toast } from 'react-hot-toast';
import {
  History, FileText, ClipboardCheck, Trash2, ExternalLink, Loader, X, AlertTriangle, Upload,
} from 'lucide-react';
import apiService from '../../services/api';
import LoadingSpinner from '../Common/LoadingSpinner';

const KindBadge = ({ kind }) => (
  <span
    className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium whitespace-nowrap
      ${kind === 'direct_audit' ? 'bg-purple-100 text-purple-700' : 'bg-blue-100 text-blue-700'}`}
  >
    {kind === 'direct_audit' ? <ClipboardCheck className="w-3 h-3" /> : <FileText className="w-3 h-3" />}
    {kind === 'direct_audit' ? 'Audit' : 'Validation'}
  </span>
);

const STATUS_STYLES = {
  completed: 'bg-green-100 text-green-700',
  failed: 'bg-red-100 text-red-700',
  processing: 'bg-amber-100 text-amber-700',
  running: 'bg-amber-100 text-amber-700',
  queued: 'bg-amber-100 text-amber-700',
  uploaded: 'bg-gray-100 text-gray-700',
};

const StatusBadge = ({ status }) => (
  <span
    className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium capitalize whitespace-nowrap
      ${STATUS_STYLES[status] || 'bg-gray-100 text-gray-700'}`}
  >
    {status}
  </span>
);

const DeleteConfirmModal = ({ session, busy, onConfirm, onCancel }) => (
  <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
    <div className="w-full max-w-md bg-white rounded-xl shadow-xl p-6">
      <div className="flex items-start justify-between mb-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 bg-red-50 rounded-lg flex items-center justify-center">
            <AlertTriangle className="w-5 h-5 text-red-600" />
          </div>
          <h3 className="text-lg font-semibold text-gray-900">Delete session?</h3>
        </div>
        <button
          onClick={onCancel}
          className="p-1.5 hover:bg-gray-100 rounded-md text-gray-500"
          aria-label="Close"
        >
          <X className="w-5 h-5" />
        </button>
      </div>
      <p className="text-sm text-gray-600 mb-2">
        This permanently removes the session, its uploaded files
        {session.kind === 'validation' ? ', and any audit runs based on it' : ''}.
      </p>
      {session.filenames?.length > 0 && (
        <p className="text-xs text-gray-500 mb-4 truncate" title={session.filenames.join(', ')}>
          {session.filenames.join(', ')}
        </p>
      )}
      <div className="flex gap-3 mt-5">
        <button
          onClick={onCancel}
          disabled={busy}
          className="flex-1 px-6 py-3 bg-white border-[1.5px] border-gray-300 hover:bg-gray-50 text-gray-700 text-sm font-semibold rounded-lg transition-all duration-200 disabled:opacity-50"
        >
          Cancel
        </button>
        <button
          onClick={onConfirm}
          disabled={busy}
          className="flex-1 px-6 py-3 bg-red-600 hover:bg-red-700 text-white text-sm font-semibold rounded-lg transition-all duration-200 active:scale-[0.98] disabled:opacity-60 flex items-center justify-center gap-2"
        >
          {busy ? <Loader className="w-[18px] h-[18px] animate-spin" /> : <Trash2 className="w-[18px] h-[18px]" />}
          Delete
        </button>
      </div>
    </div>
  </div>
);

const HistoryPage = () => {
  const navigate = useNavigate();
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [confirming, setConfirming] = useState(null);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    const fetchSessions = async () => {
      try {
        const data = await apiService.getSessions();
        setSessions(data);
      } catch (error) {
        toast.error(error.message || 'Failed to load session history');
      } finally {
        setLoading(false);
      }
    };
    fetchSessions();
  }, []);

  const openSession = (session) => {
    navigate(
      session.kind === 'direct_audit'
        ? `/audit/${session.session_id}`
        : `/validation/${session.session_id}`
    );
  };

  const confirmDelete = async () => {
    const session = confirming;
    try {
      setDeleting(true);
      await apiService.deleteSession(session.session_id);
      // Deleting a validation session cascades to its audit runs server-side
      setSessions((current) =>
        current.filter(
          (s) => s.session_id !== session.session_id && s.parent_id !== session.session_id
        )
      );
      toast.success('Session deleted');
    } catch (error) {
      toast.error(error.message || 'Failed to delete session');
    } finally {
      setDeleting(false);
      setConfirming(null);
    }
  };

  const formatDate = (value) =>
    value ? new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : '—';

  if (loading) {
    return (
      <div className="flex items-center justify-center py-24">
        <LoadingSpinner size="lg" text="Loading session history..." />
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-0 space-y-6">
      <div className="flex items-center gap-3">
        <div className="w-10 h-10 bg-blue-50 rounded-lg flex items-center justify-center">
          <History className="w-5 h-5 text-blue-600" />
        </div>
        <div>
          <h1 className="text-xl sm:text-2xl font-semibold text-gray-900 tracking-tight">
            Session History
          </h1>
          <p className="text-sm text-gray-600">
            Your 10 most recent sessions — older ones are removed automatically
          </p>
        </div>
      </div>

      {sessions.length === 0 ? (
        <div className="bg-white border-2 border-dashed border-gray-300 rounded-xl py-20 px-4 text-center">
          <div className="inline-flex items-center justify-center w-20 h-20 bg-gray-100 rounded-full mb-5">
            <History className="h-10 w-10 text-gray-400" />
          </div>
          <h3 className="text-lg font-semibold text-gray-900 mb-2">No sessions yet</h3>
          <p className="text-sm text-gray-600 max-w-md mx-auto mb-6">
            Upload a presentation and its source spreadsheets to run your first validation.
          </p>
          <button
            onClick={() => navigate('/upload')}
            className="inline-flex items-center gap-2 px-6 py-3 bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold rounded-lg transition-all duration-200 active:scale-[0.98]"
          >
            <Upload className="w-[18px] h-[18px]" />
            Upload documents
          </button>
        </div>
      ) : (
        <div className="bg-white border border-gray-200 rounded-xl shadow-sm overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-gray-50 border-b border-gray-200 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide">
                  <th className="px-4 sm:px-6 py-3">Type</th>
                  <th className="px-4 sm:px-6 py-3">Files</th>
                  <th className="px-4 sm:px-6 py-3">Status</th>
                  <th className="px-4 sm:px-6 py-3">Findings</th>
                  <th className="px-4 sm:px-6 py-3">Created</th>
                  <th className="px-4 sm:px-6 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {sessions.map((session) => (
                  <tr key={session.session_id} className="hover:bg-gray-50 transition-colors">
                    <td className="px-4 sm:px-6 py-3.5">
                      <KindBadge kind={session.kind} />
                    </td>
                    <td className="px-4 sm:px-6 py-3.5 max-w-[16rem]">
                      <div
                        className="text-gray-900 font-medium truncate"
                        title={session.filenames.join(', ')}
                      >
                        {session.filenames.length > 0 ? session.filenames.join(', ') : '—'}
                      </div>
                    </td>
                    <td className="px-4 sm:px-6 py-3.5">
                      <StatusBadge status={session.status} />
                    </td>
                    <td className="px-4 sm:px-6 py-3.5 text-gray-600">
                      {session.findings_count ?? '—'}
                    </td>
                    <td className="px-4 sm:px-6 py-3.5 text-gray-600 whitespace-nowrap">
                      {formatDate(session.created_at)}
                    </td>
                    <td className="px-4 sm:px-6 py-3.5">
                      <div className="flex items-center justify-end gap-2">
                        <button
                          onClick={() => openSession(session)}
                          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border-[1.5px] border-gray-300 text-gray-600 hover:border-blue-500 hover:text-blue-600 hover:bg-blue-50 transition-all duration-200 active:scale-95"
                        >
                          <ExternalLink className="w-3.5 h-3.5" />
                          Open
                        </button>
                        <button
                          onClick={() => setConfirming(session)}
                          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border-[1.5px] border-gray-300 text-gray-600 hover:border-red-500 hover:text-red-600 hover:bg-red-50 transition-all duration-200 active:scale-95"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {confirming && (
        <DeleteConfirmModal
          session={confirming}
          busy={deleting}
          onConfirm={confirmDelete}
          onCancel={() => !deleting && setConfirming(null)}
        />
      )}
    </div>
  );
};

export default HistoryPage;
