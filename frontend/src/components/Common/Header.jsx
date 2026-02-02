import React, { useState, useRef, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { LogOut, User, Upload, Users, History, KeyRound, ChevronDown, Menu, X } from 'lucide-react';
import { BRAND } from '../../config/branding.js';
import { cn } from '../ui/cn';

const Header = ({ user, onLogout }) => {
  const navigate = useNavigate();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const menuRef = useRef(null);

  const displayName = user?.username ?? '—';

  const navigationItems = [
    { path: '/upload', label: 'Upload', icon: Upload },
    { path: '/history', label: 'History', icon: History },
    ...(user?.role === 'admin' ? [{ path: '/admin/users', label: 'Users', icon: Users }] : []),
  ];

  // Close the user dropdown on outside click / Escape.
  useEffect(() => {
    if (!menuOpen) return undefined;
    const onClick = (e) => {
      if (menuRef.current && !menuRef.current.contains(e.target)) setMenuOpen(false);
    };
    const onKey = (e) => {
      if (e.key === 'Escape') setMenuOpen(false);
    };
    document.addEventListener('mousedown', onClick);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onClick);
      document.removeEventListener('keydown', onKey);
    };
  }, [menuOpen]);

  // Close the mobile panel on navigation.
  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  const go = (path) => {
    navigate(path);
    setMenuOpen(false);
    setMobileOpen(false);
  };

  const navButton = (item, mobile = false) => {
    const Icon = item.icon;
    const isActive = location.pathname.startsWith(item.path);
    return (
      <button
        key={item.path}
        onClick={() => go(item.path)}
        className={cn(
          'flex items-center gap-2 rounded-lg text-sm font-medium transition-all duration-200',
          'focus:outline-none focus:ring-2 focus:ring-accent-400 focus:ring-offset-2 focus:ring-offset-brand-900',
          mobile ? 'w-full px-3 py-2.5' : 'px-3 py-2',
          isActive ? 'bg-brand-600 text-white' : 'text-brand-100 hover:bg-white/10 hover:text-white',
        )}
        aria-label={`Navigate to ${item.label}`}
      >
        <Icon className="w-[18px] h-[18px]" />
        <span>{item.label}</span>
      </button>
    );
  };

  return (
    <header className="sticky top-0 z-50 bg-brand-900 border-b border-brand-800 shadow-sm">
      <div className="w-full px-4 sm:px-6 lg:px-8">
        <div className="flex justify-between items-center h-14 sm:h-16">
          {/* Logo and Navigation */}
          <div className="flex items-center gap-3 md:gap-10">
            {/* Mobile menu toggle */}
            <button
              onClick={() => setMobileOpen((v) => !v)}
              className="md:hidden p-2 -ml-2 rounded-lg text-brand-100 hover:bg-white/10 focus:outline-none focus:ring-2 focus:ring-accent-400"
              aria-label={mobileOpen ? 'Close menu' : 'Open menu'}
              aria-expanded={mobileOpen}
            >
              {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
            </button>

            {/* Logo */}
            <button
              onClick={() => go('/')}
              className="flex items-center gap-2 sm:gap-3 hover:opacity-80 transition-opacity duration-200 focus:outline-none focus:ring-2 focus:ring-accent-400 focus:ring-offset-2 focus:ring-offset-brand-900 rounded-lg"
              aria-label="Go to home"
            >
              <div className="w-8 h-8 sm:w-9 sm:h-9 bg-accent-400 rounded-lg flex items-center justify-center text-brand-950 text-base sm:text-lg font-bold">
                {BRAND.monogram}
              </div>
              <span className="hidden sm:block text-base sm:text-lg font-semibold text-white tracking-tight leading-tight">
                {BRAND.appName}
              </span>
            </button>

            {/* Desktop navigation */}
            <nav className="hidden md:flex gap-2">{navigationItems.map((item) => navButton(item))}</nav>
          </div>

          {/* User menu */}
          {user && (
            <div className="relative" ref={menuRef}>
              <button
                onClick={() => setMenuOpen((v) => !v)}
                className="flex items-center gap-2 sm:gap-3 px-2 sm:px-3 py-1.5 sm:py-2 bg-white/10 border border-white/15 rounded-lg hover:bg-white/15 transition-colors focus:outline-none focus:ring-2 focus:ring-accent-400 focus:ring-offset-2 focus:ring-offset-brand-900"
                aria-haspopup="menu"
                aria-expanded={menuOpen}
                aria-label="User menu"
              >
                <div className="w-7 h-7 sm:w-8 sm:h-8 bg-accent-400 rounded-md flex items-center justify-center flex-shrink-0">
                  <User className="w-4 h-4 text-brand-950" />
                </div>
                <div className="hidden sm:flex flex-col items-start" title={displayName}>
                  <span className="text-sm font-semibold text-white leading-tight max-w-[8rem] truncate">
                    {displayName}
                  </span>
                  <span className="text-xs text-brand-200 leading-tight capitalize">{user.role}</span>
                </div>
                <ChevronDown
                  className={cn('w-4 h-4 text-brand-200 transition-transform', menuOpen && 'rotate-180')}
                />
              </button>

              {menuOpen && (
                <div
                  role="menu"
                  className="absolute right-0 mt-2 w-56 bg-white border border-gray-200 rounded-lg shadow-modal py-1.5 z-50"
                >
                  <div className="px-4 py-2.5 border-b border-gray-100 sm:hidden">
                    <p className="text-sm font-semibold text-gray-900 truncate">{displayName}</p>
                    <p className="text-xs text-gray-500 capitalize">{user.role}</p>
                  </div>
                  <button
                    role="menuitem"
                    onClick={() => go('/change-password')}
                    className="w-full flex items-center gap-2.5 px-4 py-2.5 text-sm text-gray-700 hover:bg-gray-50 transition-colors"
                  >
                    <KeyRound className="w-4 h-4 text-gray-400" />
                    Change password
                  </button>
                  <button
                    role="menuitem"
                    onClick={() => {
                      setMenuOpen(false);
                      onLogout();
                    }}
                    className="w-full flex items-center gap-2.5 px-4 py-2.5 text-sm text-error-600 hover:bg-error-50 transition-colors"
                  >
                    <LogOut className="w-4 h-4" />
                    Logout
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Mobile navigation panel */}
      {mobileOpen && (
        <nav className="md:hidden border-t border-brand-800 bg-brand-900 px-4 py-3 space-y-1">
          {navigationItems.map((item) => navButton(item, true))}
        </nav>
      )}
    </header>
  );
};

export default Header;
