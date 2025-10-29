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
import { AlertTriangle, CheckCircle, XCircle } from 'lucide-react';

import DiscrepancyList from './DiscrepancyList';
import Preview from './Preview';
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
  
  const [auditResults, setAuditResults] = useState(null);
  const [selectedTab, setSelectedTab] = useState('overview');

  useEffect(() => {
    if (location.state?.auditResults) {
      setAuditResults(location.state.auditResults);
      // console.log('[Audit Dashboard] Received audit results:', auditResults);
    }
  }, [location.state]);

  const generateReportData = () => {
    if (!auditResults) return null;

    const pieData = {
      labels: ['Matched', 'Mismatched', 'Formatting Errors', 'Unverifiable'],
      datasets: [
        {
          data: [
            auditResults.summary.matched,
            auditResults.summary.mismatched,
            auditResults.summary.formatting_errors,
            auditResults.summary.unverifiable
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

  if (!auditResults) {
    return (
      <div className="flex items-center justify-center min-h-96">
        <div className="animate-spin rounded-full h-32 w-32 border-b-2 border-blue-600"></div>
      </div>
    );
  }

  const chartData = generateReportData();

  return (
    <div className="min-h-screen bg-white">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 sm:py-12">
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
                  {auditResults.summary.matched}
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
                  {auditResults.summary.mismatched}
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
                  {auditResults.summary.unverifiable}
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