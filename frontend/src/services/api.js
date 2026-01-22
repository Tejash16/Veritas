import axios from 'axios';

// Relative /api by default: nginx proxies it in Docker, the vite dev proxy in
// local dev. VITE_API_BASE_URL (baked at build time) overrides for edge cases.
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api';

const ACCESS_TOKEN_KEY = 'veritas_token';
const REFRESH_TOKEN_KEY = 'veritas_refresh_token';

// Single-flight refresh: the first 401 starts the refresh, concurrent 401s
// await the same promise instead of firing their own.
let refreshPromise = null;

async function rawRefresh() {
  const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
  // Bare axios (not the instance): avoids interceptor recursion and unwrap
  const response = await axios.post(`${API_BASE_URL}/auth/refresh`, {
    refresh_token: refreshToken,
  });
  localStorage.setItem(ACCESS_TOKEN_KEY, response.data.access_token);
  localStorage.setItem(REFRESH_TOKEN_KEY, response.data.refresh_token);
}

class EnhancedApiService {
  constructor() {
    this.client = axios.create({
      baseURL: API_BASE_URL,
    });

    // Request interceptor
    this.client.interceptors.request.use(
      (config) => {
        const token = localStorage.getItem(ACCESS_TOKEN_KEY);
        if (token) {
          config.headers.Authorization = `Bearer ${token}`;
        }

        // console.log(`[API] ${config.method?.toUpperCase()} ${config.url}`, {
        //   data: config.data,
        //   params: config.params
        // });

        return config;
      },
      (error) => {
        // console.error('[API] Request error:', error);
        return Promise.reject(error);
      }
    );

    // Response interceptor
    this.client.interceptors.response.use(
      (response) => {
        // Always return the actual payload
        return response.data;
      },
      async (error) => {
        // Aborted requests (AbortController) keep their CanceledError identity
        // so callers (tile fetching) can tell an abort from a real failure.
        if (axios.isCancel(error)) {
          throw error;
        }

        // Network / CORS errors won't have response
        const { response, config } = error || {};
        const status = response?.status;
        const data = response?.data;

        // 401 → try one token refresh, then retry the original request once.
        // Auth endpoints themselves are excluded: a 401 there is a real failure.
        const isAuthUrl = ['/auth/login', '/auth/refresh', '/auth/logout'].some(
          (path) => config?.url?.includes(path)
        );
        if (
          status === 401 &&
          config &&
          !config._retry &&
          !isAuthUrl &&
          localStorage.getItem(REFRESH_TOKEN_KEY)
        ) {
          try {
            refreshPromise = refreshPromise || rawRefresh().finally(() => {
              refreshPromise = null;
            });
            await refreshPromise;
            config._retry = true;
            // Request interceptor re-reads the new token from localStorage;
            // the retried response flows through the unwrap arm as usual.
            return this.client(config);
          } catch {
            // Refresh failed — session is over: clear storage, back to login
            localStorage.removeItem(ACCESS_TOKEN_KEY);
            localStorage.removeItem(REFRESH_TOKEN_KEY);
            window.location.replace('/');
          }
        }

        // Prefer backend-provided detail/message; fall back to generic error
        const message =
          data?.detail ||
          data?.message ||
          error.message ||
          'An error occurred';

        // Build a richer error so callers can decide what to do
        const enriched = Object.assign(new Error(message), {
          status,        // e.g., 401, 403, 500, undefined for network errors
          data,          // the server payload (useful for field errors, etc.)
          url: config?.url,
          method: config?.method,
          isAxiosError: true,
        });

        throw enriched;
      }
    );
  }

  // Authentication
  async login(credentials) {
    const response = await this.client.post('/auth/login', credentials);
    return response;
  }

  async validateToken() {
    const response = await this.client.get('/auth/validate');
    return response;
  }

  async logout(refreshToken) {
    const response = await this.client.post('/auth/logout', { refresh_token: refreshToken });
    return response;
  }

  async changePassword({ currentPassword, newPassword }) {
    const response = await this.client.post('/auth/change-password', {
      current_password: currentPassword,
      new_password: newPassword,
    });
    return response;
  }

  // Admin user management
  async getUsers() {
    const response = await this.client.get('/admin/users');
    return response;
  }

  async createUser({ username, password, role }) {
    const response = await this.client.post('/admin/users', { username, password, role });
    return response;
  }

  async updateUser(userId, patch) {
    const response = await this.client.patch(`/admin/users/${userId}`, patch);
    return response;
  }

  async resetUserPassword(userId) {
    const response = await this.client.post(`/admin/users/${userId}/reset-password`);
    return response;
  }

  // Enhanced document operations
  async uploadDocuments(formData) {
    const response = await this.client.post('/upload/documents', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return response;
  }

  // Processing - Direct Validation Approach
  async processDocuments(sessionId) {
    const response = await this.client.post(`/process/comprehensive/${sessionId}`);
    return response;
  }

  async getProcessingStatus(sessionId) {
    const response = await this.client.get(`/process/status/${sessionId}`);
    return response;
  }

  // Audit Results
  async getAuditResults(auditSessionId) {
    const response = await this.client.get(`/audit/results/${auditSessionId}`);
    return response;
  }

  // Health check
  async healthCheck() {
    const response = await this.client.get('/health');
    return response;
  }

  // Excel viewer (tile-based, Phase 7)
  async getExcelTileMeta(documentId) {
    const response = await this.client.get(`/excel/${documentId}/meta`);
    return response;
  }

  async getExcelTile(documentId, { sheet, tr, tc }, signal) {
    const response = await this.client.get(`/excel/${documentId}/tile`, {
      params: { sheet, tr, tc },
      signal,
    });
    return response;
  }

  // Validation operations
  async getValidationData(sessionId) {
    const response = await this.client.get(`/validation/data/${sessionId}`);
    return response;
  }

  async startDirectAudit(sessionId) {
    const response = await this.client.post(`/validation/start-direct-audit/${sessionId}`);
    return response;
  }

  async getAuditStatus(auditSessionId) {
    const response = await this.client.get(`/audit/status/${auditSessionId}`);
    return response;
  }

  // PDF preview pages (rendered server-side by the processing job).
  // Returns a Blob — the response interceptor unwraps response.data as usual.
  async getPreviewPage(sessionId, page) {
    const blob = await this.client.get(`/sessions/${sessionId}/preview/${page}`, {
      responseType: 'blob',
    });
    return blob;
  }

  // Session history
  async getSessions() {
    const response = await this.client.get('/sessions');
    return response;
  }

  async getSession(sessionId) {
    const response = await this.client.get(`/sessions/${sessionId}`);
    return response;
  }

  async deleteSession(sessionId) {
    const response = await this.client.delete(`/sessions/${sessionId}`);
    return response;
  }
}

// Export both names for backward compatibility
const apiService = new EnhancedApiService();
const enhancedApiService = apiService;

export { apiService, enhancedApiService };
export default apiService;

export async function getExcelTileMeta(documentId) {
  return apiService.getExcelTileMeta(documentId);
}

export async function getExcelTile(documentId, coords, signal) {
  return apiService.getExcelTile(documentId, coords, signal);
}

