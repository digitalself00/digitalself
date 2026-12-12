import React, { useState, useRef, useEffect } from 'react';
import { aiApi } from '../../API/aiApi';

export default function ChatBot() {
  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState([
    {
      id: 'welcome',
      role: 'assistant',
      text: "Hello! I am your DigitalSelf Task Assistant. Ask me anything about your tasks, schedule, or priorities — type or tap the mic to speak (e.g. 'what are tasks of date 23 November 2026').",
      docs: [],
      time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    },
  ]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [autoSpeak, setAutoSpeak] = useState(true);

  // Speech-to-Text (STT) recording state
  const [isRecording, setIsRecording] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const mediaRecorderRef = useRef(null);
  const mediaStreamRef = useRef(null);
  const audioChunksRef = useRef([]);
  const timerIntervalRef = useRef(null);
  const discardRecordingRef = useRef(false);

  // Text-to-Speech (TTS) playback state
  const [playingMsgId, setPlayingMsgId] = useState(null);
  const [loadingTtsId, setLoadingTtsId] = useState(null);
  const currentAudioRef = useRef(null);
  const currentAudioUrlRef = useRef(null);
  const messagesEndRef = useRef(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    if (isOpen) {
      scrollToBottom();
    }
  }, [messages, isOpen, isTranscribing, isLoading]);

  const stopCurrentAudio = () => {
    if (currentAudioRef.current) {
      currentAudioRef.current.pause();
      currentAudioRef.current = null;
    }
    if (currentAudioUrlRef.current) {
      URL.revokeObjectURL(currentAudioUrlRef.current);
      currentAudioUrlRef.current = null;
    }
    setPlayingMsgId(null);
  };

  // Cleanup recording & audio on unmount
  useEffect(() => {
    return () => {
      stopCurrentAudio();
      if (timerIntervalRef.current) {
        clearInterval(timerIntervalRef.current);
      }
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        discardRecordingRef.current = true;
        try {
          mediaRecorderRef.current.stop();
        } catch {
          // ignore cleanup error
        }
      }
      if (mediaStreamRef.current) {
        mediaStreamRef.current.getTracks().forEach((track) => track.stop());
      }
    };
  }, []);

  // ==========================================
  // 1. Text-to-Speech (TTS) Handler
  // ==========================================
  const handleSpeak = async (msgId, text) => {
    // Toggle off if already speaking this message
    if (playingMsgId === msgId && currentAudioRef.current) {
      stopCurrentAudio();
      return;
    }

    stopCurrentAudio();

    const plainText = (text || '')
      .replace(/[*#_`~>\[\]]/g, '')
      .replace(/\s+/g, ' ')
      .trim();
    if (!plainText) return;

    try {
      setLoadingTtsId(msgId);
      const audioBlob = await aiApi.textToSpeech(plainText, 'nova');
      const audioUrl = URL.createObjectURL(audioBlob);
      currentAudioUrlRef.current = audioUrl;

      const audio = new Audio(audioUrl);
      currentAudioRef.current = audio;
      setLoadingTtsId(null);
      setPlayingMsgId(msgId);

      audio.onended = () => {
        stopCurrentAudio();
      };

      audio.onerror = () => {
        stopCurrentAudio();
      };

      await audio.play();
    } catch (err) {
      console.error('TTS playback error:', err);
      setLoadingTtsId(null);
      stopCurrentAudio();
    }
  };

  // ==========================================
  // 2. Speech-to-Text (STT) Recording Handlers
  // ==========================================
  const startRecording = async () => {
    if (isLoading || isTranscribing) return;
    if (!navigator.mediaDevices?.getUserMedia) {
      alert('Microphone recording is not supported in this browser.');
      return;
    }

    // Pause any playing TTS before listening
    stopCurrentAudio();
    discardRecordingRef.current = false;
    audioChunksRef.current = [];

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;

      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : MediaRecorder.isTypeSupported('audio/webm')
        ? 'audio/webm'
        : MediaRecorder.isTypeSupported('audio/mp4')
        ? 'audio/mp4'
        : '';

      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      recorder.onstop = async () => {
        if (mediaStreamRef.current) {
          mediaStreamRef.current.getTracks().forEach((track) => track.stop());
          mediaStreamRef.current = null;
        }

        if (discardRecordingRef.current) {
          audioChunksRef.current = [];
          return;
        }

        const resolvedType = recorder.mimeType || 'audio/webm';
        const audioBlob = new Blob(audioChunksRef.current, { type: resolvedType });
        if (audioBlob.size > 0) {
          const ext = resolvedType.includes('mp4') ? 'm4a' : resolvedType.includes('ogg') ? 'ogg' : 'webm';
          await processVoiceInput(audioBlob, `voice_query.${ext}`);
        }
      };

      recorder.start(250);
      setIsRecording(true);
      setRecordingSeconds(0);
      timerIntervalRef.current = setInterval(() => {
        setRecordingSeconds((prev) => prev + 1);
      }, 1000);
    } catch (err) {
      console.error('[ChatBot Voice Error]', err);
      alert(
        err.name === 'NotAllowedError'
          ? 'Microphone permission denied. Please allow microphone access in your browser settings.'
          : `Could not access microphone: ${err.message}`
      );
    }
  };

  const stopRecording = (discard = false) => {
    discardRecordingRef.current = discard;
    if (timerIntervalRef.current) {
      clearInterval(timerIntervalRef.current);
      timerIntervalRef.current = null;
    }
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.stop();
    }
    setIsRecording(false);
  };

  const processVoiceInput = async (audioBlob, filename) => {
    setIsTranscribing(true);
    try {
      const transcribedText = await aiApi.transcribe(audioBlob, filename);
      setIsTranscribing(false);

      if (transcribedText && transcribedText.trim()) {
        await handleSend(transcribedText);
      } else {
        setMessages((prev) => [
          ...prev,
          {
            id: Date.now().toString(),
            role: 'assistant',
            text: "I couldn't hear any speech in that recording. Please try speaking again or type your message.",
            isError: true,
            time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          },
        ]);
      }
    } catch (err) {
      setIsTranscribing(false);
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now().toString(),
          role: 'assistant',
          text: err.response?.data?.detail || 'Could not transcribe voice input. Please try again.',
          isError: true,
          time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        },
      ]);
    }
  };

  // ==========================================
  // 3. Main Chat Send Flow
  // ==========================================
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
      const assistantMsgId = (Date.now() + 1).toString();
      const assistantMsg = {
        id: assistantMsgId,
        role: 'assistant',
        text: data.response || "I couldn't process your request.",
        docs: data.docs || [],
        metadata: data.metadata || {},
        time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      };
      setMessages((prev) => [...prev, assistantMsg]);

      if (autoSpeak && data.response) {
        handleSpeak(assistantMsgId, data.response);
      }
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

  const isBusy = isLoading || isTranscribing;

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
                  Voice-Enabled RAG • PGVector
                </p>
              </div>
            </div>

            <div className="flex items-center gap-1.5">
              {/* Auto-Speak Toggle */}
              <button
                type="button"
                onClick={() => {
                  const next = !autoSpeak;
                  setAutoSpeak(next);
                  if (!next) stopCurrentAudio();
                }}
                title={autoSpeak ? 'Auto-Speak Replies: ON' : 'Auto-Speak Replies: OFF'}
                aria-label="Toggle auto-speak replies"
                className={`flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-medium transition-colors ${
                  autoSpeak
                    ? 'bg-primary/15 text-primary'
                    : 'text-on-surface-variant hover:bg-surface-container'
                }`}
              >
                <span className="material-symbols-outlined text-[16px]">
                  {autoSpeak ? 'volume_up' : 'volume_off'}
                </span>
                <span>{autoSpeak ? 'Voice On' : 'Muted'}</span>
              </button>

              <button
                type="button"
                onClick={() => setIsOpen(false)}
                className="p-1 rounded-full text-on-surface-variant hover:text-on-surface hover:bg-surface-container transition-colors"
                aria-label="Close chat"
              >
                <span className="material-symbols-outlined text-[20px]">close</span>
              </button>
            </div>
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

                  {/* Read Aloud / Stop Speaking TTS Control */}
                  {msg.role === 'assistant' && !msg.isError && (
                    <div className="mt-2 pt-2 border-t border-surface-container-high/40 flex items-center justify-between gap-3">
                      <button
                        type="button"
                        onClick={() => handleSpeak(msg.id, msg.text)}
                        disabled={loadingTtsId === msg.id}
                        className="flex items-center gap-1 text-[11px] text-primary hover:underline font-semibold disabled:opacity-60"
                      >
                        <span className="material-symbols-outlined text-[15px]">
                          {loadingTtsId === msg.id
                            ? 'hourglass_top'
                            : playingMsgId === msg.id
                            ? 'stop_circle'
                            : 'volume_up'}
                        </span>
                        <span>
                          {loadingTtsId === msg.id
                            ? 'Generating voice...'
                            : playingMsgId === msg.id
                            ? 'Stop Speaking'
                            : 'Read Aloud'}
                        </span>
                      </button>

                      {playingMsgId === msg.id && (
                        <span className="text-[10px] text-emerald-500 font-medium animate-pulse">
                          Speaking...
                        </span>
                      )}
                    </div>
                  )}
                </div>
                <span className="text-[10px] text-on-surface-variant/70 mt-1 px-1">
                  {msg.time}
                </span>
              </div>
            ))}

            {/* Transcribing / Searching loading indicator */}
            {(isTranscribing || isLoading) && (
              <div className="flex items-start">
                <div className="bg-surface-container-lowest border border-surface-container-high/60 rounded-2xl rounded-tl-xs px-4 py-3 shadow-sm flex items-center gap-1.5">
                  <span className="text-[11px] text-on-surface-variant font-medium mr-1">
                    {isTranscribing ? 'Transcribing voice' : 'Searching tasks'}
                  </span>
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
                disabled={isBusy || isRecording}
                className="whitespace-nowrap px-2.5 py-1 rounded-full bg-surface-container-low hover:bg-surface-container text-on-surface-variant text-[11px] border border-surface-container-high/50 transition-colors disabled:opacity-50"
              >
                {prompt}
              </button>
            ))}
          </div>

          {/* Recording Banner */}
          {isRecording && (
            <div className="px-4 py-2.5 bg-red-500/10 border-t border-red-500/20 flex items-center justify-between">
              <div className="flex items-center gap-2 text-red-600 dark:text-red-400 text-xs font-semibold">
                <span className="w-2.5 h-2.5 rounded-full bg-red-500 animate-ping" />
                <span>Listening... ({recordingSeconds}s)</span>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => stopRecording(true)}
                  className="px-2.5 py-1 rounded-full text-xs font-medium text-on-surface-variant hover:bg-surface-container transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={() => stopRecording(false)}
                  className="px-3 py-1 bg-red-600 text-white rounded-full text-xs font-bold shadow hover:bg-red-700 transition-colors"
                >
                  Send Voice
                </button>
              </div>
            </div>
          )}

          {/* Input Box */}
          <div className="p-3 bg-surface-container-lowest border-t border-surface-container-high flex items-center gap-2">
            {/* Microphone Button */}
            <button
              type="button"
              onClick={() => (isRecording ? stopRecording(false) : startRecording())}
              disabled={isBusy}
              title={isRecording ? 'Stop & Send Voice' : 'Speak Message'}
              aria-label={isRecording ? 'Stop recording' : 'Start voice input'}
              className={`w-9 h-9 rounded-full flex items-center justify-center transition-all shrink-0 disabled:opacity-40 ${
                isRecording
                  ? 'bg-red-600 text-white animate-pulse shadow-md'
                  : 'bg-surface-container-low text-primary hover:bg-surface-container border border-surface-container-high'
              }`}
            >
              <span className="material-symbols-outlined text-[18px]">
                {isRecording ? 'stop' : 'mic'}
              </span>
            </button>

            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={isRecording ? 'Listening to your voice...' : 'Type or tap mic to speak...'}
              disabled={isBusy || isRecording}
              className="flex-1 bg-surface-container-low text-on-surface text-xs rounded-full px-4 py-2.5 border border-surface-container-high focus:outline-none focus:border-primary placeholder:text-on-surface-variant/60"
            />
            <button
              type="button"
              onClick={() => handleSend()}
              disabled={!input.trim() || isBusy || isRecording}
              className="w-9 h-9 rounded-full bg-primary text-on-primary flex items-center justify-center shrink-0 disabled:opacity-40 transition-opacity active:scale-95"
              aria-label="Send message"
            >
              <span className="material-symbols-outlined text-[18px]">send</span>
            </button>
          </div>
        </div>
      )}
    </>
  );
}
