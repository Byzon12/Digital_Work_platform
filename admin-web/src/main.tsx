import React, { Component } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import './styles.css';
import './brand.css';

class AdminAppErrorBoundary extends Component<React.PropsWithChildren, { error: Error | null }> {
  state: { error: Error | null } = { error: null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error) {
    console.error('Super Admin portal failed to render.', error);
  }

  render() {
    if (this.state.error) {
      return <main style={{ minHeight: '100vh', padding: 32, background: '#f4f6fa', color: '#172033', fontFamily: 'system-ui, sans-serif' }}>
        <h1 style={{ margin: '0 0 8px', fontSize: 22 }}>The Super Admin portal hit a display error</h1>
        <p style={{ margin: '0 0 16px', color: '#5d687b' }}>The error has been caught so the page does not stay blank. Reload the portal to try again.</p>
        <pre style={{ maxWidth: 900, overflow: 'auto', padding: 14, border: '1px solid #e1e5ed', borderRadius: 8, background: '#fff', whiteSpace: 'pre-wrap' }}>{this.state.error.message || 'Unknown display error'}</pre>
        <button onClick={() => window.location.reload()} style={{ marginTop: 4, padding: '9px 14px', border: 0, borderRadius: 6, background: '#315fdf', color: '#fff', fontWeight: 650 }}>Reload portal</button>
      </main>;
    }
    return this.props.children;
  }
}

const root = document.getElementById('root');
if (root) createRoot(root).render(<React.StrictMode><AdminAppErrorBoundary><App /></AdminAppErrorBoundary></React.StrictMode>);
