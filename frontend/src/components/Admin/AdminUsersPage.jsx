import React, { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import {
  UserPlus, User, Lock, Loader, KeyRound, Copy, ShieldCheck, Ban, CheckCircle2,
} from 'lucide-react';
import apiService from '../../services/api';
import Badge from '../ui/Badge';
import Button from '../ui/Button';
import Card, { CardHeader } from '../ui/Card';
import { Input, Select } from '../ui/Input';
import Modal from '../ui/Modal';
import Spinner from '../ui/Spinner';
import PageHeader from '../ui/PageHeader';
import Table, { THead, TH, TBody, TR, TD } from '../ui/Table';

const RoleBadge = ({ role }) => (
  <Badge variant={role === 'admin' ? 'accent' : 'info'}>{role}</Badge>
);

const StatusBadge = ({ active }) => (
  <Badge variant={active ? 'success' : 'neutral'} icon={active ? CheckCircle2 : Ban}>
    {active ? 'Active' : 'Disabled'}
  </Badge>
);

const TempPasswordModal = ({ username, tempPassword, onClose }) => {
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(tempPassword);
      toast.success('Temporary password copied');
    } catch {
      toast.error('Copy failed — select it manually');
    }
  };

  return (
    <Modal
      open
      onClose={onClose}
      title={`Temporary password for ${username}`}
      icon={KeyRound}
      footer={
        <Button size="lg" fullWidth onClick={onClose}>
          Done
        </Button>
      }
    >
      <p className="mb-4">
        Share this with the user now — it is shown only once. They must set a
        new password on their next login.
      </p>
      <div className="flex items-center gap-2">
        <code className="flex-1 px-4 py-3 bg-gray-50 border border-gray-200 rounded-lg text-sm font-mono text-gray-900 break-all">
          {tempPassword}
        </code>
        <button
          type="button"
          onClick={copy}
          className="p-3 bg-brand-600 hover:bg-brand-700 text-white rounded-lg transition-all duration-200 active:scale-95"
          aria-label="Copy temporary password"
        >
          <Copy className="w-[18px] h-[18px]" />
        </button>
      </div>
    </Modal>
  );
};

