import { apiService } from './api';

class AuthService {
  async login(credentials) {
    // Errors propagate unmodified so callers can read error.status/data
    // (rebuilding new Error(error.message) here used to drop them).
    const response = await apiService.login(credentials);
    return {
      token: response.access_token,
      refreshToken: response.refresh_token,
      mustChangePassword: response.must_change_password,
      user: response.user,
    };
  }

  async validateToken() {
    // Returns { user_id, username, role, must_change_password }
    return apiService.validateToken();
  }

  async logout(refreshToken) {
    // Local logout must always succeed — server-side revocation is best-effort
    if (!refreshToken) return;
    try {
      await apiService.logout(refreshToken);
    } catch (error) {
      console.error('Logout request failed:', error);
    }
  }

  async changePassword(currentPassword, newPassword) {
    // Returns { access_token, refresh_token, token_type, must_change_password }
    return apiService.changePassword({ currentPassword, newPassword });
  }
}

export const authService = new AuthService();
