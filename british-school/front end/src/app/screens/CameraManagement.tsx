import { useState } from 'react';
import { useNavigate } from 'react-router';
import {
  HardDrive,
  Camera,
  Wifi,
  WifiOff,
  Settings,
  Plus,
  Search,
  MoreVertical,
  Activity,
  AlertCircle,
  CheckCircle,
  Database,
  Video,
  MapPin,
  Power,
  RefreshCw,
  Trash2,
  X,
} from 'lucide-react';

// Mock DVR data - 13 DVRs as per requirements
const dvrData = [
  {
    id: 'DVR-01',
    name: 'Main Gate & Entrance',
    ip: '<private-ip>',
    status: 'online',
    cameras: 16,
    activeCameras: 16,
    storage: 78,
    maxStorage: 2000,
    location: 'Security Room A',
    uptime: '45 days',
  },
  {
    id: 'DVR-02',
    name: 'Academic Buildings',
    ip: '<private-ip>',
    status: 'online',
    cameras: 16,
    activeCameras: 16,
    storage: 65,
    maxStorage: 2000,
    location: 'Security Room A',
    uptime: '45 days',
  },
  {
    id: 'DVR-03',
    name: 'Library & Study Areas',
    ip: '<private-ip>',
    status: 'online',
    cameras: 16,
    activeCameras: 16,
    storage: 72,
    maxStorage: 2000,
    location: 'Security Room B',
    uptime: '30 days',
  },
  {
    id: 'DVR-04',
    name: 'Parking Lots',
    ip: '<private-ip>',
    status: 'online',
    cameras: 16,
    activeCameras: 15,
    storage: 82,
    maxStorage: 2000,
    location: 'Security Room B',
    uptime: '45 days',
  },
  {
    id: 'DVR-05',
    name: 'Cafeteria & Recreation',
    ip: '<private-ip>',
    status: 'online',
    cameras: 16,
    activeCameras: 16,
    storage: 68,
    maxStorage: 2000,
    location: 'Security Room C',
    uptime: '20 days',
  },
  {
    id: 'DVR-06',
    name: 'Sports Complex',
    ip: '<private-ip>',
    status: 'online',
    cameras: 16,
    activeCameras: 16,
    storage: 55,
    maxStorage: 2000,
    location: 'Security Room C',
    uptime: '45 days',
  },
  {
    id: 'DVR-07',
    name: 'Dormitories A-D',
    ip: '<private-ip>',
    status: 'online',
    cameras: 16,
    activeCameras: 16,
    storage: 88,
    maxStorage: 2000,
    location: 'Security Room D',
    uptime: '35 days',
  },
  {
    id: 'DVR-08',
    name: 'Dormitories E-H',
    ip: '<private-ip>',
    status: 'online',
    cameras: 16,
    activeCameras: 16,
    storage: 91,
    maxStorage: 2000,
    location: 'Security Room D',
    uptime: '35 days',
  },
  {
    id: 'DVR-09',
    name: 'Administration Building',
    ip: '<private-ip>',
    status: 'online',
    cameras: 12,
    activeCameras: 12,
    storage: 45,
    maxStorage: 2000,
    location: 'Admin Office',
    uptime: '60 days',
  },
  {
    id: 'DVR-10',
    name: 'Perimeter North',
    ip: '<private-ip>',
    status: 'online',
    cameras: 16,
    activeCameras: 16,
    storage: 75,
    maxStorage: 2000,
    location: 'Security Room E',
    uptime: '25 days',
  },
  {
    id: 'DVR-11',
    name: 'Perimeter South',
    ip: '<private-ip>',
    status: 'online',
    cameras: 16,
    activeCameras: 16,
    storage: 70,
    maxStorage: 2000,
    location: 'Security Room E',
    uptime: '25 days',
  },
  {
    id: 'DVR-12',
    name: 'Labs & Workshops',
    ip: '<private-ip>',
    status: 'online',
    cameras: 14,
    activeCameras: 14,
    storage: 62,
    maxStorage: 2000,
    location: 'Security Room F',
    uptime: '18 days',
  },
  {
    id: 'DVR-13',
    name: 'Emergency Exits & Stairwells',
    ip: '<private-ip>',
    status: 'online',
    cameras: 14,
    activeCameras: 14,
    storage: 58,
    maxStorage: 2000,
    location: 'Security Room F',
    uptime: '40 days',
  },
];

