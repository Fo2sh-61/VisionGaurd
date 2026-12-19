import { useState } from 'react';
import {
  Maximize2,
  Volume2,
  VolumeX,
  Radio,
  RotateCw,
  Grid3x3,
  Grid2x2,
  Rows3,
  MapPin,
  Wifi,
  WifiOff,
  X,
  ZoomIn,
  ZoomOut,
  Download,
  Camera as CameraIcon,
} from 'lucide-react';

// Mock camera data
const cameras = [
  { id: 1, name: 'Main Gate', location: 'Entrance', status: 'online', activity: 'high', dvr: 'DVR-01' },
  { id: 2, name: 'Parking Lot A', location: 'Zone A', status: 'online', activity: 'medium', dvr: 'DVR-01' },
  { id: 3, name: 'Building A Entrance', location: 'Academic', status: 'online', activity: 'low', dvr: 'DVR-02' },
  { id: 4, name: 'Sports Complex', location: 'Recreation', status: 'online', activity: 'medium', dvr: 'DVR-06' },
  { id: 5, name: 'Library Hall', location: 'Academic', status: 'online', activity: 'low', dvr: 'DVR-03' },
  { id: 6, name: 'Cafeteria', location: 'Dining', status: 'online', activity: 'high', dvr: 'DVR-05' },
  { id: 7, name: 'Parking Lot B', location: 'Zone B', status: 'offline', activity: 'none', dvr: 'DVR-04' },
  { id: 8, name: 'Perimeter North', location: 'Security', status: 'online', activity: 'low', dvr: 'DVR-10' },
  { id: 9, name: 'Admin Building', location: 'Administration', status: 'online', activity: 'medium', dvr: 'DVR-09' },
];

type GridLayout = '2x2' | '3x3' | '4x4';

export default function LiveMonitoring() {
  const [gridLayout, setGridLayout] = useState<GridLayout>('3x3');
  const [selectedCamera, setSelectedCamera] = useState<number | null>(null);
  const [fullscreenCamera, setFullscreenCamera] = useState<any | null>(null);

  const gridCols = {
    '2x2': 'grid-cols-2',
    '3x3': 'grid-cols-2 lg:grid-cols-3',
    '4x4': 'grid-cols-2 lg:grid-cols-4',
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-white mb-2">Live Monitoring</h1>
          <p className="text-slate-400">Real-time camera feeds across campus</p>
        </div>

        {/* Grid Controls */}
        <div className="flex items-center gap-2 bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-xl p-1">
          <button
            onClick={() => setGridLayout('2x2')}
            className={`p-2 rounded-lg transition-all ${
              gridLayout === '2x2'
                ? 'bg-blue-600 text-white'
                : 'text-slate-400 hover:text-white hover:bg-slate-800'
            }`}
          >
            <Grid2x2 className="w-5 h-5" />
          </button>
          <button
            onClick={() => setGridLayout('3x3')}
            className={`p-2 rounded-lg transition-all ${
              gridLayout === '3x3'
                ? 'bg-blue-600 text-white'
                : 'text-slate-400 hover:text-white hover:bg-slate-800'
            }`}
          >
            <Grid3x3 className="w-5 h-5" />
          </button>
          <button
            onClick={() => setGridLayout('4x4')}
            className={`p-2 rounded-lg transition-all ${
              gridLayout === '4x4'
                ? 'bg-blue-600 text-white'
                : 'text-slate-400 hover:text-white hover:bg-slate-800'
            }`}
          >
            <Rows3 className="w-5 h-5" />
          </button>
        </div>
      </div>

      {/* Camera Grid */}
      <div className={`grid ${gridCols[gridLayout]} gap-4`}>
        {cameras.map((camera) => (
          <CameraFeed
            key={camera.id}
            camera={camera}
            isSelected={selectedCamera === camera.id}
            onClick={() => setSelectedCamera(camera.id)}
            onFullscreen={(cam) => setFullscreenCamera(cam)}
          />
        ))}
      </div>

      {/* Fullscreen Modal */}
      {fullscreenCamera && (
        <FullscreenCameraView
          camera={fullscreenCamera}
          onClose={() => setFullscreenCamera(null)}
        />
      )}
    </div>
  );
}

