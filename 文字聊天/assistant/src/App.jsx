import { useState, useRef, useEffect } from 'react';

/* ============ 內聯 SVG 圖示（無外部依賴） ============ */
const S = ({ d, className = '', filled = false, ...p }) => (
  <svg viewBox="0 0 24 24" className={`w-5 h-5 ${className}`}
       fill={filled ? 'currentColor' : 'none'} stroke="currentColor"
       strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" {...p}>
    {d}
  </svg>
);

const IconSpark = (p) => <S {...p} filled d={<path d="M12 3l1.7 4.3L18 9l-4.3 1.7L12 15l-1.7-4.3L6 9l4.3-1.7z" />} />;
const IconMic = (p) => <S {...p} d={<><path d="M12 2a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"/><path d="M19 10v1a7 7 0 0 1-14 0v-1M12 18v4M9 22h6"/></>} />;
const IconImage = (p) => <S {...p} d={<><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M21 15l-5-5L5 21"/></>} />;
const IconSend = (p) => <S {...p} d={<><path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4z"/></>} />;
const IconBook = (p) => <S {...p} d={<><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></>} />;
const IconChat = (p) => <S {...p} d={<><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></>} />;
const IconGlobe = (p) => <S {...p} d={<><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a15 15 0 0 1 0 18M12 3a15 15 0 0 0 0 18"/></>} />;
const IconMoon = (p) => <S {...p} d={<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>} />;

/* ============ 來源標籤 ============ */
const SOURCE_MAP = {
  knowledge_base: 'Local knowledge base',
  web: 'Web search',
};

const INITIAL = [{
  id: 0, role: 'assistant',
  text: "Hi, I'm your AI study assistant. Tell me a question or a concept you don't understand, and I'll walk you through it.",
  source: null,
}];

/* ============ 主元件 ============ */
export default function App() {
  const [tab, setTab] = useState('assistant');
  const [messages, setMessages] = useState(INITIAL);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [history, setHistory] = useState([]);   // 送給後端的對話歷史（不含當前訊息）
  const scrollRef = useRef(null);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages, loading]);

  async function send(text) {
    const value = (text ?? input).trim();
    if (!value || loading) return;

    setMessages((m) => [...m, { id: Date.now(), role: 'user', text: value }]);
    setInput('');
    setLoading(true);

    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: value, history: history, role: 'student', loc: {} }),
      });
      const data = await res.json();

      if (data && data.ok) {
        const reply = data.data.reply;
        const used = data.data.used;   // 'knowledge_base' | 'web' | 'image' | 'none'
        setMessages((m) => [...m, {
          id: Date.now() + 1, role: 'assistant', text: reply,
          source: SOURCE_MAP[used] || null,
        }]);
        setHistory((h) => [...h, { role: 'user', content: value }, { role: 'assistant', content: reply }]);
      } else {
        setMessages((m) => [...m, {
          id: Date.now() + 1, role: 'assistant',
          text: (data && data.error) || 'Something went wrong. Please try again.',
          source: null,
        }]);
      }
    } catch (e) {
      setMessages((m) => [...m, {
        id: Date.now() + 1, role: 'assistant',
        text: 'Could not reach the server. Make sure the Flask backend is running on port 8000.',
        source: null,
      }]);
    } finally {
      setLoading(false);
    }
  }

  const TABS = [
    { key: 'assistant', label: 'AI Study Assistant', icon: <IconChat className="w-4 h-4" /> },
    { key: 'textbook', label: 'Textbook Learning', icon: <IconBook className="w-4 h-4" /> },
  ];

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 antialiased">
      {/* ---------- 頂部：純白 + 細底線（無漸層色塊） ---------- */}
      <header className="sticky top-0 z-20 bg-white/90 backdrop-blur border-b border-slate-200">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-teal-500 to-emerald-500 text-white grid place-items-center shadow-sm">
              <IconSpark className="w-5 h-5" />
            </div>
            <div className="leading-tight">
              <div className="font-semibold tracking-tight">
                Junqiao<span className="text-teal-600">AI</span>
              </div>
              <div className="text-[11px] text-slate-400">Inclusive AI education</div>
            </div>
          </div>

          <nav className="hidden md:flex items-center gap-1">
            {['Students', 'Teachers', 'Insights'].map((n, i) => (
              <button key={n}
                className={`px-3 py-1.5 rounded-full text-sm font-medium transition-all duration-200 ${
                  i === 0 ? 'text-teal-700 bg-teal-50' : 'text-slate-500 hover:text-slate-800 hover:bg-slate-100'
                }`}>
                {n}
              </button>
            ))}
          </nav>

          <div className="flex items-center gap-1">
            <button title="Localization" className="p-2 rounded-full text-slate-500 hover:bg-slate-100 transition-all duration-200">
              <IconGlobe />
            </button>
            <button title="Toggle theme" className="p-2 rounded-full text-slate-500 hover:bg-slate-100 transition-all duration-200">
              <IconMoon />
            </button>
          </div>
        </div>
      </header>

      {/* ---------- 主卡片：白底 + 大範圍柔和陰影 ---------- */}
      <main className="max-w-4xl mx-auto px-4 sm:px-6 py-6">
        <div className="bg-white rounded-3xl shadow-xl shadow-slate-200/60 ring-1 ring-slate-200/60 overflow-hidden flex flex-col h-[calc(100vh-7rem)] min-h-[520px]">
          {/* 卡片頭：分段控制 + 標題 */}
          <div className="px-5 sm:px-7 pt-5 pb-4 border-b border-slate-100">
            <div className="inline-flex bg-slate-100 rounded-full p-1 gap-1">
              {TABS.map((t) => (
                <button key={t.key} onClick={() => setTab(t.key)}
                  className={`flex items-center gap-1.5 px-4 py-1.5 rounded-full text-sm font-medium transition-all duration-200 ${
                    tab === t.key ? 'bg-white text-teal-700 shadow-sm' : 'text-slate-500 hover:text-slate-700'
                  }`}>
                  {t.icon}
                  {t.label}
                </button>
              ))}
            </div>

            <h1 className="mt-4 text-xl font-semibold tracking-tight flex items-center gap-2">
              <span className="text-teal-600">✦</span> AI Study Assistant
            </h1>
            <p className="mt-1 text-sm text-slate-500">
              Local knowledge base first, then web search — transparent about its sources.
            </p>
          </div>

          {tab === 'assistant' ? (
            <>
              {/* 對話區 */}
              <div ref={scrollRef} className="flex-1 overflow-y-auto px-5 sm:px-7 py-6 space-y-5 bg-slate-50/40">
                {messages.map((m) =>
                  m.role === 'user' ? (
                    <div key={m.id} className="flex justify-end">
                      <div className="max-w-[75%] bg-teal-600 text-white px-4 py-2.5 rounded-2xl rounded-br-md text-[15px] leading-relaxed shadow-sm">
                        {m.text}
                      </div>
                    </div>
                  ) : (
                    <div key={m.id} className="flex items-start gap-2.5">
                      <div className="w-8 h-8 rounded-full bg-gradient-to-br from-teal-500 to-emerald-500 text-white grid place-items-center shrink-0">
                        <IconSpark className="w-4 h-4" />
                      </div>
                      <div className="max-w-[75%]">
                        <div className="bg-slate-100 text-slate-800 px-4 py-2.5 rounded-2xl rounded-tl-md text-[15px] leading-relaxed">
                          {m.text}
                        </div>
                        {m.source && (
                          <span className="inline-flex items-center gap-1 mt-1.5 text-[11px] text-slate-400">
                            <span className={`w-1.5 h-1.5 rounded-full ${m.source === 'Local knowledge base' ? 'bg-emerald-400' : 'bg-sky-400'}`} />
                            {m.source}
                          </span>
                        )}
                      </div>
                    </div>
                  )
                )}

                {/* AI 思考中骨架動畫 */}
                {loading && (
                  <div className="flex items-start gap-2.5">
                    <div className="w-8 h-8 rounded-full bg-gradient-to-br from-teal-500 to-emerald-500 text-white grid place-items-center shrink-0">
                      <IconSpark className="w-4 h-4" />
                    </div>
                    <div className="bg-slate-100 rounded-2xl rounded-tl-md px-4 py-3.5 flex items-center gap-1.5">
                      <span className="typing-dot w-2 h-2 rounded-full bg-slate-400"></span>
                      <span className="typing-dot w-2 h-2 rounded-full bg-slate-400 [animation-delay:150ms]"></span>
                      <span className="typing-dot w-2 h-2 rounded-full bg-slate-400 [animation-delay:300ms]"></span>
                    </div>
                  </div>
                )}
              </div>

              {/* 底部輸入框 */}
              <div className="px-5 sm:px-7 py-4 border-t border-slate-100 bg-white">
                <div className="flex items-end gap-2">
                  <button title="Voice input"
                    className="p-2.5 rounded-full bg-slate-100 text-slate-500 hover:bg-slate-200 hover:text-slate-700 transition-all duration-200 shrink-0">
                    <IconMic />
                  </button>
                  <button title="Image input"
                    className="p-2.5 rounded-full bg-slate-100 text-slate-500 hover:bg-slate-200 hover:text-slate-700 transition-all duration-200 shrink-0">
                    <IconImage />
                  </button>

                  <input
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && send()}
                    placeholder="Type your question…"
                    className="flex-1 min-w-0 bg-slate-50 border border-slate-200 rounded-2xl px-4 py-2.5 text-[15px] placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/30 focus:border-teal-400 focus:bg-white transition-all duration-200"
                  />

                  <button onClick={() => send()}
                    disabled={!input.trim() || loading}
                    className="p-2.5 rounded-xl bg-teal-600 text-white hover:bg-teal-700 active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed transition-all duration-200 shadow-sm shadow-teal-600/30 shrink-0">
                    <IconSend className="w-5 h-5" />
                  </button>
                </div>
                <p className="mt-2 text-[11px] text-slate-400">
                  Press Enter to send · AI answers in your preferred language
                </p>
              </div>
            </>
          ) : (
            /* 教材學習：佔位面板 */
            <div className="flex-1 grid place-items-center px-6">
              <div className="text-center">
                <IconBook className="w-10 h-10 mx-auto text-slate-300" />
                <p className="mt-3 text-slate-400 text-sm">Textbook learning panel</p>
                <p className="mt-1 text-slate-300 text-xs">Connect to /api/textbook/* here.</p>
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
