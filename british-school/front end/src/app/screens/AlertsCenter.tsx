import { useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  XCircle,
  Clock,
  MapPin,
  Eye,
  Filter,
  Search,
  Camera,
  User,
  Maximize2,
  X,
  Radio,
} from 'lucide-react';
import { Input } from '../components/ui/input';

type AlertStatus = 'active' | 'resolved' | 'dismissed';
type AlertSeverity = 'critical' | 'warning' | 'info';

interface Alert {
  id: number;
  type: string;
  severity: AlertSeverity;
  status: AlertStatus;
  location: string;
  camera: string;
  time: string;
  description: string;
  detections: number;
}

const initialAlerts: Alert[] = [
  {
    id: 1,
    type: 'Unauthorized Access',
    severity: 'critical',
    status: 'active',
    location: 'Main Gate - Restricted Area',
    camera: 'CAM-01',
    time: '2 min ago',
    description: 'Person detected in restricted zone after hours',
    detections: 1,
  },
  {
    id: 2,
    type: 'Suspicious Behavior',
    severity: 'warning',
    status: 'active',
    location: 'Parking Lot B',
    camera: 'CAM-15',
    time: '5 min ago',
    description: 'Loitering detected for extended period',
    detections: 2,
  },
  {
    id: 3,
    type: 'Crowd Detection',
    severity: 'warning',
    status: 'active',
    location: 'Sports Complex',
    camera: 'CAM-22',
    time: '12 min ago',
    description: 'Unusual crowd gathering detected',
    detections: 15,
  },
  {
    id: 4,
    type: 'Motion Detected',
    severity: 'info',
    status: 'active',
    location: 'Building A Entrance',
    camera: 'CAM-07',
    time: '18 min ago',
    description: 'Motion detected in low-activity zone',
    detections: 1,
  },
  {
    id: 5,
    type: 'Intrusion Alert',
    severity: 'critical',
    status: 'resolved',
    location: 'Perimeter Fence - North',
    camera: 'CAM-28',
    time: '45 min ago',
    description: 'Fence line breach detected',
    detections: 1,
  },
  {
    id: 6,
    type: 'Vehicle Alert',
    severity: 'warning',
    status: 'resolved',
    location: 'Parking Area C',
    camera: 'CAM-18',
    time: '1 hour ago',
    description: 'Unauthorized vehicle detected',
    detections: 1,
  },
  {
    id: 7,
    type: 'Face Recognition',
    severity: 'info',
    status: 'dismissed',
    location: 'Library Entrance',
    camera: 'CAM-12',
    time: '2 hours ago',
    description: 'Unknown individual detected',
    detections: 1,
  },
];

