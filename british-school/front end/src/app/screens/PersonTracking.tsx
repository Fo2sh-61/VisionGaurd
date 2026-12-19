import { useState } from 'react';
import {
  Search,
  Calendar,
  Clock,
  MapPin,
  User,
  Video,
  Download,
  Share2,
  Play,
  Filter,
  ChevronDown,
  Camera,
  AlertCircle,
  X,
  Check,
  Pause,
} from 'lucide-react';
import { ExportReportModal, ShareTimelineModal, PlayAllClipsModal, FilterModal } from '../components/PersonTrackingModals';

// Mock tracking data
const trackingEvents = [
  {
    id: 1,
    personId: 'PERSON-2024-001',
    timestamp: '2026-03-14T08:15:23',
    camera: 'CAM-01',
    location: 'Main Gate Entrance',
    dvrId: 'DVR-01',
    confidence: 98,
    thumbnail: 'https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=400',
    duration: 12,
  },
  {
    id: 2,
    personId: 'PERSON-2024-001',
    timestamp: '2026-03-14T08:17:45',
    camera: 'CAM-07',
    location: 'Building A Corridor',
    dvrId: 'DVR-02',
    confidence: 95,
    thumbnail: 'https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=400',
    duration: 8,
  },
  {
    id: 3,
    personId: 'PERSON-2024-001',
    timestamp: '2026-03-14T08:22:10',
    camera: 'CAM-12',
    location: 'Library Entrance',
    dvrId: 'DVR-03',
    confidence: 97,
    thumbnail: 'https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=400',
    duration: 15,
  },
  {
    id: 4,
    personId: 'PERSON-2024-001',
    timestamp: '2026-03-14T09:05:33',
    camera: 'CAM-12',
    location: 'Library Entrance',
    dvrId: 'DVR-03',
    confidence: 96,
    thumbnail: 'https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=400',
    duration: 5,
  },
  {
    id: 5,
    personId: 'PERSON-2024-001',
    timestamp: '2026-03-14T09:45:18',
    camera: 'CAM-22',
    location: 'Cafeteria',
    dvrId: 'DVR-05',
    confidence: 94,
    thumbnail: 'https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=400',
    duration: 25,
  },
  {
    id: 6,
    personId: 'PERSON-2024-001',
    timestamp: '2026-03-14T11:30:42',
    camera: 'CAM-15',
    location: 'Parking Lot B',
    dvrId: 'DVR-04',
    confidence: 99,
    thumbnail: 'https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=400',
    duration: 18,
  },
];

const recentSearches = [
  { id: 'PERSON-2024-001', name: 'Unknown Male #1', lastSeen: '11:30 AM' },
  { id: 'PERSON-2024-002', name: 'Unknown Female #2', lastSeen: '10:15 AM' },
  { id: 'PERSON-2024-003', name: 'Unknown Male #3', lastSeen: '09:45 AM' },
];

