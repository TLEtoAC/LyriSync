import { StrictMode, type ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './App';
import './styles.css';

const root = document.getElementById('root');
if (!root) throw new Error('Missing application root.');

const application: ReactNode = <StrictMode><App /></StrictMode>;
createRoot(root).render(application);
