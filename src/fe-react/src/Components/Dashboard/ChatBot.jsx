import React, { useState, useRef, useEffect } from 'react';
import { aiApi } from '../../API/aiApi';

export default function ChatBot() {
  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState([
    {
      id: 'welcome',
      role: 'assistant',
      text: "Hello! I am your DigitalSelf Task Assistant. Ask me anything about your tasks, schedule, or priorities (e.g. 'what are tasks of date 23 November 2026').",
      docs: [],
      time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    },
  ]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const messagesEndRef = useRef(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    if (isOpen) {
      scrollToBottom();
    }
  }, [messages, isOpen]);

  const handleSend = async (textToSend) => {
    const query = (textToSend || input).trim();
    if (!query || isLoading) return;

    const userMsg = {
      id: Date.now().toString(),
      role: 'user',
      text: query,
      time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };

    setMessages((prev) => [...prev, userMsg]);
    setInput('');
    setIsLoading(true);

    try {
      const data = await aiApi.chat(query);
      const assistantMsg = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        text: data.response || "I couldn't process your request.",
        docs: data.docs || [],
        metadata: data.metadata || {},
        time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err) {
      const errorMsg = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        text: err.response?.data?.detail || "Sorry, I couldn't reach the AI assistant. Please try again.",
        isError: true,
        time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      };
      setMessages((prev) => [...prev, errorMsg]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const samplePrompts = [
    'what are tasks of date 23 November 2026',
    'What tasks are high priority?',
    'What are my tasks for today?',
  ];

  return (
    <>
      {/* Floating Chat Launcher Button */}
      <div className="fixed bottom-6 right-6 z-40">
        <button
          type="button"
          onClick={() => setIsOpen((prev) => !prev)}
          className={`flex items-center gap-2 px-4 py-3 rounded-full shadow-2xl transition-all duration-300 active:scale-95 ${
            isOpen
              ? 'bg-on-surface text-surface'
              : 'bg-primary text-on-primary hover:bg-primary/90'
          }`}
          aria-label="Toggle AI Task Assistant"
        >
          <span className="material-symbols-outlined text-[22px]">
            {isOpen ? 'close' : 'smart_toy'}
          </span>
          <span className="font-semibold text-sm">
            {isOpen ? 'Close' : 'Task AI Chat'}
          </span>
          {!isOpen && (
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping" />
          )}
        </button>
      </div>

      {/* Chat Window / Drawer */}
      {isOpen && (
        <div className="fixed inset-x-4 bottom-20 top-20 max-w-md mx-auto z-40 flex flex-col bg-surface border border-surface-container-high rounded-3xl shadow-2xl overflow-hidden backdrop-blur-xl animate-in fade-in slide-in-from-bottom duration-300">
          {/* Header */}
          <div className="px-5 py-3.5 bg-surface-container-lowest border-b border-surface-container-high flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-2xl bg-primary/10 flex items-center justify-center text-primary">
                <span className="material-symbols-outlined text-[20px]">psychology</span>
              </div>
              <div>
                <h3 className="font-bold text-sm text-on-surface leading-tight">DigitalSelf AI</h3>
                <p className="text-[11px] text-on-surface-variant flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                  LangGraph 4-Node RAG • PGVector
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setIsOpen(false)}
              className="p-1 rounded-full text-on-surface-variant hover:text-on-surface hover:bg-surface-container transition-colors"
            >
              <span className="material-symbols-outlined text-[20px]">close</span>
            </button>
          </div>

          {/* Messages Area */}
          <div className="flex-1 overflow-y-auto p-4 space-y-4">
            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex flex-col ${
                  msg.role === 'user' ? 'items-end' : 'items-start'
                }`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-xs leading-relaxed whitespace-pre-wrap ${
                    msg.role === 'user'
                      ? 'bg-primary text-on-primary rounded-tr-xs shadow-sm font-medium'
                      : msg.isError
                      ? 'bg-red-500/10 border border-red-500/20 text-red-700 dark:text-red-300 rounded-tl-xs'
                      : 'bg-surface-container-lowest border border-surface-container-high/60 text-on-surface rounded-tl-xs shadow-sm'
                  }`}
                >
                  {msg.text}

                  {/* Document citations if returned */}
                  {msg.docs && msg.docs.length > 0 && (
                    <div className="mt-2.5 pt-2 border-t border-surface-container-high/40 text-[10px] text-on-surface-variant">
                      <p className="font-semibold text-primary mb-1">
                        Vector Context ({msg.docs.length} matching tasks):
                      </p>
                      <ul className="space-y-0.5 list-disc list-inside">
                        {msg.docs.slice(0, 3).map((d, i) => (
                          <li key={i} className="truncate">
                            <span className="font-medium">{d.title}</span> ({d.task_date})
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
                <span className="text-[10px] text-on-surface-variant/70 mt-1 px-1">
                  {msg.time}
                </span>
              </div>
            ))}

            {/* Loading indicator */}
            {isLoading && (
              <div className="flex items-start">
                <div className="bg-surface-container-lowest border border-surface-container-high/60 rounded-2xl rounded-tl-xs px-4 py-3 shadow-sm flex items-center gap-1.5">
                  <span className="text-[11px] text-on-surface-variant font-medium mr-1">Searching tasks</span>
                  <div className="w-1.5 h-1.5 rounded-full bg-primary animate-bounce [animation-delay:-0.3s]" />
                  <div className="w-1.5 h-1.5 rounded-full bg-primary animate-bounce [animation-delay:-0.15s]" />
                  <div className="w-1.5 h-1.5 rounded-full bg-primary animate-bounce" />
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          {/* Quick Prompt Chips */}
          <div className="px-4 py-2 bg-surface-container-lowest/50 border-t border-surface-container-high/40 flex items-center gap-1.5 overflow-x-auto no-scrollbar">
            {samplePrompts.map((prompt, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => handleSend(prompt)}
                disabled={isLoading}
                className="whitespace-nowrap px-2.5 py-1 rounded-full bg-surface-container-low hover:bg-surface-container text-on-surface-variant text-[11px] border border-surface-container-high/50 transition-colors disabled:opacity-50"
              >
                {prompt}
              </button>
            ))}
          </div>

          {/* Input Box */}
          <div className="p-3 bg-surface-container-lowest border-t border-surface-container-high flex items-center gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask about your tasks..."
              disabled={isLoading}
              className="flex-1 bg-surface-container-low text-on-surface text-xs rounded-full px-4 py-2.5 border border-surface-container-high focus:outline-none focus:border-primary placeholder:text-on-surface-variant/60"
            />
            <button
              type="button"
              onClick={() => handleSend()}
              disabled={!input.trim() || isLoading}
              className="w-9 h-9 rounded-full bg-primary text-on-primary flex items-center justify-center disabled:opacity-40 transition-opacity active:scale-95"
            >
              <span className="material-symbols-outlined text-[18px]">send</span>
            </button>
          </div>
        </div>
      )}
    </>
  );
}
