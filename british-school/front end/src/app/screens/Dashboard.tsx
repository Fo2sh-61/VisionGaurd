import {
  Camera,
  AlertTriangle,
  Users,
  TrendingUp,
  Eye,
  Shield,
  Activity,
  Clock,
} from 'lucide-react';
import { AreaChart, Area, BarChart, Bar, ResponsiveContainer, XAxis, YAxis, Tooltip } from 'recharts';
import { useNavigate } from 'react-router';

// Mock data
const activityData = [
  { id: 'act-1', time: '00:00', alerts: 2, people: 12 },
  { id: 'act-2', time: '04:00', alerts: 1, people: 5 },
  { id: 'act-3', time: '08:00', alerts: 8, people: 145 },
  { id: 'act-4', time: '12:00', alerts: 5, people: 234 },
  { id: 'act-5', time: '16:00', alerts: 12, people: 198 },
  { id: 'act-6', time: '20:00', alerts: 7, people: 87 },
];

const alertsByType = [
  { id: 'alert-1', type: 'Intrusion', count: 12 },
  { id: 'alert-2', type: 'Suspicious', count: 8 },
  { id: 'alert-3', type: 'Crowd', count: 5 },
  { id: 'alert-4', type: 'Vehicle', count: 3 },
];

const recentAlerts = [
  { id: 1, type: 'Critical', location: 'Main Gate', time: '2 min ago', camera: 'CAM-01' },
  { id: 2, type: 'Warning', location: 'Parking Lot B', time: '5 min ago', camera: 'CAM-15' },
  { id: 3, type: 'Info', location: 'Building A Entrance', time: '8 min ago', camera: 'CAM-07' },
  { id: 4, type: 'Warning', location: 'Sports Complex', time: '12 min ago', camera: 'CAM-22' },
];

const cameraStatus = [
  { zone: 'DVR-01 to DVR-04', total: 64, online: 63, offline: 1 },
  { zone: 'DVR-05 to DVR-08', total: 64, online: 64, offline: 0 },
  { zone: 'DVR-09 to DVR-10', total: 28, online: 28, offline: 0 },
  { zone: 'DVR-11 to DVR-13', total: 44, online: 44, offline: 0 },
];

