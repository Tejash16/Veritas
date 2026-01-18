import React, { useEffect, useState } from 'react';
import { toast } from 'react-hot-toast';
import {
  UserPlus, User, Lock, Loader, KeyRound, Copy, X, ShieldCheck, Ban, CheckCircle2,
} from 'lucide-react';
import apiService from '../../services/api';
import LoadingSpinner from '../Common/LoadingSpinner';

const RoleBadge = ({ role }) => (
  <span
    className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium capitalize
      ${role === 'admin' ? 'bg-purple-100 text-purple-700' : 'bg-blue-100 text-blue-700'}`}
  >
    {role}
  </span>
);

const StatusBadge = ({ active }) => (
  <span
    className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium
      ${active ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'}`}
  >
    {active ? <CheckCircle2 className="w-3 h-3" /> : <Ban className="w-3 h-3" />}
    {active ? 'Active' : 'Disabled'}
  </span>
);

const TempPasswordModal = ({ username, tempPassword, onClose }) => {
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(tempPassword);
      toast.success('Temporary password copied');
    } catch {
      toast.error('Could not copy — select it manually');
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="w-full max-w-md bg-white rounded-xl shadow-xl p-6">
        <div className="flex items-start justify-between mb-4">
          <h3 className="text-lg font-semibold text-gray-900">
            Temporary password for {username}
          </h3>
          <button
            onClick={onClose}
            className="p-1.5 hover:bg-gray-100 rounded-md text-gray-500"
            aria-label="Close"
          >
            <X className="w-5 h-5" />
          </button>
        </div>
        <p className="text-sm text-gray-600 mb-4">
          Share this with the user now — it is shown only once. They must set a
          new password on their next login.
        </p>
        <div className="flex items-center gap-2">
          <code className="flex-1 px-4 py-3 bg-gray-50 border border-gray-200 rounded-lg text-sm font-mono text-gray-900 break-all">
            {tempPassword}
          </code>
          <button
            onClick={copy}
            className="p-3 bg-blue-600 hover:bg-blue-700 text-white rounded-lg transition-all duration-200 active:scale-95"
            aria-label="Copy temporary password"
          >
            <Copy className="w-[18px] h-[18px]" />
          </button>
        </div>
        <button
          onClick={onClose}
          className="w-full mt-5 px-6 py-3 bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold rounded-lg transition-all duration-200 active:scale-[0.98]"
        >
          Done
        </button>
      </div>
    </div>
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
      toast.error(error.message || 'Failed to create user');
    } finally {
      setSubmitting(false);
    }
  };

  const fieldWrap = (error) =>
    `relative flex items-center bg-white border-[1.5px] rounded-lg transition-all duration-200
     ${error
       ? 'border-red-500 bg-red-50'
       : 'border-gray-300 hover:border-gray-400 focus-within:border-blue-600 focus-within:ring-4 focus-within:ring-blue-100'
     }`;

  return (
    <div className="bg-white border border-gray-200 rounded-xl shadow-sm p-5 sm:p-6">
      <div className="flex items-center gap-2 mb-5">
        <UserPlus className="w-5 h-5 text-blue-600" />
        <h2 className="text-base sm:text-lg font-semibold text-gray-900">Create user</h2>
      </div>

      <form onSubmit={handleSubmit} className="grid grid-cols-1 md:grid-cols-[1fr_1fr_auto_auto] gap-4 items-start">
        <div>
          <div className={fieldWrap(errors.username)}>
            <User className="absolute left-3.5 w-[18px] h-[18px] text-gray-400" />
            <input
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Username"
              disabled={submitting}
              autoComplete="off"
              className="w-full pl-11 pr-4 py-3 bg-transparent border-none text-gray-900 text-sm placeholder:text-gray-400 focus:outline-none disabled:opacity-50"
            />
          </div>
          {errors.username && (
            <p className="mt-1.5 text-xs font-medium text-red-600">{errors.username}</p>
          )}
        </div>

        <div>
          <div className={fieldWrap(errors.password)}>
            <Lock className="absolute left-3.5 w-[18px] h-[18px] text-gray-400" />
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Initial password"
              disabled={submitting}
              autoComplete="new-password"
              className="w-full pl-11 pr-4 py-3 bg-transparent border-none text-gray-900 text-sm placeholder:text-gray-400 focus:outline-none disabled:opacity-50"
            />
          </div>
          {errors.password && (
            <p className="mt-1.5 text-xs font-medium text-red-600">{errors.password}</p>
          )}
        </div>

        <select
          value={role}
          onChange={(e) => setRole(e.target.value)}
          disabled={submitting}
          className="px-4 py-3 bg-white border-[1.5px] border-gray-300 rounded-lg text-sm text-gray-900 focus:outline-none focus:border-blue-600 focus:ring-4 focus:ring-blue-100 transition-all duration-200 disabled:opacity-50"
          aria-label="Role"
        >
          <option value="auditor">Auditor</option>
          <option value="admin">Admin</option>
        </select>

        <button
          type="submit"
          disabled={submitting}
          className="px-6 py-3 bg-blue-600 hover:bg-blue-700 active:scale-[0.98] text-white text-sm font-semibold rounded-lg transition-all duration-200 disabled:opacity-60 disabled:cursor-not-allowed flex items-center justify-center gap-2"
        >
          {submitting ? <Loader className="w-[18px] h-[18px] animate-spin" /> : <UserPlus className="w-[18px] h-[18px]" />}
          Create
        </button>
      </form>
    </div>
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
      toast.error(error.message || 'Failed to load users');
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
        <LoadingSpinner size="lg" text="Loading users..." />
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-0 space-y-6">
      <div className="flex items-center gap-3">
        <div className="w-10 h-10 bg-blue-50 rounded-lg flex items-center justify-center">
          <ShieldCheck className="w-5 h-5 text-blue-600" />
        </div>
        <div>
          <h1 className="text-xl sm:text-2xl font-semibold text-gray-900 tracking-tight">
            User Management
          </h1>
          <p className="text-sm text-gray-600">Create accounts, manage roles and access</p>
        </div>
      </div>

      <CreateUserForm onCreated={(created) => setUsers((current) => [...current, created])} />

      <div className="bg-white border border-gray-200 rounded-xl shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-gray-50 border-b border-gray-200 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide">
                <th className="px-4 sm:px-6 py-3">User</th>
                <th className="px-4 sm:px-6 py-3">Role</th>
                <th className="px-4 sm:px-6 py-3">Status</th>
                <th className="px-4 sm:px-6 py-3">Created</th>
                <th className="px-4 sm:px-6 py-3">Last login</th>
                <th className="px-4 sm:px-6 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {users.map((user) => {
                const busy = busyUserId === user.user_id;
                return (
                  <tr key={user.user_id} className="hover:bg-gray-50 transition-colors">
                    <td className="px-4 sm:px-6 py-3.5">
                      <div className="flex items-center gap-3">
                        <div className="w-8 h-8 bg-gradient-to-br from-blue-600 to-blue-500 rounded-md flex items-center justify-center flex-shrink-0">
                          <User className="w-4 h-4 text-white" />
                        </div>
                        <div>
                          <div className="font-semibold text-gray-900">{user.username}</div>
                          {user.must_change_password && (
                            <div className="text-xs text-amber-600 font-medium">
                              Must change password
                            </div>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="px-4 sm:px-6 py-3.5">
                      <RoleBadge role={user.role} />
                    </td>
                    <td className="px-4 sm:px-6 py-3.5">
                      <StatusBadge active={user.is_active} />
                    </td>
                    <td className="px-4 sm:px-6 py-3.5 text-gray-600 whitespace-nowrap">
                      {formatDate(user.created_at)}
                    </td>
                    <td className="px-4 sm:px-6 py-3.5 text-gray-600 whitespace-nowrap">
                      {formatDate(user.last_login_at)}
                    </td>
                    <td className="px-4 sm:px-6 py-3.5">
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
                              ? 'border-gray-300 text-gray-600 hover:border-red-500 hover:text-red-600 hover:bg-red-50'
                              : 'border-gray-300 text-gray-600 hover:border-green-500 hover:text-green-600 hover:bg-green-50'
                            }`}
                        >
                          {user.is_active ? 'Disable' : 'Enable'}
                        </button>
                        <button
                          onClick={() => resetPassword(user)}
                          disabled={busy}
                          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border-[1.5px] border-gray-300 text-gray-600 hover:border-blue-500 hover:text-blue-600 hover:bg-blue-50 transition-all duration-200 active:scale-95 disabled:opacity-50"
                        >
                          {busy ? (
                            <Loader className="w-3.5 h-3.5 animate-spin" />
                          ) : (
                            <KeyRound className="w-3.5 h-3.5" />
                          )}
                          Reset password
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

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
