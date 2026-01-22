import React from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { LogOut, User, Upload, Users, History } from 'lucide-react';

const Header = ({ user, onLogout }) => {
  const navigate = useNavigate();
  const location = useLocation();

  const navigationItems = [
    { path: '/upload', label: 'Upload', icon: Upload },
    { path: '/history', label: 'History', icon: History },
    ...(user?.role === 'admin' ? [{ path: '/admin/users', label: 'Users', icon: Users }] : []),
  ];

  return (
    <header className="sticky top-0 z-50 bg-white border-b border-gray-200 shadow-sm">
      <div className="w-full px-4 sm:px-6 lg:px-8">
        <div className="flex justify-between items-center h-14 sm:h-16">
          {/* Logo and Navigation */}
          <div className="flex items-center gap-6 md:gap-10">
            {/* Logo */}
            <button
              onClick={() => navigate('/')}
              className="flex items-center gap-2 sm:gap-3 hover:opacity-80 transition-opacity duration-200 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 rounded-lg"
              aria-label="Go to home"
            >
              <div className="w-8 h-8 sm:w-9 sm:h-9 bg-gradient-to-br from-blue-600 to-blue-500 rounded-lg flex items-center justify-center text-white text-base sm:text-lg font-bold">
                VA
              </div>
              <div className="hidden sm:flex flex-col">
                <span className="text-base sm:text-lg font-semibold text-gray-900 tracking-tight leading-tight">
                  Veritas AI
                </span>
              </div>
            </button>

            {/* Navigation */}
            <nav className="hidden md:flex gap-2">
              {navigationItems.map((item) => {
                const Icon = item.icon;
                const isActive = location.pathname.startsWith(item.path);

                return (
                  <button
                    key={item.path}
                    onClick={() => navigate(item.path)}
                    className={`flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium transition-all duration-200 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2
                      ${isActive
                        ? 'bg-blue-50 text-blue-600'
                        : 'text-gray-600 hover:bg-gray-50 hover:text-gray-900'
                      }`}
                    aria-label={`Navigate to ${item.label}`}
                  >
                    <Icon className="w-[18px] h-[18px]" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </nav>
          </div>

          {/* User Menu */}
          <div className="flex items-center gap-2 sm:gap-4">
            {user && (
              <>
                {/* User Info */}
                <div className="flex items-center gap-2 sm:gap-3 px-2 sm:px-4 py-1.5 sm:py-2 bg-gray-50 border border-gray-200 rounded-lg">
                  <div className="w-7 h-7 sm:w-8 sm:h-8 bg-gradient-to-br from-blue-600 to-blue-500 rounded-md flex items-center justify-center">
                    <User className="w-4 h-4 text-white" />
                  </div>
                  <div className="hidden sm:flex flex-col">
                    <span className="text-sm font-semibold text-gray-900 leading-tight">
                      {user.username.substring(0, 10)}
                    </span>
                    <span className="text-xs text-gray-500 leading-tight capitalize">
                      {user.role}
                    </span>
                  </div>
                </div>

                {/* Logout Button */}
                <button
                  onClick={onLogout}
                  className="flex items-center gap-2 px-3 sm:px-4 py-2 bg-white border-[1.5px] border-gray-300 hover:bg-red-50 hover:border-red-500 hover:text-red-600 rounded-lg text-sm font-semibold text-gray-600 transition-all duration-200 active:scale-95 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2"
                  aria-label="Logout"
                >
                  <LogOut className="w-[18px] h-[18px]" />
                  <span className="hidden sm:inline">Logout</span>
                </button>
              </>
            )}
          </div>
        </div>
      </div>
    </header>
  );
};

export default Header;