export default function AlertsCenter() {
  const [alerts, setAlerts] = useState<Alert[]>(initialAlerts);
  const [selectedAlert, setSelectedAlert] = useState<Alert | null>(null);
  const [filterStatus, setFilterStatus] = useState<'all' | AlertStatus>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [fullscreenCamera, setFullscreenCamera] = useState<Alert | null>(null);

  const filteredAlerts = alerts.filter((alert) => {
    const matchesStatus = filterStatus === 'all' || alert.status === filterStatus;
    const matchesSearch =
      alert.type.toLowerCase().includes(searchQuery.toLowerCase()) ||
      alert.location.toLowerCase().includes(searchQuery.toLowerCase());
    return matchesStatus && matchesSearch;
  });

  const activeCount = alerts.filter((a) => a.status === 'active').length;
  const criticalCount = alerts.filter((a) => a.severity === 'critical' && a.status === 'active').length;

  const handleResolve = (alertId: number) => {
    setAlerts(alerts.map(alert => 
      alert.id === alertId ? { ...alert, status: 'resolved' as AlertStatus } : alert
    ));
    if (selectedAlert?.id === alertId) {
      setSelectedAlert({ ...selectedAlert, status: 'resolved' });
    }
  };

  const handleDismiss = (alertId: number) => {
    setAlerts(alerts.map(alert => 
      alert.id === alertId ? { ...alert, status: 'dismissed' as AlertStatus } : alert
    ));
    if (selectedAlert?.id === alertId) {
      setSelectedAlert({ ...selectedAlert, status: 'dismissed' });
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-3xl font-bold text-white mb-2">Alerts Center</h1>
          <p className="text-slate-400">Monitor and manage security alerts</p>
        </div>
        <div className="flex items-center gap-3">
          <div className="px-4 py-2 bg-red-500/10 border border-red-500/50 rounded-xl">
            <span className="text-sm text-red-400 font-medium">{criticalCount} Critical</span>
          </div>
          <div className="px-4 py-2 bg-blue-500/10 border border-blue-500/50 rounded-xl">
            <span className="text-sm text-blue-400 font-medium">{activeCount} Active</span>
          </div>
        </div>
      </div>

      {/* Filters and Search */}
      <div className="flex flex-col sm:flex-row gap-4">
        <div className="flex-1 relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
          <Input
            type="text"
            placeholder="Search alerts by type or location..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-10 bg-slate-900/50 border-slate-800/50 text-white placeholder:text-slate-500"
          />
        </div>
        <div className="flex gap-2 bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-xl p-1">
          <button
            onClick={() => setFilterStatus('all')}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-all ${
              filterStatus === 'all'
                ? 'bg-blue-600 text-white'
                : 'text-slate-400 hover:text-white hover:bg-slate-800'
            }`}
          >
            All
          </button>
          <button
            onClick={() => setFilterStatus('active')}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-all ${
              filterStatus === 'active'
                ? 'bg-blue-600 text-white'
                : 'text-slate-400 hover:text-white hover:bg-slate-800'
            }`}
          >
            Active
          </button>
          <button
            onClick={() => setFilterStatus('resolved')}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-all ${
              filterStatus === 'resolved'
                ? 'bg-blue-600 text-white'
                : 'text-slate-400 hover:text-white hover:bg-slate-800'
            }`}
          >
            Resolved
          </button>
        </div>
      </div>

      {/* Alerts Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Alerts List */}
        <div className="space-y-3">
          {filteredAlerts.map((alert) => (
            <div
              key={alert.id}
              onClick={() => setSelectedAlert(alert)}
              className={`bg-slate-900/50 backdrop-blur-xl border rounded-2xl p-5 cursor-pointer transition-all ${
                selectedAlert?.id === alert.id
                  ? 'border-blue-500 ring-2 ring-blue-500/50'
                  : 'border-slate-800/50 hover:border-slate-700'
              }`}
            >
              {/* Alert Header */}
              <div className="flex items-start justify-between mb-3">
                <div className="flex items-start gap-3">
                  <div
                    className={`w-10 h-10 rounded-xl flex items-center justify-center ${
                      alert.severity === 'critical'
                        ? 'bg-red-500/10'
                        : alert.severity === 'warning'
                        ? 'bg-yellow-500/10'
                        : 'bg-blue-500/10'
                    }`}
                  >
                    <AlertTriangle
                      className={`w-5 h-5 ${
                        alert.severity === 'critical'
                          ? 'text-red-500'
                          : alert.severity === 'warning'
                          ? 'text-yellow-500'
                          : 'text-blue-500'
                      }`}
                    />
                  </div>
                  <div>
                    <h3 className="font-semibold text-white mb-1">{alert.type}</h3>
                    <p className="text-xs text-slate-400">{alert.description}</p>
                  </div>
                </div>
                <div
                  className={`px-2 py-1 rounded-lg text-xs font-medium ${
                    alert.status === 'active'
                      ? 'bg-red-500/10 text-red-400'
                      : alert.status === 'resolved'
                      ? 'bg-green-500/10 text-green-400'
                      : 'bg-slate-500/10 text-slate-400'
                  }`}
                >
                  {alert.status}
                </div>
              </div>

              {/* Alert Details */}
              <div className="flex items-center gap-4 text-xs text-slate-400">
                <div className="flex items-center gap-1">
                  <MapPin className="w-3 h-3" />
                  <span>{alert.location}</span>
                </div>
                <div className="flex items-center gap-1">
                  <Camera className="w-3 h-3" />
                  <span>{alert.camera}</span>
                </div>
                <div className="flex items-center gap-1">
                  <Clock className="w-3 h-3" />
                  <span>{alert.time}</span>
                </div>
              </div>

              {/* Detection Count */}
              {alert.detections > 1 && (
                <div className="mt-3 pt-3 border-t border-slate-800/50">
                  <div className="flex items-center gap-2 text-xs text-slate-400">
                    <User className="w-3 h-3" />
                    <span>{alert.detections} detections</span>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>

        {/* Alert Details Panel */}
        <div className="sticky top-6">
          {selectedAlert ? (
            <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl overflow-hidden">
              {/* Camera Feed */}
              <div className="aspect-video bg-gradient-to-br from-slate-800 via-slate-900 to-slate-950 relative group cursor-pointer"
                   onClick={() => setFullscreenCamera(selectedAlert)}>
                <div className="absolute top-3 left-3 flex items-center gap-2 px-2 py-1 bg-red-600/90 backdrop-blur-sm rounded-lg">
                  <div className="w-2 h-2 bg-white rounded-full animate-pulse"></div>
                  <span className="text-xs text-white font-medium">LIVE</span>
                </div>
                <div className="absolute top-3 right-3 px-2 py-1 bg-black/50 backdrop-blur-sm rounded-lg">
                  <span className="text-xs text-white font-mono">{selectedAlert.camera}</span>
                </div>
                {/* Mock detection box */}
                <div className="absolute top-1/3 left-1/3 w-20 h-32 border-2 border-red-500 rounded">
                  <div className="absolute -top-6 left-0 px-2 py-0.5 bg-red-500 text-white text-xs rounded">
                    Alert Zone
                  </div>
                </div>
                {/* Fullscreen button overlay */}
                <div className="absolute inset-0 bg-black/0 group-hover:bg-black/20 transition-colors flex items-center justify-center">
                  <div className="opacity-0 group-hover:opacity-100 transition-opacity">
                    <div className="p-4 bg-black/50 backdrop-blur-sm rounded-full">
                      <Maximize2 className="w-8 h-8 text-white" />
                    </div>
                  </div>
                </div>
              </div>

              {/* Details */}
              <div className="p-6 space-y-6">
                <div>
                  <div className="flex items-start justify-between mb-4">
                    <div>
                      <h2 className="text-xl font-bold text-white mb-2">{selectedAlert.type}</h2>
                      <p className="text-sm text-slate-400">{selectedAlert.description}</p>
                    </div>
                    <div
                      className={`px-3 py-1.5 rounded-xl text-sm font-medium ${
                        selectedAlert.severity === 'critical'
                          ? 'bg-red-500/10 text-red-400 border border-red-500/50'
                          : selectedAlert.severity === 'warning'
                          ? 'bg-yellow-500/10 text-yellow-400 border border-yellow-500/50'
                          : 'bg-blue-500/10 text-blue-400 border border-blue-500/50'
                      }`}
                    >
                      {selectedAlert.severity}
                    </div>
                  </div>

                  <div className="space-y-3">
                    <div className="flex items-center gap-3 p-3 bg-slate-800/30 rounded-xl">
                      <MapPin className="w-5 h-5 text-slate-400" />
                      <div>
                        <p className="text-xs text-slate-500">Location</p>
                        <p className="text-sm text-white">{selectedAlert.location}</p>
                      </div>
                    </div>
                    <div className="flex items-center gap-3 p-3 bg-slate-800/30 rounded-xl">
                      <Camera className="w-5 h-5 text-slate-400" />
                      <div>
                        <p className="text-xs text-slate-500">Camera ID</p>
                        <p className="text-sm text-white">{selectedAlert.camera}</p>
                      </div>
                    </div>
                    <div className="flex items-center gap-3 p-3 bg-slate-800/30 rounded-xl">
                      <Clock className="w-5 h-5 text-slate-400" />
                      <div>
                        <p className="text-xs text-slate-500">Time</p>
                        <p className="text-sm text-white">{selectedAlert.time}</p>
                      </div>
                    </div>
                  </div>
                </div>

                {/* Actions */}
                {selectedAlert.status === 'active' && (
                  <div className="flex gap-3">
                    <button 
                      onClick={() => handleResolve(selectedAlert.id)}
                      className="flex-1 flex items-center justify-center gap-2 px-4 py-3 bg-green-600 hover:bg-green-700 text-white rounded-xl font-medium transition-colors">
                      <CheckCircle2 className="w-5 h-5" />
                      Resolve
                    </button>
                    <button 
                      onClick={() => handleDismiss(selectedAlert.id)}
                      className="flex-1 flex items-center justify-center gap-2 px-4 py-3 bg-slate-700 hover:bg-slate-600 text-white rounded-xl font-medium transition-colors">
                      <XCircle className="w-5 h-5" />
                      Dismiss
                    </button>
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-12 text-center">
              <Eye className="w-12 h-12 text-slate-600 mx-auto mb-4" />
              <p className="text-slate-400">Select an alert to view details</p>
            </div>
          )}
        </div>
      </div>

      {/* Fullscreen Camera View Modal */}
      {fullscreenCamera && (
        <div className="fixed inset-0 z-50 bg-black/95 backdrop-blur-sm flex items-center justify-center p-4">
          <button
            onClick={() => setFullscreenCamera(null)}
            className="absolute top-6 right-6 p-3 bg-slate-800/80 hover:bg-slate-700 rounded-xl text-white transition-colors z-10"
          >
            <X className="w-6 h-6" />
          </button>

          <div className="w-full max-w-7xl">
            {/* Camera Header */}
            <div className="bg-slate-900/80 backdrop-blur-xl border border-slate-800/50 rounded-t-2xl p-4 flex items-center justify-between">
              <div>
                <h2 className="text-2xl font-bold text-white mb-1">{fullscreenCamera.type}</h2>
                <div className="flex items-center gap-4 text-sm text-slate-400">
                  <div className="flex items-center gap-2">
                    <MapPin className="w-4 h-4" />
                    {fullscreenCamera.location}
                  </div>
                  <div className="flex items-center gap-2">
                    <Camera className="w-4 h-4" />
                    {fullscreenCamera.camera}
                  </div>
                  <div className="flex items-center gap-2 px-2 py-1 bg-red-600/20 border border-red-500/50 rounded-lg">
                    <Radio className="w-3 h-3 text-red-500 animate-pulse" />
                    <span className="text-red-400 font-medium">LIVE - ALERT ACTIVE</span>
                  </div>
                </div>
              </div>
            </div>

            {/* Video Feed */}
            <div className="relative bg-slate-900 border-x border-slate-800/50 aspect-video overflow-hidden">
              <div className="absolute inset-0 bg-gradient-to-br from-slate-800 via-slate-900 to-slate-950">
                {/* Mock detection box */}
                <div className="absolute top-1/3 left-1/3 w-32 h-48 border-2 border-red-500 rounded">
                  <div className="absolute -top-8 left-0 px-2 py-1 bg-red-500 text-white text-sm rounded">
                    Alert Zone • {fullscreenCamera.severity}
                  </div>
                </div>

                {/* Timestamp */}
                <div className="absolute bottom-4 left-4 px-3 py-2 bg-black/70 backdrop-blur-sm rounded-lg text-sm text-white font-mono">
                  {new Date().toLocaleString()}
                </div>
              </div>
            </div>

            {/* Controls */}
            <div className="bg-slate-900/80 backdrop-blur-xl border border-slate-800/50 rounded-b-2xl p-4 flex items-center justify-between">
              <div className="flex items-center gap-3">
                {fullscreenCamera.status === 'active' && (
                  <>
                    <button 
                      onClick={() => {
                        handleResolve(fullscreenCamera.id);
                        setFullscreenCamera(null);
                      }}
                      className="px-6 py-3 bg-green-600 hover:bg-green-700 text-white rounded-xl font-medium transition-colors flex items-center gap-2">
                      <CheckCircle2 className="w-5 h-5" />
                      Resolve Alert
                    </button>
                    <button 
                      onClick={() => {
                        handleDismiss(fullscreenCamera.id);
                        setFullscreenCamera(null);
                      }}
                      className="px-6 py-3 bg-slate-700 hover:bg-slate-600 text-white rounded-xl font-medium transition-colors flex items-center gap-2">
                      <XCircle className="w-5 h-5" />
                      Dismiss Alert
                    </button>
                  </>
                )}
              </div>

              <div className="text-sm text-slate-400">
                Press ESC to exit fullscreen
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}