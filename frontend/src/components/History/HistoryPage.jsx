import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import toast from 'react-hot-toast';
import {
  History, FileText, ClipboardCheck, Trash2, ExternalLink, AlertTriangle, Upload,
} from 'lucide-react';
import apiService from '../../services/api';
import Badge, { sessionStatusVariant } from '../ui/Badge';
import Button from '../ui/Button';
import Modal from '../ui/Modal';
import Spinner from '../ui/Spinner';
import EmptyState from '../ui/EmptyState';
import PageHeader from '../ui/PageHeader';
import Table, { THead, TH, TBody, TR, TD } from '../ui/Table';

const KindBadge = ({ kind }) =>
  kind === 'direct_audit' ? (
    <Badge variant="accent" icon={ClipboardCheck}>Audit</Badge>
  ) : (
    <Badge variant="info" icon={FileText}>Validation</Badge>
  );

const DeleteConfirmModal = ({ session, busy, onConfirm, onCancel }) => (
  <Modal
    open
    onClose={onCancel}
    title="Delete session?"
    icon={AlertTriangle}
    tone="danger"
    dismissable={!busy}
    footer={
      <>
        <Button variant="secondary" onClick={onCancel} disabled={busy}>
          Cancel
        </Button>
        <Button variant="danger" icon={Trash2} loading={busy} onClick={onConfirm}>
          Delete
        </Button>
      </>
    }
  >
    <p className="mb-2">
      This permanently removes the session, its uploaded files
      {session.kind === 'validation' ? ', and any audit runs based on it' : ''}.
    </p>
    {session.filenames?.length > 0 && (
      <p className="text-xs text-gray-500 truncate" title={session.filenames.join(', ')}>
        {session.filenames.join(', ')}
      </p>
    )}
  </Modal>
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
        toast.error(error.message || 'Loading sessions failed');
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
      toast.error(error.message || 'Delete failed');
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
        <Spinner size="lg" text="Loading session history..." />
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-0 space-y-6">
      <PageHeader
        icon={History}
        title="Session History"
        subtitle="Your 10 most recent sessions — older ones are removed automatically"
      />

      {sessions.length === 0 ? (
        <EmptyState
          icon={History}
          title="No sessions yet"
          description="Upload a presentation and its source spreadsheets to run your first validation."
          action={
            <Button size="lg" icon={Upload} onClick={() => navigate('/upload')}>
              Upload documents
            </Button>
          }
        />
      ) : (
        <Table>
          <THead>
            <TH>Type</TH>
            <TH>Files</TH>
            <TH>Status</TH>
            <TH>Findings</TH>
            <TH>Created</TH>
            <TH align="right">Actions</TH>
          </THead>
          <TBody>
            {sessions.map((session) => (
              <TR key={session.session_id}>
                <TD>
                  <KindBadge kind={session.kind} />
                </TD>
                <TD className="max-w-[16rem]">
                  <div
                    className="text-gray-900 font-medium truncate"
                    title={session.filenames.join(', ')}
                  >
                    {session.filenames.length > 0 ? session.filenames.join(', ') : '—'}
                  </div>
                </TD>
                <TD>
                  <Badge variant={sessionStatusVariant[session.status] || 'neutral'}>
                    {session.status}
                  </Badge>
                </TD>
                <TD>{session.findings_count ?? '—'}</TD>
                <TD className="whitespace-nowrap">{formatDate(session.created_at)}</TD>
                <TD>
                  <div className="flex items-center justify-end gap-2">
                    <button
                      onClick={() => openSession(session)}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border-[1.5px] border-gray-300 text-gray-600 hover:border-brand-500 hover:text-brand-600 hover:bg-brand-50 transition-all duration-200 active:scale-95"
                    >
                      <ExternalLink className="w-3.5 h-3.5" />
                      Open
                    </button>
                    <button
                      onClick={() => setConfirming(session)}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border-[1.5px] border-gray-300 text-gray-600 hover:border-error-500 hover:text-error-600 hover:bg-error-50 transition-all duration-200 active:scale-95"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      Delete
                    </button>
                  </div>
                </TD>
              </TR>
            ))}
          </TBody>
        </Table>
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
