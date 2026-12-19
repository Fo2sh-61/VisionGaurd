import { useState } from 'react';
import {
  User,
  Bell,
  Shield,
  Monitor,
  HardDrive,
  Database,
  Wifi,
  Save,
  Moon,
  Video,
  AlertTriangle,
  Clock,
} from 'lucide-react';

export default function Settings() {
  const [settings, setSettings] = useState({
    // Notification Settings
    emailNotifications: true,
    pushNotifications: true,
    criticalAlertsOnly: false,
    alertSound: true,
    
    // Display Settings
    darkMode: true,
    cameraGridSize: 9,
    autoRefreshInterval: 5,
    
    // Recording Settings
    recordingQuality: 'high',
    retentionDays: 30,
    motionDetection: true,
    
    // System Settings
    autoLogout: 30,
    streamQuality: 'adaptive',
  });

  const handleToggle = (key: string) => {
    setSettings({ ...settings, [key]: !settings[key as keyof typeof settings] });
  };

  const handleSelect = (key: string, value: any) => {
    setSettings({ ...settings, [key]: value });
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div>
        <h1 className="text-3xl font-bold text-white mb-2">System Settings</h1>
        <p className="text-slate-400">Configure your security system preferences</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Notification Settings */}
        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
          <div className="flex items-center gap-3 mb-6">
            <div className="w-10 h-10 bg-blue-500/10 rounded-xl flex items-center justify-center">
              <Bell className="w-5 h-5 text-blue-500" />
            </div>
            <div>
              <h3 className="text-lg font-semibold text-white">Notifications</h3>
              <p className="text-xs text-slate-400">Manage alert preferences</p>
            </div>
          </div>

          <div className="space-y-4">
            <div className="flex items-center justify-between p-4 bg-slate-800/30 rounded-xl">
              <div>
                <p className="text-sm font-medium text-white">Email Notifications</p>
                <p className="text-xs text-slate-400">Receive alerts via email</p>
              </div>
              <button
                onClick={() => handleToggle('emailNotifications')}
                className={`relative w-12 h-6 rounded-full transition-colors ${
                  settings.emailNotifications ? 'bg-blue-600' : 'bg-slate-700'
                }`}
              >
                <div
                  className={`absolute top-1 left-1 w-4 h-4 bg-white rounded-full transition-transform ${
                    settings.emailNotifications ? 'translate-x-6' : 'translate-x-0'
                  }`}
                ></div>
              </button>
            </div>

            <div className="flex items-center justify-between p-4 bg-slate-800/30 rounded-xl">
              <div>
                <p className="text-sm font-medium text-white">Push Notifications</p>
                <p className="text-xs text-slate-400">Real-time alerts on screen</p>
              </div>
              <button
                onClick={() => handleToggle('pushNotifications')}
                className={`relative w-12 h-6 rounded-full transition-colors ${
                  settings.pushNotifications ? 'bg-blue-600' : 'bg-slate-700'
                }`}
              >
                <div
                  className={`absolute top-1 left-1 w-4 h-4 bg-white rounded-full transition-transform ${
                    settings.pushNotifications ? 'translate-x-6' : 'translate-x-0'
                  }`}
                ></div>
              </button>
            </div>

            <div className="flex items-center justify-between p-4 bg-slate-800/30 rounded-xl">
              <div>
                <p className="text-sm font-medium text-white">Alert Sound</p>
                <p className="text-xs text-slate-400">Play sound for new alerts</p>
              </div>
              <button
                onClick={() => handleToggle('alertSound')}
                className={`relative w-12 h-6 rounded-full transition-colors ${
                  settings.alertSound ? 'bg-blue-600' : 'bg-slate-700'
                }`}
              >
                <div
                  className={`absolute top-1 left-1 w-4 h-4 bg-white rounded-full transition-transform ${
                    settings.alertSound ? 'translate-x-6' : 'translate-x-0'
                  }`}
                ></div>
              </button>
            </div>

            <div className="flex items-center justify-between p-4 bg-slate-800/30 rounded-xl">
              <div>
                <p className="text-sm font-medium text-white">Critical Alerts Only</p>
                <p className="text-xs text-slate-400">Filter non-critical alerts</p>
              </div>
              <button
                onClick={() => handleToggle('criticalAlertsOnly')}
                className={`relative w-12 h-6 rounded-full transition-colors ${
                  settings.criticalAlertsOnly ? 'bg-blue-600' : 'bg-slate-700'
                }`}
              >
                <div
                  className={`absolute top-1 left-1 w-4 h-4 bg-white rounded-full transition-transform ${
                    settings.criticalAlertsOnly ? 'translate-x-6' : 'translate-x-0'
                  }`}
                ></div>
              </button>
            </div>
          </div>
        </div>

        {/* Display Settings */}
        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
          <div className="flex items-center gap-3 mb-6">
            <div className="w-10 h-10 bg-purple-500/10 rounded-xl flex items-center justify-center">
              <Monitor className="w-5 h-5 text-purple-500" />
            </div>
            <div>
              <h3 className="text-lg font-semibold text-white">Display</h3>
              <p className="text-xs text-slate-400">Visual preferences</p>
            </div>
          </div>

          <div className="space-y-4">
            <div className="p-4 bg-slate-800/30 rounded-xl space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-white">Camera Grid Size</p>
                  <p className="text-xs text-slate-400">Cameras per view</p>
                </div>
                <span className="text-sm font-medium text-blue-500">{settings.cameraGridSize}</span>
              </div>
              <div className="flex gap-2">
                {[4, 9, 16].map((size) => (
                  <button
                    key={size}
                    onClick={() => handleSelect('cameraGridSize', size)}
                    className={`flex-1 py-2 px-3 rounded-lg text-sm font-medium transition-colors ${
                      settings.cameraGridSize === size
                        ? 'bg-blue-600 text-white'
                        : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
                    }`}
                  >
                    {size}
                  </button>
                ))}
              </div>
            </div>

            <div className="p-4 bg-slate-800/30 rounded-xl space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-white">Auto Refresh</p>
                  <p className="text-xs text-slate-400">Dashboard update interval</p>
                </div>
                <span className="text-sm font-medium text-purple-500">{settings.autoRefreshInterval}s</span>
              </div>
              <input
                type="range"
                min="3"
                max="30"
                value={settings.autoRefreshInterval}
                onChange={(e) => handleSelect('autoRefreshInterval', parseInt(e.target.value))}
                className="w-full h-2 bg-slate-700 rounded-lg appearance-none cursor-pointer accent-purple-600"
              />
            </div>

            <div className="p-4 bg-slate-800/30 rounded-xl">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-white">Stream Quality</p>
                  <p className="text-xs text-slate-400">Live video quality</p>
                </div>
                <select
                  value={settings.streamQuality}
                  onChange={(e) => handleSelect('streamQuality', e.target.value)}
                  className="px-3 py-1.5 bg-slate-700 border border-slate-600 rounded-lg text-sm text-white focus:outline-none focus:border-purple-500"
                >
                  <option value="low">Low (480p)</option>
                  <option value="medium">Medium (720p)</option>
                  <option value="high">High (1080p)</option>
                  <option value="adaptive">Adaptive</option>
                </select>
              </div>
            </div>
          </div>
        </div>

        {/* Recording Settings */}
        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
          <div className="flex items-center gap-3 mb-6">
            <div className="w-10 h-10 bg-red-500/10 rounded-xl flex items-center justify-center">
              <Video className="w-5 h-5 text-red-500" />
            </div>
            <div>
              <h3 className="text-lg font-semibold text-white">Recording</h3>
              <p className="text-xs text-slate-400">DVR and storage settings</p>
            </div>
          </div>

          <div className="space-y-4">
            <div className="p-4 bg-slate-800/30 rounded-xl">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-white">Recording Quality</p>
                  <p className="text-xs text-slate-400">Storage vs quality</p>
                </div>
                <select
                  value={settings.recordingQuality}
                  onChange={(e) => handleSelect('recordingQuality', e.target.value)}
                  className="px-3 py-1.5 bg-slate-700 border border-slate-600 rounded-lg text-sm text-white focus:outline-none focus:border-red-500"
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="ultra">Ultra</option>
                </select>
              </div>
            </div>

            <div className="p-4 bg-slate-800/30 rounded-xl space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-white">Retention Period</p>
                  <p className="text-xs text-slate-400">Days to keep recordings</p>
                </div>
                <span className="text-sm font-medium text-red-500">{settings.retentionDays} days</span>
              </div>
              <input
                type="range"
                min="7"
                max="90"
                value={settings.retentionDays}
                onChange={(e) => handleSelect('retentionDays', parseInt(e.target.value))}
                className="w-full h-2 bg-slate-700 rounded-lg appearance-none cursor-pointer accent-red-600"
              />
            </div>

            <div className="flex items-center justify-between p-4 bg-slate-800/30 rounded-xl">
              <div>
                <p className="text-sm font-medium text-white">Motion Detection</p>
                <p className="text-xs text-slate-400">Record on motion only</p>
              </div>
              <button
                onClick={() => handleToggle('motionDetection')}
                className={`relative w-12 h-6 rounded-full transition-colors ${
                  settings.motionDetection ? 'bg-red-600' : 'bg-slate-700'
                }`}
              >
                <div
                  className={`absolute top-1 left-1 w-4 h-4 bg-white rounded-full transition-transform ${
                    settings.motionDetection ? 'translate-x-6' : 'translate-x-0'
                  }`}
                ></div>
              </button>
            </div>
          </div>
        </div>

        {/* System Settings */}
        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
          <div className="flex items-center gap-3 mb-6">
            <div className="w-10 h-10 bg-green-500/10 rounded-xl flex items-center justify-center">
              <Shield className="w-5 h-5 text-green-500" />
            </div>
            <div>
              <h3 className="text-lg font-semibold text-white">System</h3>
              <p className="text-xs text-slate-400">Security and session</p>
            </div>
          </div>

          <div className="space-y-4">
            <div className="p-4 bg-slate-800/30 rounded-xl space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-white">Auto Logout</p>
                  <p className="text-xs text-slate-400">Inactivity timeout (minutes)</p>
                </div>
                <span className="text-sm font-medium text-green-500">{settings.autoLogout}min</span>
              </div>
              <div className="flex gap-2">
                {[15, 30, 60].map((time) => (
                  <button
                    key={time}
                    onClick={() => handleSelect('autoLogout', time)}
                    className={`flex-1 py-2 px-3 rounded-lg text-sm font-medium transition-colors ${
                      settings.autoLogout === time
                        ? 'bg-green-600 text-white'
                        : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
                    }`}
                  >
                    {time}
                  </button>
                ))}
              </div>
            </div>

            <div className="p-4 bg-slate-800/30 rounded-xl">
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-sm text-slate-300">DVR Units Connected</span>
                  <span className="text-sm font-medium text-white">13</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm text-slate-300">Total Cameras</span>
                  <span className="text-sm font-medium text-white">208</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm text-slate-300">Storage Used</span>
                  <span className="text-sm font-medium text-green-500">67%</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Save Button */}
      <div className="flex justify-end">
        <button className="px-8 py-3 bg-gradient-to-r from-blue-600 to-purple-600 hover:from-blue-700 hover:to-purple-700 text-white font-semibold rounded-xl shadow-lg shadow-blue-500/25 hover:shadow-blue-500/40 transition-all flex items-center gap-2">
          <Save className="w-5 h-5" />
          Save Settings
        </button>
      </div>
    </div>
  );
}
