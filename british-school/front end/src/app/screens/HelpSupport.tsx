import { Search, Book, Video, Phone, Mail, MessageCircle, AlertCircle, FileText, Download, ExternalLink, X, CheckCircle, Send, Paperclip } from 'lucide-react';
import { useState } from 'react';
import { useNavigate } from 'react-router';

const faqs = [
  {
    category: 'DVR Management',
    questions: [
      {
        q: 'How do I configure a new DVR?',
        a: 'Navigate to DVR Management, click "Add DVR", enter the DVR IP address, username, and password. The system supports up to 13 DVRs with 16 cameras each.',
      },
      {
        q: 'What happens if a DVR goes offline?',
        a: 'You will receive an immediate critical alert. The system will attempt auto-reconnection every 30 seconds. Check network connectivity and DVR power status.',
      },
      {
        q: 'Can I manage camera angles remotely?',
        a: 'For PTZ cameras, yes. Use the Live Monitoring controls to pan, tilt, and zoom. Coaxial cameras have fixed positions.',
      },
    ],
  },
  {
    category: 'Person Tracking',
    questions: [
      {
        q: 'How does AI person tracking work?',
        a: 'The system uses advanced computer vision to detect and track individuals across multiple cameras. It creates a timeline of appearances and movements throughout the campus.',
      },
      {
        q: 'How long is tracking data stored?',
        a: 'Tracking metadata is stored for 90 days by default. Video footage retention depends on your settings (7-90 days).',
      },
    ],
  },
  {
    category: 'Alerts & Notifications',
    questions: [
      {
        q: 'What types of alerts are available?',
        a: 'The system generates alerts for intrusion detection, suspicious behavior, crowd formation, unauthorized vehicle access, and camera/DVR malfunctions.',
      },
      {
        q: 'How do I customize alert thresholds?',
        a: 'Go to Settings > Notifications to configure sensitivity levels, alert types, and notification channels (email, push, SMS).',
      },
    ],
  },
  {
    category: 'Technical Support',
    questions: [
      {
        q: 'What are the system requirements?',
        a: 'Modern web browser (Chrome, Firefox, Edge), stable internet connection (minimum 10 Mbps for live streaming), and proper network access to DVR units.',
      },
      {
        q: 'How do I report a system issue?',
        a: 'Use the "Report Issue" button below or contact technical support via phone or email. Include screenshots and error messages if possible.',
      },
    ],
  },
];

const resources = [
  { title: 'Quick Start Guide', icon: Book, type: 'PDF', size: '2.4 MB' },
  { title: 'DVR Configuration Manual', icon: FileText, type: 'PDF', size: '5.1 MB' },
  { title: 'Video Tutorial Series', icon: Video, type: 'Video', size: '12 videos' },
  { title: 'API Documentation', icon: FileText, type: 'PDF', size: '3.8 MB' },
];