function FullscreenCameraView({ camera, onClose }: { camera: any; onClose: () => void }) {
  const [isMuted, setIsMuted] = useState(true);
  const [zoom, setZoom] = useState(1);

  return (
    <div className="fixed inset-0 z-50 bg-black/95 backdrop-blur-sm flex items-center justify-center p-4">
      {/* Close Button */}
      <button
        onClick={onClose}
        className="absolute top-6 right-6 p-3 bg-slate-800/80 hover:bg-slate-700 rounded-xl text-white transition-colors z-10"
      >
        <X className="w-6 h-6" />
      </button>

      <div className="w-full max-w-7xl">
        {/* Camera Header */}
        <div className="bg-slate-900/80 backdrop-blur-xl border border-slate-800/50 rounded-t-2xl p-4 flex items-center justify-between">
          <div>
            <h2 className="text-2xl font-bold text-white mb-1">{camera.name}</h2>
            <div className="flex items-center gap-4 text-sm text-slate-400">
              <div className="flex items-center gap-2">
                <MapPin className="w-4 h-4" />
                {camera.location}
              </div>
              <div className="flex items-center gap-2">
                <CameraIcon className="w-4 h-4" />
                {camera.dvr}
              </div>
              {camera.status === 'online' && (
                <div className="flex items-center gap-2 px-2 py-1 bg-red-600/20 border border-red-500/50 rounded-lg">
                  <Radio className="w-3 h-3 text-red-500 animate-pulse" />
                  <span className="text-red-400 font-medium">LIVE</span>
                </div>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setZoom(Math.max(1, zoom - 0.25))}
              className="p-2 bg-slate-800 hover:bg-slate-700 rounded-lg text-white transition-colors"
              disabled={zoom <= 1}
            >
              <ZoomOut className="w-5 h-5" />
            </button>
            <span className="px-3 py-1 bg-slate-800 rounded-lg text-white font-mono text-sm">
              {zoom}x
            </span>
            <button
              onClick={() => setZoom(Math.min(4, zoom + 0.25))}
              className="p-2 bg-slate-800 hover:bg-slate-700 rounded-lg text-white transition-colors"
              disabled={zoom >= 4}
            >
              <ZoomIn className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Video Feed */}
        <div className="relative bg-slate-900 border-x border-slate-800/50 aspect-video overflow-hidden">
          <div 
            className="absolute inset-0 bg-gradient-to-br from-slate-800 via-slate-900 to-slate-950 transition-transform"
            style={{ transform: `scale(${zoom})` }}
          >
            {/* Mock detection boxes */}
            {camera.status === 'online' && camera.activity !== 'none' && (
              <>
                <div className="absolute top-1/3 left-1/4 w-24 h-36 border-2 border-blue-500 rounded">
                  <div className="absolute -top-8 left-0 px-2 py-1 bg-blue-500 text-white text-sm rounded">
                    Person • 98%
                  </div>
                </div>
                {camera.activity === 'high' && (
                  <div className="absolute top-1/2 right-1/3 w-24 h-36 border-2 border-purple-500 rounded">
                    <div className="absolute -top-8 left-0 px-2 py-1 bg-purple-500 text-white text-sm rounded">
                      Person • 95%
                    </div>
                  </div>
                )}
              </>
            )}

            {/* Timestamp */}
            <div className="absolute bottom-4 left-4 px-3 py-2 bg-black/70 backdrop-blur-sm rounded-lg text-sm text-white font-mono">
              {new Date().toLocaleString()}
            </div>

            {/* Activity Indicator */}
            {camera.status === 'online' && (
              <div className="absolute top-4 right-4">
                <div
                  className={`px-3 py-2 backdrop-blur-sm rounded-lg ${
                    camera.activity === 'high'
                      ? 'bg-red-500/20 border border-red-500/50'
                      : camera.activity === 'medium'
                      ? 'bg-yellow-500/20 border border-yellow-500/50'
                      : 'bg-green-500/20 border border-green-500/50'
                  }`}
                >
                  <span
                    className={`text-sm font-medium ${
                      camera.activity === 'high'
                        ? 'text-red-400'
                        : camera.activity === 'medium'
                        ? 'text-yellow-400'
                        : 'text-green-400'
                    }`}
                  >
                    {camera.activity === 'high' ? 'High Activity' : camera.activity === 'medium' ? 'Medium Activity' : 'Normal'}
                  </span>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Controls */}
        <div className="bg-slate-900/80 backdrop-blur-xl border border-slate-800/50 rounded-b-2xl p-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setIsMuted(!isMuted)}
              className="p-3 bg-slate-800 hover:bg-slate-700 rounded-xl text-white transition-colors"
            >
              {isMuted ? <VolumeX className="w-5 h-5" /> : <Volume2 className="w-5 h-5" />}
            </button>
            <button className="p-3 bg-slate-800 hover:bg-slate-700 rounded-xl text-white transition-colors">
              <RotateCw className="w-5 h-5" />
            </button>
            <button className="p-3 bg-slate-800 hover:bg-slate-700 rounded-xl text-white transition-colors">
              <Download className="w-5 h-5" />
            </button>
          </div>

          <div className="text-sm text-slate-400">
            Press ESC to exit fullscreen
          </div>
        </div>
      </div>
    </div>
  );
}

function CameraFeed({
  camera,
  isSelected,
  onClick,
  onFullscreen,
}: {
  camera: any;
  isSelected: boolean;
  onClick: () => void;
  onFullscreen: (camera: any) => void;
}) {
  const [isMuted, setIsMuted] = useState(true);

  return (
    <div
      onDoubleClick={() => onFullscreen(camera)}
      onClick={onClick}
      className={`relative bg-slate-900/50 backdrop-blur-xl border rounded-2xl overflow-hidden shadow-xl cursor-pointer transition-all ${
        isSelected
          ? 'border-blue-500 ring-2 ring-blue-500/50'
          : 'border-slate-800/50 hover:border-slate-700'
      }`}
    >
      {/* Video Feed - Mock with gradient */}
      <div className="aspect-video bg-gradient-to-br from-slate-800 via-slate-900 to-slate-950 relative">
        {/* Live Indicator */}
        {camera.status === 'online' ? (
          <div className="absolute top-3 left-3 flex items-center gap-2 px-2 py-1 bg-red-600/90 backdrop-blur-sm rounded-lg">
            <Radio className="w-3 h-3 text-white animate-pulse" />
            <span className="text-xs text-white font-medium">LIVE</span>
          </div>
        ) : (
          <div className="absolute top-3 left-3 flex items-center gap-2 px-2 py-1 bg-slate-800/90 backdrop-blur-sm rounded-lg">
            <WifiOff className="w-3 h-3 text-slate-400" />
            <span className="text-xs text-slate-400 font-medium">OFFLINE</span>
          </div>
        )}

        {/* Activity Indicator */}
        {camera.status === 'online' && (
          <div className="absolute top-3 right-3">
            <div
              className={`px-2 py-1 backdrop-blur-sm rounded-lg ${
                camera.activity === 'high'
                  ? 'bg-red-500/20 border border-red-500/50'
                  : camera.activity === 'medium'
                  ? 'bg-yellow-500/20 border border-yellow-500/50'
                  : 'bg-green-500/20 border border-green-500/50'
              }`}
            >
              <span
                className={`text-xs font-medium ${
                  camera.activity === 'high'
                    ? 'text-red-400'
                    : camera.activity === 'medium'
                    ? 'text-yellow-400'
                    : 'text-green-400'
                }`}
              >
                {camera.activity === 'high' ? 'High Activity' : camera.activity === 'medium' ? 'Medium' : 'Normal'}
              </span>
            </div>
          </div>
        )}

        {/* Mock detection boxes */}
        {camera.status === 'online' && camera.activity !== 'none' && (
          <>
            <div className="absolute top-1/3 left-1/4 w-16 h-24 border-2 border-blue-500 rounded">
              <div className="absolute -top-6 left-0 px-1 py-0.5 bg-blue-500 text-white text-xs rounded">
                Person
              </div>
            </div>
            {camera.activity === 'high' && (
              <div className="absolute top-1/2 right-1/3 w-16 h-24 border-2 border-purple-500 rounded">
                <div className="absolute -top-6 left-0 px-1 py-0.5 bg-purple-500 text-white text-xs rounded">
                  Person
                </div>
              </div>
            )}
          </>
        )}

        {/* Timestamp */}
        <div className="absolute bottom-3 left-3 px-2 py-1 bg-black/50 backdrop-blur-sm rounded text-xs text-white font-mono">
          {new Date().toLocaleTimeString()}
        </div>

        {/* Controls Overlay */}
        <div className="absolute bottom-3 right-3 flex items-center gap-2 opacity-0 hover:opacity-100 transition-opacity">
          <button
            onClick={(e) => {
              e.stopPropagation();
              setIsMuted(!isMuted);
            }}
            className="p-1.5 bg-black/50 backdrop-blur-sm rounded-lg hover:bg-black/70 transition-colors"
          >
            {isMuted ? (
              <VolumeX className="w-4 h-4 text-white" />
            ) : (
              <Volume2 className="w-4 h-4 text-white" />
            )}
          </button>
          <button
            onClick={(e) => e.stopPropagation()}
            className="p-1.5 bg-black/50 backdrop-blur-sm rounded-lg hover:bg-black/70 transition-colors"
          >
            <RotateCw className="w-4 h-4 text-white" />
          </button>
          <button
            onClick={(e) => {
              e.stopPropagation();
              onFullscreen(camera);
            }}
            className="p-1.5 bg-black/50 backdrop-blur-sm rounded-lg hover:bg-black/70 transition-colors"
          >
            <Maximize2 className="w-4 h-4 text-white" />
          </button>
        </div>
      </div>

      {/* Camera Info */}
      <div className="p-4 border-t border-slate-800/50">
        <div className="flex items-start justify-between">
          <div className="flex-1 min-w-0">
            <h3 className="text-sm font-semibold text-white mb-1 truncate">{camera.name}</h3>
            <div className="flex items-center gap-2 text-xs text-slate-400">
              <MapPin className="w-3 h-3" />
              <span>{camera.location}</span>
            </div>
          </div>
          {camera.status === 'online' ? (
            <Wifi className="w-4 h-4 text-green-500 flex-shrink-0" />
          ) : (
            <WifiOff className="w-4 h-4 text-red-500 flex-shrink-0" />
          )}
        </div>
      </div>
    </div>
  );
}