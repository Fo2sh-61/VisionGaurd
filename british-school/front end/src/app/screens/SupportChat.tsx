import { useState, useRef, useEffect } from 'react';
import { useNavigate } from 'react-router';
import {
  ArrowLeft,
  Send,
  Paperclip,
  MoreVertical,
  User,
  Clock,
  Check,
  CheckCheck,
} from 'lucide-react';

interface Message {
  id: string;
  sender: 'user' | 'agent' | 'system';
  text: string;
  time: string;
  status?: 'sent' | 'delivered' | 'read';
}

const initialMessages: Message[] = [
  {
    id: 'm1',
    sender: 'system',
    text: 'Chat session started with Tech Support',
    time: '10:00 AM',
  },
  {
    id: 'm2',
    sender: 'agent',
    text: 'Hello! I am Alex from the Smart Campus support team. How can I help you today?',
    time: '10:01 AM',
  },
];

export default function SupportChat() {
  const navigate = useNavigate();
  const [messages, setMessages] = useState<Message[]>(initialMessages);
  const [inputText, setInputText] = useState('');
  const [isTyping, setIsTyping] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, isTyping]);

  const handleSendMessage = (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!inputText.trim()) return;

    const newMessage: Message = {
      id: Date.now().toString(),
      sender: 'user',
      text: inputText.trim(),
      time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      status: 'sent',
    };

    setMessages((prev) => [...prev, newMessage]);
    setInputText('');
    setIsTyping(true);

    // Simulate agent response
    setTimeout(() => {
      setMessages((prev) => prev.map(m => m.id === newMessage.id ? { ...m, status: 'delivered' } : m));
    }, 1000);

    setTimeout(() => {
      setMessages((prev) => prev.map(m => m.id === newMessage.id ? { ...m, status: 'read' } : m));
      const response: Message = {
        id: (Date.now() + 1).toString(),
        sender: 'agent',
        text: 'I understand. Please hold on for a moment while I check the system logs for your issue.',
        time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      };
      setMessages((prev) => [...prev, response]);
      setIsTyping(false);
    }, 3000);
  };

  return (
    <div className="h-[calc(100vh-8rem)] flex flex-col bg-slate-900/50 backdrop-blur-xl border border-slate-800/50 rounded-2xl shadow-xl overflow-hidden">
      {/* Chat Header */}
      <div className="flex items-center justify-between p-4 border-b border-slate-800 bg-slate-900/80">
        <div className="flex items-center gap-4">
          <button
            onClick={() => navigate('/dashboard/help')}
            className="p-2 text-slate-400 hover:text-white hover:bg-slate-800 rounded-lg transition-colors"
          >
            <ArrowLeft className="w-5 h-5" />
          </button>
          <div className="flex items-center gap-3">
            <div className="relative">
              <div className="w-10 h-10 bg-gradient-to-br from-green-500 to-emerald-600 rounded-full flex items-center justify-center shadow-lg">
                <User className="w-5 h-5 text-white" />
              </div>
              <div className="absolute bottom-0 right-0 w-3 h-3 bg-green-500 border-2 border-slate-900 rounded-full"></div>
            </div>
            <div>
              <h2 className="text-white font-semibold flex items-center gap-2">
                Tech Support
                <span className="bg-blue-500/20 text-blue-400 text-[10px] px-2 py-0.5 rounded-full uppercase tracking-wider font-bold">
                  Tier 2
                </span>
              </h2>
              <p className="text-xs text-green-400 flex items-center gap-1">
                Alex is online
              </p>
            </div>
          </div>
        </div>
        <button className="p-2 text-slate-400 hover:text-white hover:bg-slate-800 rounded-lg transition-colors">
          <MoreVertical className="w-5 h-5" />
        </button>
      </div>

      {/* Messages Area */}
      <div className="flex-1 overflow-y-auto p-6 space-y-6">
        {messages.map((msg) => {
          if (msg.sender === 'system') {
            return (
              <div key={msg.id} className="flex justify-center">
                <div className="bg-slate-800/50 text-slate-400 text-xs px-3 py-1.5 rounded-full flex items-center gap-2">
                  <Clock className="w-3 h-3" />
                  {msg.text} • {msg.time}
                </div>
              </div>
            );
          }

          const isUser = msg.sender === 'user';

          return (
            <div key={msg.id} className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
              {!isUser && (
                <div className="w-8 h-8 bg-gradient-to-br from-green-500 to-emerald-600 rounded-full flex items-center justify-center shadow-md mr-3 mt-auto flex-shrink-0">
                  <span className="text-xs text-white font-bold">A</span>
                </div>
              )}
              <div className={`max-w-[70%] ${isUser ? 'order-1' : 'order-2'}`}>
                <div
                  className={`px-4 py-3 rounded-2xl ${
                    isUser
                      ? 'bg-blue-600 text-white rounded-br-sm'
                      : 'bg-slate-800 border border-slate-700 text-slate-200 rounded-bl-sm'
                  }`}
                >
                  <p className="text-sm leading-relaxed whitespace-pre-wrap">{msg.text}</p>
                </div>
                <div className={`flex items-center gap-1 mt-1 text-[10px] text-slate-500 ${isUser ? 'justify-end' : 'justify-start'}`}>
                  {msg.time}
                  {isUser && msg.status === 'sent' && <Check className="w-3 h-3" />}
                  {isUser && msg.status === 'delivered' && <CheckCheck className="w-3 h-3" />}
                  {isUser && msg.status === 'read' && <CheckCheck className="w-3 h-3 text-blue-400" />}
                </div>
              </div>
            </div>
          );
        })}
        {isTyping && (
          <div className="flex justify-start">
            <div className="w-8 h-8 bg-gradient-to-br from-green-500 to-emerald-600 rounded-full flex items-center justify-center shadow-md mr-3 flex-shrink-0">
              <span className="text-xs text-white font-bold">A</span>
            </div>
            <div className="bg-slate-800 border border-slate-700 px-4 py-3 rounded-2xl rounded-bl-sm flex items-center gap-1">
              <div className="w-2 h-2 bg-slate-400 rounded-full animate-bounce"></div>
              <div className="w-2 h-2 bg-slate-400 rounded-full animate-bounce" style={{ animationDelay: '0.2s' }}></div>
              <div className="w-2 h-2 bg-slate-400 rounded-full animate-bounce" style={{ animationDelay: '0.4s' }}></div>
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Input Area */}
      <div className="p-4 bg-slate-900 border-t border-slate-800">
        <form
          onSubmit={handleSendMessage}
          className="flex items-end gap-3 bg-slate-800/50 border border-slate-700 p-2 rounded-2xl focus-within:border-blue-500/50 transition-colors"
        >
          <button
            type="button"
            className="p-2 text-slate-400 hover:text-blue-400 transition-colors flex-shrink-0 mb-0.5"
          >
            <Paperclip className="w-5 h-5" />
          </button>
          <textarea
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                handleSendMessage();
              }
            }}
            placeholder="Type your message here..."
            className="flex-1 max-h-32 min-h-[44px] bg-transparent text-white placeholder-slate-500 text-sm focus:outline-none resize-none py-3"
            rows={1}
          />
          <button
            type="submit"
            disabled={!inputText.trim()}
            className="p-3 bg-blue-600 hover:bg-blue-700 disabled:bg-slate-700 disabled:text-slate-500 text-white rounded-xl transition-colors flex-shrink-0"
          >
            <Send className="w-4 h-4" />
          </button>
        </form>
        <p className="text-center text-[10px] text-slate-500 mt-2">
          Messages are end-to-end encrypted. Never share passwords or access codes.
        </p>
      </div>
    </div>
  );
}