export default function CameraManagement() {
  const navigate = useNavigate();
  const [selectedDvr, setSelectedDvr] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [showAddModal, setShowAddModal] = useState(false);
  const [menuOpenId, setMenuOpenId] = useState<string | null>(null);
  const [settingsDvrId, setSettingsDvrId] = useState<string | null>(null);

  const totalCameras = dvrData.reduce((acc, dvr) => acc + dvr.cameras, 0);
  const totalActiveCameras = dvrData.reduce((acc, dvr) => acc + dvr.activeCameras, 0);
  const onlineDvrs = dvrData.filter((dvr) => dvr.status === 'online').length;
  const avgStorage = Math.round(dvrData.reduce((acc, dvr) => acc + dvr.storage, 0) / dvrData.length);

  const filteredDvrs = dvrData.filter(
    (dvr) =>
      dvr.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      dvr.id.toLowerCase().includes(searchQuery.toLowerCase()) ||
      dvr.ip.includes(searchQuery)
  );

  const getStorageColor = (percentage: number) => {
    if (percentage >= 90) return 'text-red-500 bg-red-500/10';
    if (percentage >= 70) return 'text-yellow-500 bg-yellow-500/10';
    return 'text-green-500 bg-green-500/10';
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-white mb-2">DVR Management</h1>
          <p className="text-slate-400">Monitor and configure 13 DVR units and {totalCameras} coaxial cameras</p>
        </div>
        <button 
          onClick={() => setShowAddModal(true)}
          className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-xl flex items-center gap-2 transition-colors">
          <Plus className="w-5 h-5" />
          Add DVR
        </button>
      </div>

      {/* System Overview Stats */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
          <div className="flex items-start justify-between mb-4">
            <div className="w-12 h-12 bg-blue-500/10 rounded-xl flex items-center justify-center">
              <HardDrive className="w-6 h-6 text-blue-500" />
            </div>
            <div className="px-2 py-1 bg-green-500/10 rounded-lg">
              <span className="text-xs text-green-500 font-medium">{onlineDvrs}/13</span>
            </div>
          </div>
          <h3 className="text-3xl font-bold text-white mb-1">{onlineDvrs}</h3>
          <p className="text-slate-400 text-sm">Active DVR Units</p>
        </div>

        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
          <div className="flex items-start justify-between mb-4">
            <div className="w-12 h-12 bg-purple-500/10 rounded-xl flex items-center justify-center">
              <Camera className="w-6 h-6 text-purple-500" />
            </div>
            <div className="px-2 py-1 bg-green-500/10 rounded-lg">
              <span className="text-xs text-green-500 font-medium">{totalActiveCameras}/{totalCameras}</span>
            </div>
          </div>
          <h3 className="text-3xl font-bold text-white mb-1">{totalActiveCameras}</h3>
          <p className="text-slate-400 text-sm">Active Cameras</p>
        </div>

        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
          <div className="flex items-start justify-between mb-4">
            <div className="w-12 h-12 bg-green-500/10 rounded-xl flex items-center justify-center">
              <Database className="w-6 h-6 text-green-500" />
            </div>
            <div className={`px-2 py-1 rounded-lg ${getStorageColor(avgStorage)}`}>
              <span className="text-xs font-medium">{avgStorage}%</span>
            </div>
          </div>
          <h3 className="text-3xl font-bold text-white mb-1">{avgStorage}%</h3>
          <p className="text-slate-400 text-sm">Avg Storage Used</p>
        </div>

        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
          <div className="flex items-start justify-between mb-4">
            <div className="w-12 h-12 bg-red-500/10 rounded-xl flex items-center justify-center">
              <AlertCircle className="w-6 h-6 text-red-500" />
            </div>
            <div className="px-2 py-1 bg-green-500/10 rounded-lg">
              <span className="text-xs text-green-500 font-medium">Good</span>
            </div>
          </div>
          <h3 className="text-3xl font-bold text-white mb-1">{totalCameras - totalActiveCameras}</h3>
          <p className="text-slate-400 text-sm">Offline Cameras</p>
        </div>
      </div>

      {/* Search Bar */}
      <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-4 shadow-xl">
        <div className="relative">
          <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-500" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search DVR by name, ID, or IP address..."
            className="w-full pl-12 pr-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white placeholder-slate-500 focus:outline-none focus:border-blue-500 transition-colors"
          />
        </div>
      </div>

      {/* DVR Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {filteredDvrs.map((dvr) => {
          const storagePercentage = (dvr.storage / dvr.maxStorage) * 100;
          const cameraUtilization = (dvr.activeCameras / 16) * 100;

          return (
            <div
              key={dvr.id}
              className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl hover:border-blue-500/50 transition-all"
            >
              {/* DVR Header */}
              <div className="flex items-start justify-between mb-4">
                <div className="flex items-start gap-4">
                  <div className="w-14 h-14 bg-gradient-to-br from-blue-500 to-purple-600 rounded-xl flex items-center justify-center flex-shrink-0 shadow-lg shadow-blue-500/20">
                    <HardDrive className="w-7 h-7 text-white" />
                  </div>
                  <div>
                    <h3 className="text-lg font-semibold text-white mb-1">{dvr.name}</h3>
                    <div className="flex items-center gap-3 text-xs text-slate-400">
                      <span className="font-mono">{dvr.id}</span>
                      <span>•</span>
                      <span className="font-mono">{dvr.ip}</span>
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <div className="flex items-center gap-2 px-3 py-1.5 bg-green-500/10 rounded-lg">
                    <div className="w-2 h-2 bg-green-500 rounded-full animate-pulse"></div>
                    <span className="text-xs font-medium text-green-500">Online</span>
                  </div>
                  <div className="relative">
                    <button 
                      onClick={() => setMenuOpenId(menuOpenId === dvr.id ? null : dvr.id)}
                      className="p-2 text-slate-400 hover:text-white hover:bg-slate-800/50 rounded-lg transition-colors"
                    >
                      <MoreVertical className="w-5 h-5" />
                    </button>
                    
                    {menuOpenId === dvr.id && (
                      <div className="absolute right-0 mt-2 w-48 bg-slate-900 border border-slate-700 rounded-xl shadow-2xl z-50 overflow-hidden">
                        <div className="p-1">
                          <button className="w-full flex items-center gap-3 px-3 py-2 text-sm text-slate-300 hover:text-white hover:bg-slate-800 rounded-lg transition-colors">
                            <RefreshCw className="w-4 h-4" />
                            Restart DVR
                          </button>
                          <button className="w-full flex items-center gap-3 px-3 py-2 text-sm text-slate-300 hover:text-white hover:bg-slate-800 rounded-lg transition-colors">
                            <Activity className="w-4 h-4" />
                            Diagnostic Test
                          </button>
                          <div className="h-px bg-slate-800 my-1"></div>
                          <button className="w-full flex items-center gap-3 px-3 py-2 text-sm text-red-400 hover:text-red-300 hover:bg-red-500/10 rounded-lg transition-colors">
                            <Trash2 className="w-4 h-4" />
                            Remove Device
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </div>

              {/* DVR Stats */}
              <div className="grid grid-cols-2 gap-4 mb-4">
                <div className="bg-slate-800/30 rounded-xl p-4">
                  <div className="flex items-center gap-2 mb-2">
                    <Camera className="w-4 h-4 text-purple-500" />
                    <span className="text-xs text-slate-400">Cameras</span>
                  </div>
                  <div className="flex items-baseline gap-2">
                    <span className="text-2xl font-bold text-white">{dvr.activeCameras}</span>
                    <span className="text-sm text-slate-400">/ {dvr.cameras}</span>
                  </div>
                  <div className="mt-2 h-1.5 bg-slate-700 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-gradient-to-r from-purple-500 to-blue-500 rounded-full"
                      style={{ width: `${cameraUtilization}%` }}
                    ></div>
                  </div>
                </div>

                <div className="bg-slate-800/30 rounded-xl p-4">
                  <div className="flex items-center gap-2 mb-2">
                    <Database className="w-4 h-4 text-blue-500" />
                    <span className="text-xs text-slate-400">Storage</span>
                  </div>
                  <div className="flex items-baseline gap-2">
                    <span className="text-2xl font-bold text-white">{dvr.storage}%</span>
                    <span className="text-sm text-slate-400">{dvr.maxStorage}GB</span>
                  </div>
                  <div className="mt-2 h-1.5 bg-slate-700 rounded-full overflow-hidden">
                    <div
                      className={`h-full rounded-full ${
                        dvr.storage >= 90
                          ? 'bg-red-500'
                          : dvr.storage >= 70
                          ? 'bg-yellow-500'
                          : 'bg-green-500'
                      }`}
                      style={{ width: `${dvr.storage}%` }}
                    ></div>
                  </div>
                </div>
              </div>

              {/* Additional Info */}
              <div className="flex items-center justify-between pt-4 border-t border-slate-800/50">
                <div className="flex items-center gap-4 text-xs text-slate-400">
                  <div className="flex items-center gap-1">
                    <MapPin className="w-3 h-3" />
                    {dvr.location}
                  </div>
                  <div className="flex items-center gap-1">
                    <Activity className="w-3 h-3" />
                    Uptime: {dvr.uptime}
                  </div>
                </div>

                <div className="flex gap-2">
                  <button 
                    onClick={() => navigate('/dashboard/monitoring')}
                    title="Live Stream"
                    className="p-2 text-slate-400 hover:text-white hover:bg-slate-800/50 rounded-lg transition-colors"
                  >
                    <Video className="w-4 h-4" />
                  </button>
                  <button 
                    onClick={() => setSettingsDvrId(dvr.id)}
                    title="DVR Settings"
                    className="p-2 text-slate-400 hover:text-white hover:bg-slate-800/50 rounded-lg transition-colors"
                  >
                    <Settings className="w-4 h-4" />
                  </button>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Connection Info */}
      <div className="bg-gradient-to-r from-blue-900/20 to-purple-900/20 backdrop-blur-xl border border-blue-800/50 rounded-2xl p-6 shadow-xl">
        <div className="flex items-start gap-4">
          <div className="w-12 h-12 bg-blue-500/10 rounded-xl flex items-center justify-center flex-shrink-0">
            <AlertCircle className="w-6 h-6 text-blue-500" />
          </div>
          <div className="flex-1">
            <h3 className="text-lg font-semibold text-white mb-2">Coaxial CCTV Camera Setup</h3>
            <p className="text-slate-300 text-sm mb-3">
              All cameras are connected via coaxial cable to their respective DVR units. Each DVR supports up to 16 cameras with continuous recording and motion detection capabilities.
            </p>
            <div className="flex gap-4 text-xs text-slate-400">
              <div className="flex items-center gap-2">
                <CheckCircle className="w-4 h-4 text-green-500" />
                <span>1080p Resolution</span>
              </div>
              <div className="flex items-center gap-2">
                <CheckCircle className="w-4 h-4 text-green-500" />
                <span>24/7 Recording</span>
              </div>
              <div className="flex items-center gap-2">
                <CheckCircle className="w-4 h-4 text-green-500" />
                <span>Motion Detection</span>
              </div>
              <div className="flex items-center gap-2">
                <CheckCircle className="w-4 h-4 text-green-500" />
                <span>Night Vision (IR)</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Add DVR Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl w-full max-w-lg overflow-hidden">
            <div className="p-6 border-b border-slate-800 flex items-center justify-between">
              <div>
                <h3 className="text-xl font-bold text-white">Add New DVR</h3>
                <p className="text-sm text-slate-400 mt-1">Configure connection details for the new unit</p>
              </div>
              <button
                onClick={() => setShowAddModal(false)}
                className="p-2 hover:bg-slate-800 rounded-lg transition-colors"
              >
                <X className="w-5 h-5 text-slate-400" />
              </button>
            </div>
            
            <div className="p-6 space-y-4">
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Device Name</label>
                <input type="text" placeholder="e.g. West Wing DVR" className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white placeholder-slate-500 focus:outline-none focus:border-blue-500" />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">IP Address</label>
                <input type="text" placeholder="192.168.1.x" className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white placeholder-slate-500 focus:outline-none focus:border-blue-500" />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">Port</label>
                  <input type="text" placeholder="8000" className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white placeholder-slate-500 focus:outline-none focus:border-blue-500" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">Channels</label>
                  <select defaultValue="16" className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white focus:outline-none focus:border-blue-500">
                    <option value="4">4 Channels</option>
                    <option value="8">8 Channels</option>
                    <option value="16">16 Channels</option>
                    <option value="32">32 Channels</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Location</label>
                <input type="text" placeholder="e.g. Security Room B" className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white placeholder-slate-500 focus:outline-none focus:border-blue-500" />
              </div>
              <div className="grid grid-cols-2 gap-4 pt-2">
                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">Username</label>
                  <input type="text" placeholder="admin" className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white placeholder-slate-500 focus:outline-none focus:border-blue-500" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">Password</label>
                  <input type="password" placeholder="••••••••" className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white placeholder-slate-500 focus:outline-none focus:border-blue-500" />
                </div>
              </div>
            </div>

            <div className="p-6 border-t border-slate-800 flex gap-3">
              <button
                onClick={() => setShowAddModal(false)}
                className="flex-1 px-4 py-3 bg-slate-800 hover:bg-slate-700 text-white rounded-xl font-medium transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={() => {
                  alert('DVR Added Successfully!');
                  setShowAddModal(false);
                }}
                className="flex-1 px-4 py-3 bg-blue-600 hover:bg-blue-700 text-white rounded-xl font-medium transition-colors flex items-center justify-center gap-2"
              >
                <Plus className="w-5 h-5" />
                Connect DVR
              </button>
            </div>
          </div>
        </div>
      )}
      {/* DVR Settings Modal */}
      {settingsDvrId && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl w-full max-w-lg overflow-hidden">
            <div className="p-6 border-b border-slate-800 flex items-center justify-between">
              <div>
                <h3 className="text-xl font-bold text-white">DVR Settings</h3>
                <p className="text-sm text-slate-400 mt-1">Configure {dvrData.find(d => d.id === settingsDvrId)?.name}</p>
              </div>
              <button
                onClick={() => setSettingsDvrId(null)}
                className="p-2 hover:bg-slate-800 rounded-lg transition-colors"
              >
                <X className="w-5 h-5 text-slate-400" />
              </button>
            </div>
            
            <div className="p-6 space-y-4">
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Device Name</label>
                <input type="text" defaultValue={dvrData.find(d => d.id === settingsDvrId)?.name} className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white placeholder-slate-500 focus:outline-none focus:border-blue-500" />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">IP Address</label>
                <input type="text" defaultValue={dvrData.find(d => d.id === settingsDvrId)?.ip} className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white placeholder-slate-500 focus:outline-none focus:border-blue-500" />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">Port</label>
                  <input type="text" defaultValue="8000" className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white placeholder-slate-500 focus:outline-none focus:border-blue-500" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-slate-300 mb-2">Recording Mode</label>
                  <select defaultValue="continuous" className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white focus:outline-none focus:border-blue-500">
                    <option value="continuous">Continuous (24/7)</option>
                    <option value="motion">Motion Only</option>
                    <option value="schedule">Scheduled</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Location</label>
                <input type="text" defaultValue={dvrData.find(d => d.id === settingsDvrId)?.location} className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white placeholder-slate-500 focus:outline-none focus:border-blue-500" />
              </div>
              <div className="pt-2">
                <label className="flex items-center gap-3">
                  <input type="checkbox" defaultChecked className="w-5 h-5 rounded border-slate-700 bg-slate-800/50 text-blue-600 focus:ring-blue-500" />
                  <span className="text-sm font-medium text-slate-300">Enable Cloud Backup</span>
                </label>
              </div>
            </div>

            <div className="p-6 border-t border-slate-800 flex gap-3">
              <button
                onClick={() => setSettingsDvrId(null)}
                className="flex-1 px-4 py-3 bg-slate-800 hover:bg-slate-700 text-white rounded-xl font-medium transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={() => {
                  alert('Settings saved successfully!');
                  setSettingsDvrId(null);
                }}
                className="flex-1 px-4 py-3 bg-blue-600 hover:bg-blue-700 text-white rounded-xl font-medium transition-colors flex items-center justify-center gap-2"
              >
                Save Changes
              </button>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}