const CreateUserForm = ({ onCreated }) => {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState('auditor');
  const [errors, setErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);

  const validate = () => {
    const next = {};
    if (!username || username.trim().length < 3) next.username = 'Username must be at least 3 characters';
    if (!password || password.length < 8) {
      next.password = 'Password must be at least 8 characters';
    } else if (new TextEncoder().encode(password).length > 72) {
      next.password = 'Password must not exceed 72 bytes';
    }
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!validate()) return;

    try {
      setSubmitting(true);
      const created = await apiService.createUser({ username: username.trim(), password, role });
      toast.success(`User ${created.username} created — they must change this password on first login`);
      setUsername('');
      setPassword('');
      setRole('auditor');
      setErrors({});
      onCreated(created);
    } catch (error) {
      toast.error(error.message || 'User creation failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Card padded={false}>
      <CardHeader icon={UserPlus} title="Create user" />
      <form
        onSubmit={handleSubmit}
        className="grid grid-cols-1 md:grid-cols-[1fr_1fr_auto_auto] gap-4 items-start p-5 sm:p-6"
      >
        <Input
          label="Username"
          icon={User}
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          placeholder="Username"
          disabled={submitting}
          autoComplete="off"
          error={errors.username}
        />
        <Input
          label="Initial password"
          type="password"
          icon={Lock}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="Initial password"
          disabled={submitting}
          autoComplete="new-password"
          error={errors.password}
        />
        <Select
          label="Role"
          value={role}
          onChange={(e) => setRole(e.target.value)}
          disabled={submitting}
        >
          <option value="auditor">Auditor</option>
          <option value="admin">Admin</option>
        </Select>
        <div className="md:pt-[26px]">
          <Button type="submit" size="lg" icon={UserPlus} loading={submitting} fullWidth>
            Create
          </Button>
        </div>
      </form>
    </Card>
  );
};

const AdminUsersPage = () => {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busyUserId, setBusyUserId] = useState(null);
  const [tempPasswordInfo, setTempPasswordInfo] = useState(null);

  const fetchUsers = async () => {
    try {
      const data = await apiService.getUsers();
      setUsers(data);
    } catch (error) {
      toast.error(error.message || 'Loading users failed');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchUsers();
  }, []);

  const patchUser = async (user, patch, successMessage) => {
    try {
      setBusyUserId(user.user_id);
      const updated = await apiService.updateUser(user.user_id, patch);
      setUsers((current) => current.map((u) => (u.user_id === updated.user_id ? updated : u)));
      toast.success(successMessage);
    } catch (error) {
      toast.error(error.message || 'Update failed');
    } finally {
      setBusyUserId(null);
    }
  };

  const resetPassword = async (user) => {
    try {
      setBusyUserId(user.user_id);
      const { temp_password: tempPassword } = await apiService.resetUserPassword(user.user_id);
      setUsers((current) =>
        current.map((u) =>
          u.user_id === user.user_id ? { ...u, must_change_password: true } : u
        )
      );
      setTempPasswordInfo({ username: user.username, tempPassword });
    } catch (error) {
      toast.error(error.message || 'Password reset failed');
    } finally {
      setBusyUserId(null);
    }
  };

  const formatDate = (value) =>
    value ? new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : '—';

  if (loading) {
    return (
      <div className="flex items-center justify-center py-24">
        <Spinner size="lg" text="Loading users..." />
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-0 space-y-6">
      <PageHeader
        icon={ShieldCheck}
        title="User Management"
        subtitle="Create accounts, manage roles and access"
      />

      <CreateUserForm onCreated={(created) => setUsers((current) => [...current, created])} />

      <Table>
        <THead>
          <TH>User</TH>
          <TH>Role</TH>
          <TH>Status</TH>
          <TH>Created</TH>
          <TH>Last login</TH>
          <TH align="right">Actions</TH>
        </THead>
        <TBody>
          {users.map((user) => {
            const busy = busyUserId === user.user_id;
            return (
              <TR key={user.user_id}>
                <TD>
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 bg-gradient-to-br from-brand-600 to-brand-500 rounded-md flex items-center justify-center flex-shrink-0">
                      <User className="w-4 h-4 text-white" />
                    </div>
                    <div>
                      <div className="font-semibold text-gray-900">{user.username}</div>
                      {user.must_change_password && (
                        <div className="text-xs text-warning-600 font-medium">
                          Must change password
                        </div>
                      )}
                    </div>
                  </div>
                </TD>
                <TD>
                  <RoleBadge role={user.role} />
                </TD>
                <TD>
                  <StatusBadge active={user.is_active} />
                </TD>
                <TD className="whitespace-nowrap">{formatDate(user.created_at)}</TD>
                <TD className="whitespace-nowrap">{formatDate(user.last_login_at)}</TD>
                <TD>
                  <div className="flex items-center justify-end gap-2">
                    <button
                      onClick={() =>
                        patchUser(
                          user,
                          { is_active: !user.is_active },
                          user.is_active ? `${user.username} disabled` : `${user.username} enabled`
                        )
                      }
                      disabled={busy}
                      className={`px-3 py-1.5 rounded-lg text-xs font-semibold border-[1.5px] transition-all duration-200 active:scale-95 disabled:opacity-50
                        ${user.is_active
                          ? 'border-gray-300 text-gray-600 hover:border-error-500 hover:text-error-600 hover:bg-error-50'
                          : 'border-gray-300 text-gray-600 hover:border-success-500 hover:text-success-600 hover:bg-success-50'
                        }`}
                    >
                      {user.is_active ? 'Disable' : 'Enable'}
                    </button>
                    <button
                      onClick={() => resetPassword(user)}
                      disabled={busy}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border-[1.5px] border-gray-300 text-gray-600 hover:border-brand-500 hover:text-brand-600 hover:bg-brand-50 transition-all duration-200 active:scale-95 disabled:opacity-50"
                    >
                      {busy ? (
                        <Loader className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <KeyRound className="w-3.5 h-3.5" />
                      )}
                      Reset password
                    </button>
                  </div>
                </TD>
              </TR>
            );
          })}
        </TBody>
      </Table>

      {tempPasswordInfo && (
        <TempPasswordModal
          username={tempPasswordInfo.username}
          tempPassword={tempPasswordInfo.tempPassword}
          onClose={() => setTempPasswordInfo(null)}
        />
      )}
    </div>
  );
};

export default AdminUsersPage;
