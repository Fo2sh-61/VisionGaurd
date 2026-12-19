import { X, Check, Download, Share2, Play, Pause, Filter, Calendar, MapPin, Camera } from 'lucide-react';
import { useState } from 'react';

// Export Report Modal
export function ExportReportModal({ onClose }: { onClose: () => void }) {
  const [exportFormat, setExportFormat] = useState('pdf');
  const [includeImages, setIncludeImages] = useState(true);

  const handleExport = () => {
    // Simulate export
    setTimeout(() => {
      alert('Report exported successfully!');
      onClose();
    }, 1000);
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl w-full max-w-lg overflow-hidden">
        {/* Header */}
        <div className="p-6 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h3 className="text-xl font-bold text-white">Export Investigation Report</h3>
            <p className="text-sm text-slate-400 mt-1">Generate a detailed tracking report</p>
          </div>
          <button
            onClick={onClose}
            className="p-2 hover:bg-slate-800 rounded-lg transition-colors"
          >
            <X className="w-5 h-5 text-slate-400" />
          </button>
        </div>

        {/* Content */}
        <div className="p-6 space-y-6">
          <div>
            <label className="block text-sm font-medium text-slate-300 mb-3">Export Format</label>
            <div className="grid grid-cols-3 gap-3">
              {['pdf', 'excel', 'json'].map((format) => (
                <button
                  key={format}
                  onClick={() => setExportFormat(format)}
                  className={`p-4 rounded-xl border transition-all ${
                    exportFormat === format
                      ? 'bg-blue-600/20 border-blue-500'
                      : 'bg-slate-800/30 border-slate-700 hover:border-slate-600'
                  }`}
                >
                  <p className="text-white font-medium uppercase">{format}</p>
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-3">
            <label className="block text-sm font-medium text-slate-300">Include in Report</label>
            <div className="space-y-2">
              <label className="flex items-center gap-3 p-3 bg-slate-800/30 rounded-xl cursor-pointer hover:bg-slate-800/50 transition-colors">
                <input
                  type="checkbox"
                  checked={includeImages}
                  onChange={(e) => setIncludeImages(e.target.checked)}
                  className="w-5 h-5 rounded border-slate-600 bg-slate-800 text-blue-600 focus:ring-2 focus:ring-blue-600"
                />
                <span className="text-white">Video Snapshots</span>
              </label>
              <label className="flex items-center gap-3 p-3 bg-slate-800/30 rounded-xl cursor-pointer hover:bg-slate-800/50 transition-colors">
                <input
                  type="checkbox"
                  defaultChecked
                  className="w-5 h-5 rounded border-slate-600 bg-slate-800 text-blue-600 focus:ring-2 focus:ring-blue-600"
                />
                <span className="text-white">Timeline Data</span>
              </label>
              <label className="flex items-center gap-3 p-3 bg-slate-800/30 rounded-xl cursor-pointer hover:bg-slate-800/50 transition-colors">
                <input
                  type="checkbox"
                  defaultChecked
                  className="w-5 h-5 rounded border-slate-600 bg-slate-800 text-blue-600 focus:ring-2 focus:ring-blue-600"
                />
                <span className="text-white">Location Summary</span>
              </label>
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="p-6 border-t border-slate-800 flex gap-3">
          <button
            onClick={onClose}
            className="flex-1 px-4 py-3 bg-slate-800 hover:bg-slate-700 text-white rounded-xl font-medium transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={handleExport}
            className="flex-1 px-4 py-3 bg-blue-600 hover:bg-blue-700 text-white rounded-xl font-medium transition-colors flex items-center justify-center gap-2"
          >
            <Download className="w-5 h-5" />
            Export Report
          </button>
        </div>
      </div>
    </div>
  );
}

// Share Timeline Modal
export function ShareTimelineModal({ onClose }: { onClose: () => void }) {
  const [shareMethod, setShareMethod] = useState('link');
  const [copied, setCopied] = useState(false);

  const handleCopyLink = () => {
    navigator.clipboard.writeText('https://campus-security.app/tracking/PERSON-2024-001');
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleShare = () => {
    alert('Timeline shared successfully!');
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl w-full max-w-lg overflow-hidden">
        {/* Header */}
        <div className="p-6 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h3 className="text-xl font-bold text-white">Share Timeline</h3>
            <p className="text-sm text-slate-400 mt-1">Share tracking data with your team</p>
          </div>
          <button
            onClick={onClose}
            className="p-2 hover:bg-slate-800 rounded-lg transition-colors"
          >
            <X className="w-5 h-5 text-slate-400" />
          </button>
        </div>

        {/* Content */}
        <div className="p-6 space-y-6">
          <div>
            <label className="block text-sm font-medium text-slate-300 mb-3">Share Method</label>
            <div className="grid grid-cols-2 gap-3">
              {[
                { value: 'link', label: 'Copy Link' },
                { value: 'email', label: 'Email' },
              ].map((method) => (
                <button
                  key={method.value}
                  onClick={() => setShareMethod(method.value)}
                  className={`p-4 rounded-xl border transition-all ${
                    shareMethod === method.value
                      ? 'bg-blue-600/20 border-blue-500'
                      : 'bg-slate-800/30 border-slate-700 hover:border-slate-600'
                  }`}
                >
                  <p className="text-white font-medium">{method.label}</p>
                </button>
              ))}
            </div>
          </div>

          {shareMethod === 'link' && (
            <div>
              <label className="block text-sm font-medium text-slate-300 mb-2">Share Link</label>
              <div className="flex gap-2">
                <input
                  type="text"
                  value="https://campus-security.app/tracking/PERSON-2024-001"
                  readOnly
                  className="flex-1 px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white font-mono text-sm"
                />
                <button
                  onClick={handleCopyLink}
                  className={`px-4 py-3 rounded-xl font-medium transition-all ${
                    copied
                      ? 'bg-green-600 text-white'
                      : 'bg-blue-600 hover:bg-blue-700 text-white'
                  }`}
                >
                  {copied ? <Check className="w-5 h-5" /> : 'Copy'}
                </button>
              </div>
              {copied && (
                <p className="text-sm text-green-500 mt-2">Link copied to clipboard!</p>
              )}
            </div>
          )}

          {shareMethod === 'email' && (
            <div>
              <label className="block text-sm font-medium text-slate-300 mb-2">Recipient Email</label>
              <input
                type="email"
                placeholder="<email>"
                className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white placeholder-slate-500 focus:outline-none focus:border-blue-500"
              />
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="p-6 border-t border-slate-800 flex gap-3">
          <button
            onClick={onClose}
            className="flex-1 px-4 py-3 bg-slate-800 hover:bg-slate-700 text-white rounded-xl font-medium transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={handleShare}
            className="flex-1 px-4 py-3 bg-blue-600 hover:bg-blue-700 text-white rounded-xl font-medium transition-colors flex items-center justify-center gap-2"
          >
            <Share2 className="w-5 h-5" />
            Share
          </button>
        </div>
      </div>
    </div>
  );
}

// Play All Clips Modal
export function PlayAllClipsModal({ events, onClose, initialClipIndex = 0 }: { events: any[]; onClose: () => void; initialClipIndex?: number }) {
  const [isPlaying, setIsPlaying] = useState(true);
  const [currentClipIndex, setCurrentClipIndex] = useState(initialClipIndex);

  const totalDuration = events.reduce((sum, event) => sum + event.duration, 0);

  return (
    <div className="fixed inset-0 z-50 bg-black/95 backdrop-blur-sm flex items-center justify-center p-4">
      <button
        onClick={onClose}
        className="absolute top-6 right-6 p-3 bg-slate-800/80 hover:bg-slate-700 rounded-xl text-white transition-colors z-10"
      >
        <X className="w-6 h-6" />
      </button>

      <div className="w-full max-w-7xl">
        {/* Video Player */}
        <div className="bg-slate-900/80 backdrop-blur-xl border border-slate-800/50 rounded-t-2xl p-4">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-2xl font-bold text-white">Accumulated Video Playback</h2>
              <p className="text-sm text-slate-400">
                Playing {events.length} clips • Total duration: {totalDuration}s
              </p>
            </div>
            <div className="px-4 py-2 bg-purple-600/20 border border-purple-500/50 rounded-xl">
              <span className="text-purple-400 font-medium">
                Clip {currentClipIndex + 1} of {events.length}
              </span>
            </div>
          </div>
        </div>

        {/* Video Display */}
        <div className="relative bg-slate-900 border-x border-slate-800/50 aspect-video overflow-hidden">
          <div className="absolute inset-0 bg-gradient-to-br from-slate-800 via-slate-900 to-slate-950 flex items-center justify-center">
            <div className="text-center">
              <Play className="w-24 h-24 text-slate-600 mx-auto mb-4" />
              <p className="text-white text-lg font-medium mb-2">
                {events[currentClipIndex]?.location}
              </p>
              <p className="text-slate-400 text-sm">
                {events[currentClipIndex]?.camera} • {new Date(events[currentClipIndex]?.timestamp).toLocaleString()}
              </p>
            </div>
          </div>

          {/* Timestamp */}
          <div className="absolute bottom-4 left-4 px-3 py-2 bg-black/70 backdrop-blur-sm rounded-lg text-sm text-white font-mono">
            {new Date().toLocaleString()}
          </div>

          {/* Current Clip Info */}
          <div className="absolute top-4 left-4 right-4">
            <div className="bg-black/70 backdrop-blur-sm rounded-lg p-3">
              <div className="flex items-center justify-between mb-2">
                <span className="text-white text-sm">Clip {currentClipIndex + 1}</span>
                <span className="text-slate-300 text-sm">{events[currentClipIndex]?.duration}s</span>
              </div>
              <div className="h-1 bg-slate-700 rounded-full overflow-hidden">
                <div className="h-full bg-purple-600 rounded-full" style={{ width: '45%' }}></div>
              </div>
            </div>
          </div>
        </div>

        {/* Controls */}
        <div className="bg-slate-900/80 backdrop-blur-xl border border-slate-800/50 rounded-b-2xl p-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <button
                onClick={() => setIsPlaying(!isPlaying)}
                className="p-3 bg-purple-600 hover:bg-purple-700 rounded-xl text-white transition-colors"
              >
                {isPlaying ? <Pause className="w-5 h-5" /> : <Play className="w-5 h-5" />}
              </button>
              <button
                onClick={() => setCurrentClipIndex(Math.max(0, currentClipIndex - 1))}
                disabled={currentClipIndex === 0}
                className="px-4 py-2 bg-slate-800 hover:bg-slate-700 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-lg transition-colors"
              >
                Previous
              </button>
              <button
                onClick={() => setCurrentClipIndex(Math.min(events.length - 1, currentClipIndex + 1))}
                disabled={currentClipIndex === events.length - 1}
                className="px-4 py-2 bg-slate-800 hover:bg-slate-700 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-lg transition-colors"
              >
                Next
              </button>
            </div>

            <div className="flex items-center gap-3">
              <span className="text-sm text-slate-400">
                Total Progress: {Math.round(((currentClipIndex + 1) / events.length) * 100)}%
              </span>
              <button className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-white rounded-lg transition-colors">
                <Download className="w-5 h-5" />
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

// Filter Modal
export function FilterModal({ onClose, onApply }: { onClose: () => void; onApply: (filters: any) => void }) {
  const [filters, setFilters] = useState({
    minConfidence: 90,
    cameras: [] as string[],
    locations: [] as string[],
    timeOfDay: 'all',
  });

  const handleApply = () => {
    onApply(filters);
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl w-full max-w-2xl overflow-hidden">
        {/* Header */}
        <div className="p-6 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h3 className="text-xl font-bold text-white">Advanced Filters</h3>
            <p className="text-sm text-slate-400 mt-1">Refine tracking results</p>
          </div>
          <button
            onClick={onClose}
            className="p-2 hover:bg-slate-800 rounded-lg transition-colors"
          >
            <X className="w-5 h-5 text-slate-400" />
          </button>
        </div>

        {/* Content */}
        <div className="p-6 space-y-6">
          {/* Confidence Filter */}
          <div>
            <div className="flex items-center justify-between mb-3">
              <label className="text-sm font-medium text-slate-300">Minimum Confidence</label>
              <span className="text-blue-500 font-medium">{filters.minConfidence}%</span>
            </div>
            <input
              type="range"
              min="50"
              max="100"
              value={filters.minConfidence}
              onChange={(e) => setFilters({ ...filters, minConfidence: parseInt(e.target.value) })}
              className="w-full h-2 bg-slate-700 rounded-lg appearance-none cursor-pointer accent-blue-600"
            />
          </div>

          {/* Time of Day */}
          <div>
            <label className="block text-sm font-medium text-slate-300 mb-3">Time of Day</label>
            <div className="grid grid-cols-4 gap-2">
              {['all', 'morning', 'afternoon', 'evening'].map((time) => (
                <button
                  key={time}
                  onClick={() => setFilters({ ...filters, timeOfDay: time })}
                  className={`p-3 rounded-xl border transition-all capitalize ${
                    filters.timeOfDay === time
                      ? 'bg-blue-600/20 border-blue-500'
                      : 'bg-slate-800/30 border-slate-700 hover:border-slate-600'
                  }`}
                >
                  <p className="text-white text-sm">{time}</p>
                </button>
              ))}
            </div>
          </div>

          {/* Location Filter */}
          <div>
            <label className="block text-sm font-medium text-slate-300 mb-3">Filter by Location</label>
            <div className="grid grid-cols-2 gap-2">
              {['Main Gate', 'Library', 'Cafeteria', 'Parking Lot'].map((location) => (
                <label
                  key={location}
                  className="flex items-center gap-3 p-3 bg-slate-800/30 rounded-xl cursor-pointer hover:bg-slate-800/50 transition-colors"
                >
                  <input
                    type="checkbox"
                    className="w-4 h-4 rounded border-slate-600 bg-slate-800 text-blue-600"
                  />
                  <div className="flex items-center gap-2">
                    <MapPin className="w-4 h-4 text-slate-400" />
                    <span className="text-white text-sm">{location}</span>
                  </div>
                </label>
              ))}
            </div>
          </div>

          {/* Camera Filter */}
          <div>
            <label className="block text-sm font-medium text-slate-300 mb-3">Filter by Camera</label>
            <div className="grid grid-cols-3 gap-2">
              {['CAM-01', 'CAM-07', 'CAM-12', 'CAM-15', 'CAM-22'].map((camera) => (
                <label
                  key={camera}
                  className="flex items-center gap-2 p-3 bg-slate-800/30 rounded-xl cursor-pointer hover:bg-slate-800/50 transition-colors"
                >
                  <input
                    type="checkbox"
                    className="w-4 h-4 rounded border-slate-600 bg-slate-800 text-blue-600"
                  />
                  <div className="flex items-center gap-2">
                    <Camera className="w-4 h-4 text-slate-400" />
                    <span className="text-white text-sm">{camera}</span>
                  </div>
                </label>
              ))}
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="p-6 border-t border-slate-800 flex gap-3">
          <button
            onClick={() => setFilters({ minConfidence: 90, cameras: [], locations: [], timeOfDay: 'all' })}
            className="px-4 py-3 bg-slate-800 hover:bg-slate-700 text-white rounded-xl font-medium transition-colors"
          >
            Reset
          </button>
          <button
            onClick={handleApply}
            className="flex-1 px-4 py-3 bg-blue-600 hover:bg-blue-700 text-white rounded-xl font-medium transition-colors flex items-center justify-center gap-2"
          >
            <Filter className="w-5 h-5" />
            Apply Filters
          </button>
        </div>
      </div>
    </div>
  );
}
