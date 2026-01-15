import axios from 'axios';

// Relative /api by default: nginx proxies it in Docker, the vite dev proxy in
// local dev. VITE_API_BASE_URL (baked at build time) overrides for edge cases.
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api';

class EnhancedApiService {
  constructor() {
    this.client = axios.create({
      baseURL: API_BASE_URL,
    });

    // Request interceptor
    this.client.interceptors.request.use(
      (config) => {
        const token = localStorage.getItem('veritas_token');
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
      (error) => {
        // Network / CORS / aborted requests won't have response
        const { response, config } = error || {};
        const status = response?.status;
        const data = response?.data;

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

  async getExcelMeta(fileId) {
    const response = await this.client.get(`/excel/meta`, {
      params: { file_id: fileId }
    });
    return response;
  }

  async getExcelPage({ fileId, sheet, r0, r1, c0, c1 }) {
    const response = await this.client.get(`/excel/page`, {
      params: {
        file_id: fileId,
        sheet,
        r0,
        r1,
        c0,
        c1
      }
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
}

// Export both names for backward compatibility
const apiService = new EnhancedApiService();
const enhancedApiService = apiService;

export { apiService, enhancedApiService };
export default apiService;

export async function getExcelMeta(fileId) {
  return apiService.getExcelMeta(fileId);
}

export async function getExcelPage(params) {
  return apiService.getExcelPage(params);
}

