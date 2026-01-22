import React, { useState, useEffect } from 'react';
import { useParams, useLocation, useNavigate } from 'react-router-dom';
import { Pie } from 'react-chartjs-2';
import {
  Chart as ChartJS,
  ArcElement,
  Tooltip,
  Legend,
  CategoryScale,
  LinearScale,
  BarElement,
  Title
} from 'chart.js';
import { AlertTriangle, CheckCircle, XCircle, History } from 'lucide-react';

import DiscrepancyList from './DiscrepancyList';
import Preview from './Preview';
import LoadingSpinner from '../Common/LoadingSpinner';
import apiService from '../../services/api';
ChartJS.register(
  ArcElement,
  Tooltip,
  Legend,
  CategoryScale,
  LinearScale,
  BarElement,
  Title
);

const AuditDashboard = () => {
  const { sessionId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();

  const [auditResults, setAuditResults] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selectedTab, setSelectedTab] = useState('overview');

  useEffect(() => {
    // Fast path: results handed over by InteractiveValidation via router state.
    // Refresh / deep-link / history-reopen has no state — fetch from the API.
    if (location.state?.auditResults) {
      setAuditResults(location.state.auditResults);
      setLoading(false);
      return;
    }

    let cancelled = false;
    const loadResults = async () => {
      try {
        setLoading(true);
        setError(null);
        const results = await apiService.getAuditResults(sessionId);
        if (cancelled) return;
        if (results.audit_results) {
          setAuditResults(results.audit_results);
        } else if (results.status === 'failed') {
          setError('This audit failed before producing results.');
        } else {
          setError('This audit has not finished yet — results will be available once it completes.');
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message || 'Failed to load audit results');
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    };
    loadResults();
    return () => {
      cancelled = true;
    };
  }, [sessionId, location.state]);

  const generateReportData = () => {
    if (!auditResults) return null;

    const pieData = {
      labels: ['Matched', 'Mismatched', 'Formatting Errors', 'Unverifiable'],
      datasets: [
        {
          data: [
            auditResults.summary?.matched ?? 0,
            auditResults.summary?.mismatched ?? 0,
            auditResults.summary?.formatting_errors ?? 0,
            auditResults.summary?.unverifiable ?? 0
          ],
          backgroundColor: [
            '#10B981', // Green
            '#EF4444', // Red
            '#F59E0B', // Yellow
            '#6B7280'  // Gray
          ],
          borderWidth: 2,
          borderColor: '#ffffff'
        }
      ]
    };

    return { pieData };
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-96">
        <LoadingSpinner size="lg" text="Loading audit results..." />
      </div>
    );
  }

  if (error || !auditResults) {
    return (
      <div className="flex items-center justify-center min-h-96 px-4">
        <div className="text-center max-w-md bg-white border border-gray-200 rounded-xl shadow-sm p-8">
          <div className="inline-flex items-center justify-center w-16 h-16 bg-red-50 rounded-xl mb-4">
            <XCircle className="h-8 w-8 text-red-600" />
          </div>
          <h2 className="text-lg font-semibold text-gray-900 mb-2">
            Unable to Load Audit Results
          </h2>
          <p className="text-sm text-gray-600 mb-6">
            {error || 'No audit results are available for this session.'}
          </p>
          <button
            onClick={() => navigate('/history')}
            className="inline-flex items-center gap-2 px-6 py-3 bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold rounded-lg transition-all duration-200 active:scale-[0.98]"
          >
            <History className="w-[18px] h-[18px]" />
            Back to History
          </button>
        </div>
      </div>
    );
  }

  const chartData = generateReportData();

  return (
    <div className="min-h-screen bg-white">
      <div className="w-full px-4 sm:px-6 lg:px-8 py-8 sm:py-12">
        {/* Header Section */}
        <div className="mb-8">
          <div className="border-l-4 border-blue-600 pl-6 mb-8">
            <h1 className="text-2xl sm:text-3xl font-semibold text-gray-900 tracking-tight mb-2">
              Audit Results
            </h1>
            <p className="text-sm text-gray-600">
              Comprehensive validation summary and detailed analysis
            </p>
          </div>
        </div>

        {/* Summary Cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
          {/* Matched Card */}
          <div className="bg-white border border-gray-200 rounded-lg p-6 hover:shadow-md transition-shadow duration-200">
            <div className="flex items-start gap-4">
              <div className="flex-shrink-0 p-2.5 bg-green-50 rounded-lg">
                <CheckCircle className="h-6 w-6 text-green-600" />
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-gray-600 mb-1">Matched Values</p>
                <p className="text-2xl font-semibold text-gray-900">
                  {auditResults.summary?.matched ?? 0}
                </p>
                <p className="text-xs text-gray-500 mt-1">Successfully validated</p>
              </div>
            </div>
          </div>

          {/* Mismatched Card */}
          <div className="bg-white border border-gray-200 rounded-lg p-6 hover:shadow-md transition-shadow duration-200">
            <div className="flex items-start gap-4">
              <div className="flex-shrink-0 p-2.5 bg-red-50 rounded-lg">
                <XCircle className="h-6 w-6 text-red-600" />
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-gray-600 mb-1">Mismatched Values</p>
                <p className="text-2xl font-semibold text-gray-900">
                  {auditResults.summary?.mismatched ?? 0}
                </p>
                <p className="text-xs text-gray-500 mt-1">Require attention</p>
              </div>
            </div>
          </div>

          {/* Unverified Card */}
          <div className="bg-white border border-gray-200 rounded-lg p-6 hover:shadow-md transition-shadow duration-200">
            <div className="flex items-start gap-4">
              <div className="flex-shrink-0 p-2.5 bg-gray-100 rounded-lg">
                <AlertTriangle className="h-6 w-6 text-gray-600" />
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-gray-600 mb-1">Unverified Values</p>
                <p className="text-2xl font-semibold text-gray-900">
                  {auditResults.summary?.unverifiable ?? 0}
                </p>
                <p className="text-xs text-gray-500 mt-1">Could not validate</p>
              </div>
            </div>
          </div>
        </div>

        {/* Main Content Area */}
        <div className="bg-gray-50 border border-gray-200 rounded-lg overflow-hidden">
          {/* Tab Navigation */}
          <div className="bg-white border-b border-gray-200">
            <nav className="flex space-x-8 px-6" aria-label="Tabs">
              {[
                { id: 'overview', name: 'Overview' },
                { id: 'discrepancies', name: 'Discrepancies' },
                { id: 'preview', name: 'Preview' }
              ].map((tab) => (
                <button
                  key={tab.id}
                  onClick={() => setSelectedTab(tab.id)}
                  className={`py-4 px-1 border-b-2 font-medium text-sm transition-colors duration-150 ${
                    selectedTab === tab.id
                      ? 'border-blue-600 text-blue-600'
                      : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                  }`}
                >
                  {tab.name}
                </button>
              ))}
            </nav>
          </div>

          {/* Tab Content */}
          <div className="bg-white p-6">
            {selectedTab === 'overview' && (
              <div className="space-y-6">
                {/* Chart Section */}
                <div>
                  <div className="mb-4">
                    <h3 className="text-base font-semibold text-gray-900">Validation Results Distribution</h3>
                    <p className="text-sm text-gray-600 mt-1">Visual breakdown of audit findings</p>
                  </div>
                  <div className="bg-gray-50 border border-gray-200 rounded-lg p-8">
                    <div className="max-w-md mx-auto h-80">
                      {chartData?.pieData && <Pie
                        data={chartData.pieData}
                        options={{
                          responsive: true,
                          maintainAspectRatio: false,
                          plugins: {
                            legend: {
                              position: 'bottom',
                              labels: {
                                padding: 16,
                                font: {
                                  size: 12,
                                  family: '-apple-system, BlinkMacSystemFont, "Segoe UI", "Inter", "Roboto", sans-serif'
                                },
                                usePointStyle: true,
                                pointStyle: 'circle'
                              }
                            },
                            tooltip: {
                              backgroundColor: 'rgba(0, 0, 0, 0.8)',
                              padding: 12,
                              titleFont: { size: 13 },
                              bodyFont: { size: 12 },
                              cornerRadius: 6
                            }
                          },
                        }}
                      />}
                    </div>
                  </div>
                </div>
              </div>
            )}

            {selectedTab === 'discrepancies' && (
              <DiscrepancyList discrepancies={auditResults.detailed_results || []} />
            )}

            {selectedTab === 'preview' && (
              <Preview preview={auditResults.detailed_results} sessionId={sessionId} />
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default AuditDashboard;