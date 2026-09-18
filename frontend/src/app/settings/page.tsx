import { Settings as SettingsIcon } from "lucide-react";

export default function SettingsPage() {
  return (
    <div className="min-h-screen">
      <header className="mb-8">
        <div className="flex items-center gap-3">
          <SettingsIcon className="w-8 h-8 text-flow-muted" />
          <h1 className="text-display-lg text-flow-text">Settings</h1>
        </div>
        <p className="text-body-md text-flow-muted mt-2">
          Configure FLOW Hub
        </p>
      </header>

      <div className="space-y-6">
        <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6">
          <h2 className="text-lg font-semibold mb-4">API Keys</h2>
          <div className="space-y-4">
            <div>
              <label className="block text-flow-muted text-sm mb-1">
                OpenRouter API Key
              </label>
              <input
                type="password"
                placeholder="sk-or-v1-..."
                className="w-full bg-flow-bg/60 border border-flow-border/60 rounded-lg px-4 py-2 text-flow-text placeholder:text-flow-muted focus:outline-none focus:border-flow-navy-3 focus:ring-1 focus:ring-flow-navy-3/30 transition-colors"
              />
            </div>
            <div>
              <label className="block text-flow-muted text-sm mb-1">
                Adzuna App ID
              </label>
              <input
                type="text"
                placeholder="your_app_id"
                className="w-full bg-flow-bg/60 border border-flow-border/60 rounded-lg px-4 py-2 text-flow-text placeholder:text-flow-muted focus:outline-none focus:border-flow-navy-3 focus:ring-1 focus:ring-flow-navy-3/30 transition-colors"
              />
            </div>
            <div>
              <label className="block text-flow-muted text-sm mb-1">
                Adzuna API Key
              </label>
              <input
                type="password"
                placeholder="your_api_key"
                className="w-full bg-flow-bg/60 border border-flow-border/60 rounded-lg px-4 py-2 text-flow-text placeholder:text-flow-muted focus:outline-none focus:border-flow-navy-3 focus:ring-1 focus:ring-flow-navy-3/30 transition-colors"
              />
            </div>
            <div>
              <label className="block text-flow-muted text-sm mb-1">
                Reed API Key
              </label>
              <input
                type="password"
                placeholder="your_reed_key"
                className="w-full bg-flow-bg/60 border border-flow-border/60 rounded-lg px-4 py-2 text-flow-text placeholder:text-flow-muted focus:outline-none focus:border-flow-navy-3 focus:ring-1 focus:ring-flow-navy-3/30 transition-colors"
              />
            </div>
          </div>
          <button className="mt-4 bg-gradient-navy text-white px-4 py-2 rounded-lg font-semibold hover:opacity-90 shadow-navy-glow-sm transition-opacity">
            Save Settings
          </button>
        </div>
      </div>
    </div>
  );
}