import React from 'react';
import { AlertTriangle, RotateCw } from 'lucide-react';

interface State { hasError: boolean; error?: Error }

export default class ErrorBoundary extends React.Component<
  { children: React.ReactNode }, State
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }
  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }
  componentDidCatch(error: Error, info: React.ErrorInfo) {
    // Log to console so a user hitting F12 can see what happened.
    // eslint-disable-next-line no-console
    console.error('[Tera26] Render error:', error, info);
  }
  reload = () => { this.setState({ hasError: false }); window.location.reload(); };
  dismiss = () => { this.setState({ hasError: false, error: undefined }); };
  render() {
    if (!this.state.hasError) return this.props.children;
    return (
      <div className="min-h-[50vh] flex items-center justify-center p-8">
        <div className="card max-w-xl bg-rose-50 dark:bg-rose-900/20 border-rose-200 dark:border-rose-800">
          <div className="flex items-start gap-3">
            <div className="w-12 h-12 rounded-full bg-rose-100 dark:bg-rose-900/40 text-rose-700 dark:text-rose-300 flex items-center justify-center shrink-0">
              <AlertTriangle size={22}/>
            </div>
            <div className="flex-1">
              <h2 className="text-lg font-semibold text-rose-900 dark:text-rose-100">Something went wrong on this page</h2>
              <p className="text-sm text-ink-700 dark:text-ink-300 mt-1">
                The UI caught a render error — the rest of the app is still fine. Your session data is safe on the server.
              </p>
              {this.state.error?.message && (
                <pre className="mt-3 p-2 bg-ink-900 text-rose-200 text-[11px] rounded overflow-x-auto max-h-32 scroll-thin">
                  {this.state.error.message}
                </pre>
              )}
              <div className="flex gap-2 mt-4">
                <button onClick={this.dismiss} className="btn-secondary"><RotateCw size={14}/> Dismiss</button>
                <button onClick={this.reload} className="btn-primary"><RotateCw size={14}/> Reload page</button>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }
}
