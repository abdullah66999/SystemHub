import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App.jsx';
import { HudOverlayView } from './components/HudOverlayView.jsx';
import './styles/index.css';

const IS_HUD = typeof window !== 'undefined' && window.location.hash === '#hud';
if (IS_HUD && typeof document !== 'undefined') {
  document.documentElement.dataset.view = 'hud';
}

if (typeof HTMLInputElement !== 'undefined' && !('switch' in HTMLInputElement.prototype)) {
  import('input-switch-polyfill');
}

if (typeof document !== 'undefined') {
  const probe = document.createElement('div');
  probe.popover = 'hint';
  if (probe.popover !== 'hint') {
    document.addEventListener(
      'beforetoggle',
      ({ target, newState }) => {
        if (!(target instanceof HTMLElement)) return;
        const isToggletip =
          target.getAttribute('popover') === 'hint' &&
          document.querySelector(`[popovertarget="${CSS.escape(target.id)}"]`);
        if (newState === 'open' && isToggletip) {
          target.popover = 'auto';
        }
      },
      true
    );
  }

  document.addEventListener(
    'toggle',
    ({ target, newState }) => {
      if (!(target instanceof HTMLElement) || !target.id) return;
      const triggers = document.querySelectorAll(`[interestfor="${CSS.escape(target.id)}"]`);
      triggers.forEach((btn) => btn.setAttribute('aria-expanded', String(newState === 'open')));
    },
    true
  );

  if (typeof HTMLButtonElement !== 'undefined' && !('interestForElement' in HTMLButtonElement.prototype)) {
    import('interestfor');
  }
}

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    {IS_HUD ? <HudOverlayView /> : <App />}
  </React.StrictMode>
);