export default function Dashboard() {
  const navigate = useNavigate();

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div>
        <h1 className="text-3xl font-bold text-white mb-2">Security Dashboard</h1>
        <p className="text-slate-400">Real-time overview of campus security operations</p>
      </div>

      {/* Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
        {/* Active Cameras */}
        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
          <div className="flex items-start justify-between mb-4">
            <div className="w-12 h-12 bg-blue-500/10 rounded-xl flex items-center justify-center">
              <Camera className="w-6 h-6 text-blue-500" />
            </div>
            <div className="px-2 py-1 bg-green-500/10 rounded-lg">
              <span className="text-xs text-green-500 font-medium">99%</span>
            </div>
          </div>
          <h3 className="text-3xl font-bold text-white mb-1">207</h3>
          <p className="text-slate-400 text-sm">Active Cameras</p>
          <div className="mt-4 flex items-center gap-2 text-xs text-slate-400">
            <TrendingUp className="w-4 h-4" />
            <span>13 DVRs • 208 total cameras</span>
          </div>
        </div>

        {/* Active Alerts */}
        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
          <div className="flex items-start justify-between mb-4">
            <div className="w-12 h-12 bg-red-500/10 rounded-xl flex items-center justify-center">
              <AlertTriangle className="w-6 h-6 text-red-500" />
            </div>
            <div className="px-2 py-1 bg-red-500/10 rounded-lg">
              <span className="text-xs text-red-500 font-medium">+3</span>
            </div>
          </div>
          <h3 className="text-3xl font-bold text-white mb-1">12</h3>
          <p className="text-slate-400 text-sm">Active Alerts</p>
          <div className="mt-4 flex items-center gap-2 text-xs text-red-500">
            <Activity className="w-4 h-4" />
            <span>3 require attention</span>
          </div>
        </div>

        {/* People Detected */}
        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
          <div className="flex items-start justify-between mb-4">
            <div className="w-12 h-12 bg-purple-500/10 rounded-xl flex items-center justify-center">
              <Users className="w-6 h-6 text-purple-500" />
            </div>
            <div className="px-2 py-1 bg-purple-500/10 rounded-lg">
              <span className="text-xs text-purple-500 font-medium">Live</span>
            </div>
          </div>
          <h3 className="text-3xl font-bold text-white mb-1">234</h3>
          <p className="text-slate-400 text-sm">People on Campus</p>
          <div className="mt-4 flex items-center gap-2 text-xs text-purple-500">
            <Eye className="w-4 h-4" />
            <span>42 tracked individuals</span>
          </div>
        </div>

        {/* System Health */}
        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
          <div className="flex items-start justify-between mb-4">
            <div className="w-12 h-12 bg-green-500/10 rounded-xl flex items-center justify-center">
              <Shield className="w-6 h-6 text-green-500" />
            </div>
            <div className="px-2 py-1 bg-green-500/10 rounded-lg">
              <span className="text-xs text-green-500 font-medium">Optimal</span>
            </div>
          </div>
          <h3 className="text-3xl font-bold text-white mb-1">98%</h3>
          <p className="text-slate-400 text-sm">System Health</p>
          <div className="mt-4 flex items-center gap-2 text-xs text-green-500">
            <Activity className="w-4 h-4" />
            <span>AI models active</span>
          </div>
        </div>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Activity Chart */}
        <div className="lg:col-span-2 bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
          <div className="flex items-center justify-between mb-6">
            <div>
              <h3 className="text-lg font-semibold text-white mb-1">24-Hour Activity</h3>
              <p className="text-sm text-slate-400">Alerts and people detection trends</p>
            </div>
            <div className="flex gap-4 text-xs">
              <div className="flex items-center gap-2">
                <div className="w-3 h-3 bg-blue-500 rounded-full"></div>
                <span className="text-slate-400">Alerts</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="w-3 h-3 bg-purple-500 rounded-full"></div>
                <span className="text-slate-400">People</span>
              </div>
            </div>
          </div>
          <ResponsiveContainer width="100%" height={250}>
            <AreaChart data={activityData}>
              <defs>
                <linearGradient id="dashboard-colorAlerts" x1="0" y1="0" x2="0" y2="1">
                  <stop key="alert-stop-1" offset="5%" stopColor="#3b82f6" stopOpacity={0.3} />
                  <stop key="alert-stop-2" offset="95%" stopColor="#3b82f6" stopOpacity={0} />
                </linearGradient>
                <linearGradient id="dashboard-colorPeople" x1="0" y1="0" x2="0" y2="1">
                  <stop key="people-stop-1" offset="5%" stopColor="#a855f7" stopOpacity={0.3} />
                  <stop key="people-stop-2" offset="95%" stopColor="#a855f7" stopOpacity={0} />
                </linearGradient>
              </defs>
              <XAxis dataKey="time" stroke="#475569" style={{ fontSize: '12px' }} />
              <YAxis stroke="#475569" style={{ fontSize: '12px' }} />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#1e293b',
                  border: '1px solid #334155',
                  borderRadius: '8px',
                }}
              />
              <Area
                type="monotone"
                dataKey="alerts"
                stroke="#3b82f6"
                fillOpacity={1}
                fill="url(#dashboard-colorAlerts)"
                name="Alerts"
              />
              <Area
                type="monotone"
                dataKey="people"
                stroke="#a855f7"
                fillOpacity={1}
                fill="url(#dashboard-colorPeople)"
                name="People"
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>

        {/* Alert Types */}
        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
          <h3 className="text-lg font-semibold text-white mb-1">Alert Distribution</h3>
          <p className="text-sm text-slate-400 mb-6">Last 24 hours</p>
          <ResponsiveContainer width="100%" height={250}>
            <BarChart data={alertsByType} layout="vertical">
              <XAxis type="number" stroke="#475569" style={{ fontSize: '12px' }} />
              <YAxis dataKey="type" type="category" stroke="#475569" style={{ fontSize: '12px' }} width={80} />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#1e293b',
                  border: '1px solid #334155',
                  borderRadius: '8px',
                }}
              />
              <Bar dataKey="count" fill="#3b82f6" radius={[0, 8, 8, 0]} name="Alert Count" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Recent Activity and Camera Status */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Recent Alerts */}
        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
          <div className="flex items-center justify-between mb-6">
            <h3 className="text-lg font-semibold text-white">Recent Alerts</h3>
            <button onClick={() => navigate('/dashboard/alerts')} className="text-sm text-blue-500 hover:text-blue-400">View All</button>
          </div>
          <div className="space-y-3">
            {recentAlerts.map((alert) => (
              <div
                key={alert.id}
                className="flex items-center gap-4 p-4 bg-slate-800/30 rounded-xl hover:bg-slate-800/50 transition-colors"
              >
                <div
                  className={`w-2 h-2 rounded-full ${
                    alert.type === 'Critical'
                      ? 'bg-red-500'
                      : alert.type === 'Warning'
                      ? 'bg-yellow-500'
                      : 'bg-blue-500'
                  }`}
                ></div>
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-white truncate">{alert.location}</p>
                  <p className="text-xs text-slate-400">{alert.camera}</p>
                </div>
                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <Clock className="w-3 h-3" />
                  {alert.time}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Camera Status */}
        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
          <div className="flex items-center justify-between mb-6">
            <h3 className="text-lg font-semibold text-white">Camera Status by DVR</h3>
            <button onClick={() => navigate('/dashboard/cameras')} className="text-sm text-blue-500 hover:text-blue-400">Manage DVRs</button>
          </div>
          <div className="space-y-4">
            {cameraStatus.map((zone) => (
              <div key={zone.zone} className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-sm text-slate-300">{zone.zone}</span>
                  <span className="text-sm text-slate-400">
                    {zone.online}/{zone.total}
                  </span>
                </div>
                <div className="relative h-2 bg-slate-800 rounded-full overflow-hidden">
                  <div
                    className="absolute inset-y-0 left-0 bg-gradient-to-r from-blue-500 to-purple-600 rounded-full"
                    style={{ width: `${(zone.online / zone.total) * 100}%` }}
                  ></div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}