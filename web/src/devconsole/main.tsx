/** The developer console (spec 032). Its own entry and its own build
 *  (`vite.devconsole.config.ts` -> `web/dist-dev`); the site console never
 *  imports anything from this folder. */

import { StrictMode, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Boxes } from './Boxes';
import { Shell } from './Shell';
import type { Box } from './types';
import './devconsole.css';

function Console() {
  const [open, setOpen] = useState<Box | null>(null);
  return open ? <Shell box={open} onBack={() => setOpen(null)} /> : <Boxes onOpen={setOpen} />;
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Console />
  </StrictMode>,
);