export default function PersonTracking() {
  const [selectedPerson, setSelectedPerson] = useState<string | null>('PERSON-2024-001');
  const [selectedEvent, setSelectedEvent] = useState<number | null>(null);
  const [timeRange, setTimeRange] = useState('today');
  const [showFilters, setShowFilters] = useState(false);
  const [showExportModal, setShowExportModal] = useState(false);
  const [showShareModal, setShowShareModal] = useState(false);
  const [showPlayAllModal, setShowPlayAllModal] = useState<boolean | number>(false);
  const [showFilterModal, setShowFilterModal] = useState(false);

  const filteredEvents = selectedPerson
    ? trackingEvents.filter((e) => e.personId === selectedPerson)
    : [];

  const formatTime = (timestamp: string) => {
    return new Date(timestamp).toLocaleTimeString('en-US', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    });
  };

  const formatDate = (timestamp: string) => {
    return new Date(timestamp).toLocaleDateString('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    });
  };

  const calculateTimeDiff = (start: string, end: string) => {
    const diff = new Date(end).getTime() - new Date(start).getTime();
    const minutes = Math.floor(diff / 60000);
    return minutes;
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-white mb-2">Smart Person Tracking</h1>
          <p className="text-slate-400">AI-powered investigator for tracking individuals across campus</p>
        </div>
        <div className="flex gap-3">
          <button 
            onClick={() => setShowExportModal(true)}
            className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-white rounded-xl flex items-center gap-2 transition-colors">
            <Download className="w-4 h-4" />
            Export Report
          </button>
          <button 
            onClick={() => setShowShareModal(true)}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-xl flex items-center gap-2 transition-colors">
            <Share2 className="w-4 h-4" />
            Share Timeline
          </button>
        </div>
      </div>

      {/* Search & Filters */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-4 shadow-xl">
          <div className="relative">
            <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-500" />
            <input
              type="text"
              placeholder="Search by person ID, location, camera, or time..."
              className="w-full pl-12 pr-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white placeholder-slate-500 focus:outline-none focus:border-blue-500 transition-colors"
            />
          </div>
        </div>

        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-4 shadow-xl">
          <button
            onClick={() => setShowFilterModal(true)}
            className="w-full flex items-center justify-between text-white"
          >
            <div className="flex items-center gap-2">
              <Filter className="w-5 h-5 text-blue-500" />
              <span className="font-medium">Filters</span>
            </div>
            <ChevronDown
              className={`w-5 h-5 text-slate-400 transition-transform ${
                showFilters ? 'rotate-180' : ''
              }`}
            />
          </button>
        </div>
      </div>

      {/* Recent Searches */}
      <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
        <h3 className="text-lg font-semibold text-white mb-4">Recent Tracked Persons</h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {recentSearches.map((person) => (
            <button
              key={person.id}
              onClick={() => setSelectedPerson(person.id)}
              className={`p-4 rounded-xl border transition-all text-left ${
                selectedPerson === person.id
                  ? 'bg-blue-600/20 border-blue-500'
                  : 'bg-slate-800/30 border-slate-700 hover:border-slate-600'
              }`}
            >
              <div className="flex items-center gap-3">
                <div className="w-12 h-12 bg-gradient-to-br from-blue-500 to-purple-600 rounded-full flex items-center justify-center">
                  <User className="w-6 h-6 text-white" />
                </div>
                <div className="flex-1 min-w-0">
                  <p className="text-white font-medium truncate">{person.name}</p>
                  <p className="text-xs text-slate-400">Last seen: {person.lastSeen}</p>
                  <p className="text-xs text-blue-500 font-mono">{person.id}</p>
                </div>
              </div>
            </button>
          ))}
        </div>
      </div>

      {selectedPerson && (
        <>
          {/* Timeline Overview */}
          <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
            <div className="flex items-center justify-between mb-6">
              <div>
                <h3 className="text-xl font-semibold text-white mb-1">Movement Timeline</h3>
                <p className="text-sm text-slate-400">
                  {filteredEvents.length} detections • {formatDate(filteredEvents[0]?.timestamp)}
                </p>
              </div>
              <div className="flex gap-2">
                {['today', '3days', '7days', '30days'].map((range) => (
                  <button
                    key={range}
                    onClick={() => setTimeRange(range)}
                    className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
                      timeRange === range
                        ? 'bg-blue-600 text-white'
                        : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                    }`}
                  >
                    {range === 'today' ? 'Today' : range.replace('days', ' Days')}
                  </button>
                ))}
              </div>
            </div>

            {/* Visual Timeline */}
            <div className="relative">
              <div className="absolute left-8 top-0 bottom-0 w-0.5 bg-gradient-to-b from-blue-500 via-purple-500 to-blue-500"></div>
              <div className="space-y-6">
                {filteredEvents.map((event, index) => {
                  const nextEvent = filteredEvents[index + 1];
                  const timeDiff = nextEvent
                    ? calculateTimeDiff(event.timestamp, nextEvent.timestamp)
                    : null;

                  return (
                    <div key={event.id} className="relative pl-20">
                      {/* Timeline Dot */}
                      <div className="absolute left-6 top-3 w-5 h-5 bg-blue-600 rounded-full border-4 border-slate-900 shadow-lg shadow-blue-500/50"></div>

                      {/* Time Badge */}
                      <div className="absolute left-0 top-0 text-right pr-14">
                        <div className="text-xs font-mono text-slate-400">
                          {formatTime(event.timestamp)}
                        </div>
                      </div>

                      {/* Event Card */}
                      <div
                        onClick={() => setSelectedEvent(event.id)}
                        className={`p-4 rounded-xl border transition-all cursor-pointer ${
                          selectedEvent === event.id
                            ? 'bg-blue-600/10 border-blue-500 shadow-lg shadow-blue-500/20'
                            : 'bg-slate-800/30 border-slate-700 hover:border-slate-600 hover:bg-slate-800/50'
                        }`}
                      >
                        <div className="flex gap-4">
                          {/* Video Thumbnail */}
                          <div 
                            onClick={(e) => { e.stopPropagation(); setShowPlayAllModal(index); }}
                            className="relative w-32 h-24 bg-slate-700 rounded-lg overflow-hidden flex-shrink-0 cursor-pointer group"
                          >
                            <div className="absolute inset-0 flex items-center justify-center bg-slate-800/50 group-hover:bg-slate-800/30 transition-colors">
                              <Play className="w-8 h-8 text-white group-hover:scale-110 transition-transform" />
                            </div>
                            <div className="absolute top-2 left-2 px-2 py-0.5 bg-red-600 rounded text-xs text-white font-medium">
                              REC
                            </div>
                            <div className="absolute bottom-2 right-2 px-1.5 py-0.5 bg-black/70 rounded text-xs text-white font-mono">
                              {event.duration}s
                            </div>
                          </div>

                          {/* Event Details */}
                          <div className="flex-1 min-w-0">
                            <div className="flex items-start justify-between mb-2">
                              <div>
                                <h4 className="text-white font-semibold">{event.location}</h4>
                                <div className="flex items-center gap-3 mt-1 text-xs text-slate-400">
                                  <div className="flex items-center gap-1">
                                    <Camera className="w-3 h-3" />
                                    {event.camera}
                                  </div>
                                  <div className="flex items-center gap-1">
                                    <Video className="w-3 h-3" />
                                    {event.dvrId}
                                  </div>
                                </div>
                              </div>
                              <div className="flex items-center gap-2 px-3 py-1 bg-green-500/10 rounded-lg">
                                <div className="w-1.5 h-1.5 bg-green-500 rounded-full"></div>
                                <span className="text-xs font-medium text-green-500">
                                  {event.confidence}% match
                                </span>
                              </div>
                            </div>

                            <div className="flex items-center gap-4 text-xs text-slate-400">
                              <div className="flex items-center gap-1">
                                <Clock className="w-3 h-3" />
                                Duration: {event.duration}s
                              </div>
                              <div className="flex items-center gap-1">
                                <MapPin className="w-3 h-3" />
                                Zone ID: {event.location.split(' ')[0]}
                              </div>
                            </div>
                          </div>
                        </div>
                      </div>

                      {/* Time Gap Indicator */}
                      {timeDiff && timeDiff > 5 && (
                        <div className="absolute left-8 -bottom-3 transform -translate-x-1/2">
                          <div className="px-2 py-1 bg-slate-800 border border-slate-700 rounded text-xs text-slate-400 whitespace-nowrap">
                            {timeDiff} min gap
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Accumulated Video Grid */}
          <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
            <div className="flex items-center justify-between mb-6">
              <div>
                <h3 className="text-xl font-semibold text-white mb-1">Accumulated Detections</h3>
                <p className="text-sm text-slate-400">All camera captures in chronological order</p>
              </div>
              <button onClick={() => setShowPlayAllModal(0)} className="px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white rounded-xl flex items-center gap-2 transition-colors">
                <Play className="w-4 h-4" />
                Play All Clips
              </button>
            </div>

            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
              {filteredEvents.map((event, index) => (
                <div
                  key={event.id}
                  onClick={() => setShowPlayAllModal(index)}
                  className="group relative aspect-video bg-slate-800 rounded-xl overflow-hidden border border-slate-700 hover:border-blue-500 transition-colors cursor-pointer"
                >
                  <div className="absolute inset-0 flex items-center justify-center bg-slate-800/90">
                    <Play className="w-10 h-10 text-white opacity-0 group-hover:opacity-100 transition-opacity" />
                  </div>
                  
                  {/* Overlay Info */}
                  <div className="absolute top-2 left-2 right-2 flex items-start justify-between">
                    <div className="px-2 py-1 bg-black/70 rounded text-xs text-white font-mono">
                      {formatTime(event.timestamp)}
                    </div>
                    <div className="px-2 py-1 bg-red-600 rounded text-xs text-white font-medium">
                      {event.duration}s
                    </div>
                  </div>
                  
                  <div className="absolute bottom-0 left-0 right-0 bg-gradient-to-t from-black/90 to-transparent p-3">
                    <p className="text-white text-sm font-medium truncate">{event.camera}</p>
                    <p className="text-slate-300 text-xs truncate">{event.location}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Statistics */}
          <div className="grid grid-cols-1 md:grid-cols-4 gap-6">
            <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
              <div className="flex items-center gap-3 mb-2">
                <div className="w-10 h-10 bg-blue-500/10 rounded-xl flex items-center justify-center">
                  <Camera className="w-5 h-5 text-blue-500" />
                </div>
                <div>
                  <p className="text-2xl font-bold text-white">{new Set(filteredEvents.map(e => e.camera)).size}</p>
                  <p className="text-xs text-slate-400">Cameras</p>
                </div>
              </div>
            </div>

            <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
              <div className="flex items-center gap-3 mb-2">
                <div className="w-10 h-10 bg-purple-500/10 rounded-xl flex items-center justify-center">
                  <MapPin className="w-5 h-5 text-purple-500" />
                </div>
                <div>
                  <p className="text-2xl font-bold text-white">{new Set(filteredEvents.map(e => e.location)).size}</p>
                  <p className="text-xs text-slate-400">Locations</p>
                </div>
              </div>
            </div>

            <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
              <div className="flex items-center gap-3 mb-2">
                <div className="w-10 h-10 bg-green-500/10 rounded-xl flex items-center justify-center">
                  <Clock className="w-5 h-5 text-green-500" />
                </div>
                <div>
                  <p className="text-2xl font-bold text-white">
                    {calculateTimeDiff(
                      filteredEvents[0]?.timestamp,
                      filteredEvents[filteredEvents.length - 1]?.timestamp
                    )}m
                  </p>
                  <p className="text-xs text-slate-400">Time Span</p>
                </div>
              </div>
            </div>

            <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
              <div className="flex items-center gap-3 mb-2">
                <div className="w-10 h-10 bg-yellow-500/10 rounded-xl flex items-center justify-center">
                  <AlertCircle className="w-5 h-5 text-yellow-500" />
                </div>
                <div>
                  <p className="text-2xl font-bold text-white">
                    {Math.round(filteredEvents.reduce((acc, e) => acc + e.confidence, 0) / filteredEvents.length)}%
                  </p>
                  <p className="text-xs text-slate-400">Avg Confidence</p>
                </div>
              </div>
            </div>
          </div>
        </>
      )}

      {!selectedPerson && (
        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-12 shadow-xl text-center">
          <User className="w-16 h-16 text-slate-600 mx-auto mb-4" />
          <h3 className="text-xl font-semibold text-white mb-2">No Person Selected</h3>
          <p className="text-slate-400">Select a person from recent searches or use the search bar to track someone</p>
        </div>
      )}

      {/* Modals */}
      {showExportModal && (
        <ExportReportModal onClose={() => setShowExportModal(false)} />
      )}
      {showShareModal && (
        <ShareTimelineModal onClose={() => setShowShareModal(false)} />
      )}
      {showPlayAllModal !== false && (
        <PlayAllClipsModal 
          events={filteredEvents} 
          initialClipIndex={typeof showPlayAllModal === 'number' ? showPlayAllModal : 0}
          onClose={() => setShowPlayAllModal(false)} 
        />
      )}
      {showFilterModal && (
        <FilterModal 
          onClose={() => setShowFilterModal(false)} 
          onApply={() => {}} 
        />
      )}
    </div>
  );
}