export default function HelpSupport() {
  const navigate = useNavigate();
  const [searchQuery, setSearchQuery] = useState('');
  const [expandedQuestion, setExpandedQuestion] = useState<string | null>(null);

  const [isReportModalOpen, setIsReportModalOpen] = useState(false);
  const [reportForm, setReportForm] = useState({ type: 'bug', description: '' });
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isSuccess, setIsSuccess] = useState(false);

  const filteredFaqs = faqs.map((category) => ({
    ...category,
    questions: category.questions.filter(
      (q) =>
        q.q.toLowerCase().includes(searchQuery.toLowerCase()) ||
        q.a.toLowerCase().includes(searchQuery.toLowerCase())
    ),
  })).filter((category) => category.questions.length > 0);

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div>
        <h1 className="text-3xl font-bold text-white mb-2">Help & Support</h1>
        <p className="text-slate-400">Get assistance with the Smart Campus Security System</p>
      </div>

      {/* Quick Contact Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl hover:border-blue-500/50 transition-colors">
          <div className="w-12 h-12 bg-blue-500/10 rounded-xl flex items-center justify-center mb-4">
            <Phone className="w-6 h-6 text-blue-500" />
          </div>
          <h3 className="text-lg font-semibold text-white mb-2">24/7 Support Hotline</h3>
          <p className="text-2xl font-bold text-blue-500 mb-1">+1 (555) SEC-HELP</p>
          <p className="text-sm text-slate-400">Emergency technical support</p>
        </div>

        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl hover:border-purple-500/50 transition-colors">
          <div className="w-12 h-12 bg-purple-500/10 rounded-xl flex items-center justify-center mb-4">
            <Mail className="w-6 h-6 text-purple-500" />
          </div>
          <h3 className="text-lg font-semibold text-white mb-2">Email Support</h3>
          <p className="text-lg font-medium text-purple-500 mb-1"><email></p>
          <p className="text-sm text-slate-400">Response within 2 hours</p>
        </div>

        <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl hover:border-green-500/50 transition-colors">
          <div className="w-12 h-12 bg-green-500/10 rounded-xl flex items-center justify-center mb-4">
            <MessageCircle className="w-6 h-6 text-green-500" />
          </div>
          <h3 className="text-lg font-semibold text-white mb-2">Live Chat</h3>
          <button 
            onClick={() => navigate('/dashboard/chat')}
            className="px-4 py-2 bg-green-600 hover:bg-green-700 text-white rounded-lg font-medium transition-colors"
          >
            Start Chat
          </button>
          <p className="text-sm text-slate-400 mt-2">Available 6 AM - 10 PM</p>
        </div>
      </div>

      {/* Search Bar */}
      <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
        <div className="relative">
          <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-500" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search for help topics, guides, or issues..."
            className="w-full pl-12 pr-4 py-4 bg-slate-800/50 border border-slate-700 rounded-xl text-white placeholder-slate-500 focus:outline-none focus:border-blue-500 transition-colors"
          />
        </div>
      </div>

      {/* FAQ Section */}
      <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
        <div className="flex items-center gap-3 mb-6">
          <div className="w-10 h-10 bg-blue-500/10 rounded-xl flex items-center justify-center">
            <AlertCircle className="w-5 h-5 text-blue-500" />
          </div>
          <div>
            <h3 className="text-xl font-semibold text-white">Frequently Asked Questions</h3>
            <p className="text-sm text-slate-400">Find answers to common questions</p>
          </div>
        </div>

        <div className="space-y-6">
          {filteredFaqs.map((category) => (
            <div key={category.category}>
              <h4 className="text-sm font-semibold text-blue-500 uppercase tracking-wider mb-3">
                {category.category}
              </h4>
              <div className="space-y-3">
                {category.questions.map((item, index) => {
                  const key = `${category.category}-${index}`;
                  const isExpanded = expandedQuestion === key;

                  return (
                    <div
                      key={key}
                      className="bg-slate-800/30 rounded-xl overflow-hidden border border-slate-700/50 hover:border-slate-600 transition-colors"
                    >
                      <button
                        onClick={() => setExpandedQuestion(isExpanded ? null : key)}
                        className="w-full px-4 py-4 flex items-center justify-between text-left"
                      >
                        <span className="text-white font-medium pr-4">{item.q}</span>
                        <div
                          className={`text-slate-400 transition-transform ${
                            isExpanded ? 'rotate-180' : ''
                          }`}
                        >
                          ▼
                        </div>
                      </button>
                      {isExpanded && (
                        <div className="px-4 pb-4 text-sm text-slate-300 leading-relaxed border-t border-slate-700/50 pt-4">
                          {item.a}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Resources Section */}
      <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
        <div className="flex items-center gap-3 mb-6">
          <div className="w-10 h-10 bg-purple-500/10 rounded-xl flex items-center justify-center">
            <Book className="w-5 h-5 text-purple-500" />
          </div>
          <div>
            <h3 className="text-xl font-semibold text-white">Documentation & Resources</h3>
            <p className="text-sm text-slate-400">Download guides and training materials</p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {resources.map((resource) => {
            const Icon = resource.icon;
            return (
              <div
                key={resource.title}
                className="flex items-center gap-4 p-4 bg-slate-800/30 rounded-xl hover:bg-slate-800/50 transition-colors border border-slate-700/50"
              >
                <div className="w-12 h-12 bg-purple-500/10 rounded-xl flex items-center justify-center flex-shrink-0">
                  <Icon className="w-6 h-6 text-purple-500" />
                </div>
                <div className="flex-1 min-w-0">
                  <h4 className="text-white font-medium mb-1 truncate">{resource.title}</h4>
                  <div className="flex items-center gap-2 text-xs text-slate-400">
                    <span>{resource.type}</span>
                    <span>•</span>
                    <span>{resource.size}</span>
                  </div>
                </div>
                <button className="p-2 text-purple-500 hover:bg-purple-500/10 rounded-lg transition-colors">
                  <Download className="w-5 h-5" />
                </button>
              </div>
            );
          })}
        </div>
      </div>

      {/* Report Issue */}
      <div className="bg-gradient-to-r from-red-900/20 to-orange-900/20 backdrop-blur-xl border border-red-800/50 rounded-2xl p-6 shadow-xl">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-xl font-semibold text-white mb-2">Need More Help?</h3>
            <p className="text-slate-300">Report a technical issue or request assistance from our support team</p>
          </div>
          <button 
            onClick={() => setIsReportModalOpen(true)}
            className="px-6 py-3 bg-red-600 hover:bg-red-700 text-white font-semibold rounded-xl shadow-lg transition-all flex items-center gap-2"
          >
            <AlertCircle className="w-5 h-5" />
            Report Issue
          </button>
        </div>
      </div>

      {/* System Status */}
      <div className="bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl p-6 shadow-xl">
        <h3 className="text-lg font-semibold text-white mb-4">System Status</h3>
        <div className="space-y-3">
          <div className="flex items-center justify-between p-3 bg-slate-800/30 rounded-lg">
            <span className="text-slate-300">API Services</span>
            <span className="flex items-center gap-2 text-green-500">
              <div className="w-2 h-2 bg-green-500 rounded-full animate-pulse"></div>
              Operational
            </span>
          </div>
          <div className="flex items-center justify-between p-3 bg-slate-800/30 rounded-lg">
            <span className="text-slate-300">AI Processing</span>
            <span className="flex items-center gap-2 text-green-500">
              <div className="w-2 h-2 bg-green-500 rounded-full animate-pulse"></div>
              Operational
            </span>
          </div>
          <div className="flex items-center justify-between p-3 bg-slate-800/30 rounded-lg">
            <span className="text-slate-300">Cloud Storage</span>
            <span className="flex items-center gap-2 text-green-500">
              <div className="w-2 h-2 bg-green-500 rounded-full animate-pulse"></div>
              Operational
            </span>
          </div>
        </div>
      </div>
      {/* Report Issue Modal */}
      {isReportModalOpen && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl w-full max-w-lg overflow-hidden flex flex-col shadow-2xl">
            <div className="p-6 border-b border-slate-800 flex items-center justify-between">
              <div>
                <h3 className="text-xl font-bold text-white">Report an Issue</h3>
                <p className="text-sm text-slate-400 mt-1">Please describe the problem you're experiencing.</p>
              </div>
              <button
                onClick={() => {
                  setIsReportModalOpen(false);
                  setIsSuccess(false);
                }}
                className="p-2 hover:bg-slate-800 rounded-lg transition-colors"
              >
                <X className="w-5 h-5 text-slate-400" />
              </button>
            </div>

            <div className="p-6 space-y-4">
              {isSuccess ? (
                <div className="flex flex-col items-center justify-center py-8 text-center space-y-4">
                  <div className="w-16 h-16 bg-green-500/20 rounded-full flex items-center justify-center">
                    <CheckCircle className="w-8 h-8 text-green-500" />
                  </div>
                  <div>
                    <h4 className="text-lg font-medium text-white">Report Submitted Successfully</h4>
                    <p className="text-slate-400 text-sm mt-1">Our technical support team will review this shortly.</p>
                  </div>
                  <button
                    onClick={() => {
                      setIsReportModalOpen(false);
                      setIsSuccess(false);
                    }}
                    className="px-6 py-2 bg-slate-800 hover:bg-slate-700 text-white rounded-xl transition-colors mt-4"
                  >
                    Close Window
                  </button>
                </div>
              ) : (
                <>
                  <div>
                    <label className="block text-sm font-medium text-slate-300 mb-2">Issue Type</label>
                    <select
                      value={reportForm.type}
                      onChange={(e) => setReportForm({ ...reportForm, type: e.target.value })}
                      className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white focus:outline-none focus:border-blue-500"
                    >
                      <option value="bug">System Bug or Crash</option>
                      <option value="camera">Camera Offline</option>
                      <option value="dvr">DVR Connection Issue</option>
                      <option value="tracking">AI Tracking Issue</option>
                      <option value="other">Other</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-slate-300 mb-2">Detailed Description</label>
                    <textarea
                      rows={5}
                      value={reportForm.description}
                      onChange={(e) => setReportForm({ ...reportForm, description: e.target.value })}
                      placeholder="Please provide as much detail as possible (e.g., Camera ID, time of occurrence)..."
                      className="w-full px-4 py-3 bg-slate-800/50 border border-slate-700 rounded-xl text-white placeholder-slate-500 focus:outline-none focus:border-blue-500 resize-none"
                    />
                  </div>
                  <button className="flex items-center gap-2 text-sm text-blue-400 hover:text-blue-300 transition-colors w-max">
                    <Paperclip className="w-4 h-4" />
                    Attach Screenshot or Log File
                  </button>
                </>
              )}
            </div>

            {!isSuccess && (
              <div className="p-6 border-t border-slate-800 flex gap-3">
                <button
                  onClick={() => setIsReportModalOpen(false)}
                  className="flex-1 px-4 py-3 bg-slate-800 hover:bg-slate-700 text-white rounded-xl font-medium transition-colors"
                >
                  Cancel
                </button>
                <button
                  disabled={isSubmitting || !reportForm.description.trim()}
                  onClick={() => {
                    setIsSubmitting(true);
                    setTimeout(() => {
                      setIsSubmitting(false);
                      setIsSuccess(true);
                      setReportForm({ type: 'bug', description: '' });
                    }, 1200);
                  }}
                  className="flex-1 px-4 py-3 bg-blue-600 hover:bg-blue-700 disabled:bg-slate-700 disabled:text-slate-500 text-white rounded-xl font-medium transition-colors flex items-center justify-center gap-2"
                >
                  {isSubmitting ? (
                    <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  ) : (
                    <>
                      <Send className="w-4 h-4" />
                      Submit Report
                    </>
                  )}
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
