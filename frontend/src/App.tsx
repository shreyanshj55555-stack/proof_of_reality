import { useState } from 'react';
import { HomePage } from './pages/HomePage';
import type { AppMode } from './types/api';

export function App() {
  const [mode, setMode] = useState<AppMode>('public');

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <HomePage mode={mode} onModeChange={setMode} />
    </div>
  );
}

export default App;
