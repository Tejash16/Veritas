import React from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';
import Card from '../ui/Card';
import Button from '../ui/Button';

class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch(error, errorInfo) {
    console.error('Unhandled render error:', error, errorInfo?.componentStack);
  }

  handleRetry = () => {
    this.setState({ hasError: false });
  };

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-gray-50 flex flex-col justify-center py-12 px-4 sm:px-6 lg:px-8">
          <div className="sm:mx-auto sm:w-full sm:max-w-md">
            <div className="flex justify-center">
              <div className="w-12 h-12 bg-error-50 rounded-full flex items-center justify-center">
                <AlertTriangle className="h-6 w-6 text-error-500" />
              </div>
            </div>
            <h2 className="mt-6 text-center text-2xl sm:text-3xl font-semibold text-gray-900 tracking-tight">
              Something went wrong
            </h2>
            <p className="mt-2 text-center text-sm text-gray-600">
              An unexpected error occurred. Please try refreshing the page.
            </p>
          </div>

          <Card className="mt-8 sm:mx-auto sm:w-full sm:max-w-md">
            <div className="space-y-3">
              <Button icon={RefreshCw} fullWidth onClick={this.handleRetry}>
                Try again
              </Button>
              <Button variant="secondary" fullWidth onClick={() => window.location.reload()}>
                Refresh page
              </Button>
            </div>
          </Card>
        </div>
      );
    }

    return this.props.children;
  }
}

export default ErrorBoundary;
