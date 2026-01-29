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
import { AlertTriangle, CheckCircle, XCircle, History, BarChart3 } from 'lucide-react';

import DiscrepancyList from './DiscrepancyList';
import Preview from './Preview';
import Card from '../ui/Card';
import Button from '../ui/Button';
import Spinner from '../ui/Spinner';
import EmptyState from '../ui/EmptyState';
import PageHeader from '../ui/PageHeader';
import { cn } from '../ui/cn';
import { chartColors, chartFont } from '../../theme/chartColors';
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

// Icon chip + value + label summary card, built on the kit Card.
const StatCard = ({ icon: Icon, chipClass, iconClass, label, value, hint }) => (
  <Card className="hover:shadow-md transition-shadow duration-200">
    <div className="flex items-start gap-4">
      <div className={cn('flex-shrink-0 p-2.5 rounded-lg', chipClass)}>
        {Icon && <Icon className={cn('h-6 w-6', iconClass)} />}
      </div>
      <div className="flex-1 min-w-0">
        <p className="text-sm font-medium text-gray-600 mb-1">{label}</p>
        <p className="text-2xl font-semibold text-gray-900">{value}</p>
        <p className="text-xs text-gray-500 mt-1">{hint}</p>
      </div>
    </div>
  </Card>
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
            chartColors.success,
            chartColors.error,
            chartColors.warning,
            chartColors.neutral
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
        <Spinner size="lg" text="Loading audit results..." />
      </div>
    );
  }

  if (error || !auditResults) {
    return (
      <div className="flex items-center justify-center min-h-96 px-4">
        <EmptyState
          icon={XCircle}
          tone="error"
          title="Unable to load audit results"
          description={error || 'No audit results are available for this session.'}
          action={
            <Button size="lg" icon={History} onClick={() => navigate('/history')}>
              Back to history
            </Button>
          }
          className="max-w-md w-full"
        />
      </div>
    );
  }

  const chartData = generateReportData();

  return (
    <div className="min-h-screen bg-white">
      <div className="w-full px-4 sm:px-6 lg:px-8 py-8 sm:py-12">
        <PageHeader
          icon={BarChart3}
          title="Audit results"
          subtitle="Comprehensive validation summary and detailed analysis"
          className="mb-8"
        />

        {/* Summary Cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
          <StatCard
            icon={CheckCircle}
            chipClass="bg-success-50"
            iconClass="text-success-600"
            label="Matched values"
            value={auditResults.summary?.matched ?? 0}
            hint="Successfully validated"
          />
          <StatCard
            icon={XCircle}
            chipClass="bg-error-50"
            iconClass="text-error-600"
            label="Mismatched values"
            value={auditResults.summary?.mismatched ?? 0}
            hint="Require attention"
          />
          <StatCard
            icon={AlertTriangle}
            chipClass="bg-gray-100"
            iconClass="text-gray-600"
            label="Unverified values"
            value={auditResults.summary?.unverifiable ?? 0}
            hint="Could not validate"
          />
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
                      ? 'border-brand-600 text-brand-600'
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
                    <h3 className="text-base font-semibold text-gray-900">Validation results distribution</h3>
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
                                  family: chartFont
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
