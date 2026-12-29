import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import './styles.css';
import './post.css';
import './ecosystem.css';
import './workspace.css';
import './landing.css';
import './brand.css';
import './tasking.css';
import './hyperlocal.css';

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);
