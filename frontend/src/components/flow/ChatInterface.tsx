"use client";

import { AlertTriangle, Send } from "lucide-react";
import { useState } from "react";
import { useFLOW } from "@/hooks/useFLOW";
import { GlobePackets } from "@/components/flow/GlobePackets";
import { TypingStream } from "@/components/flow/TypingStream";

interface ChatEntry {
  role: "user" | "assistant";
  content: string;
  ai_status?: string;
}

export function ChatInterface() {
  const { sendMessage, loading, error } = useFLOW();
  const [messages, setMessages] = useState<ChatEntry[]>([]);
  const [input, setInput] = useState("");
  const [typingMessage, setTypingMessage] = useState<string | null>(null);

  const handleSend = async () => {
    const text = input.trim();
    if (!text || loading) return;

    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: text }]);
    setTypingMessage("FLOW is thinking…");

    const result = await sendMessage(text);
    setTypingMessage(null);

    if (!result) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: "Could not reach FLOW. Is the backend running?",
          ai_status: "unavailable",
        },
      ]);
      return;
    }

    const reply =
      result.ai_status === "ok" && result.ai_summary
        ? result.ai_summary
        : result.response ||
          "AI unavailable – showing data only. Check the dashboard pages for the latest numbers.";

    setMessages((prev) => [
      ...prev,
      {
        role: "assistant",
        content: reply,
        ai_status: result.ai_status,
      },
    ]);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div className="flex flex-col h-full">
      {/* Globe visualization when FLOW is thinking */}
      {loading && (
        <div className="mb-4 flex justify-center">
          <GlobePackets />
        </div>
      )}

      <div className="flex-1 overflow-y-auto space-y-3 mb-4">
        {messages.length === 0 && !typingMessage && (
          <div className="text-center py-8">
            <p className="text-flow-muted text-sm mb-4">Ask FLOW anything…</p>
            <div className="flex flex-wrap justify-center gap-2">
              {["List new jobs", "Any signals?", "What is the status of my applications?"].map(
                (s) => (
                  <button
                    key={s}
                    onClick={() => {
                      setInput(s);
                    }}
                    className="px-3 py-1.5 text-xs rounded-full border border-flow-border/60 bg-flow-surface/40 text-flow-muted hover:text-flow-text hover:border-flow-navy-3/40 hover:bg-flow-navy/10 transition-all"
                  >
                    {s}
                  </button>
                )
              )}
            </div>
          </div>
        )}

        {messages.map((msg, i) => (
          <div
            key={i}
            className={`p-3 rounded-xl ${
              msg.role === "user"
                ? "bg-flow-navy/20 text-flow-text ml-8"
                : "bg-flow-surface/60 backdrop-blur-xs border border-flow-border/40 text-flow-text mr-8"
            } animate-fade-in-up`}
            style={{ animationDelay: `${i * 50}ms` }}
          >
            <p className="whitespace-pre-wrap">{msg.content}</p>

            {msg.role === "assistant" &&
              msg.ai_status &&
              msg.ai_status !== "ok" && (
                <p className="mt-2 text-xs text-flow-yellow flex items-center gap-1">
                  <AlertTriangle className="w-3 h-3" />
                  AI unavailable – showing data only
                </p>
              )}
          </div>
        ))}

        {typingMessage && (
          <div className="p-3 rounded-xl bg-flow-surface/60 backdrop-blur-xs border border-flow-border/40 mr-8">
            <div className="flex items-center gap-3">
              <div className="w-2 h-2 rounded-full bg-flow-navy-3 animate-pulse" />
              <span className="text-flow-muted text-sm">{typingMessage}</span>
            </div>
          </div>
        )}
      </div>

      {error && <p className="text-xs text-flow-red mb-2">{error}</p>}

      <div className="flex gap-2">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask FLOW…"
          disabled={loading}
          className="flex-1 bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-lg px-4 py-2 text-flow-text placeholder:text-flow-muted focus:outline-none focus:border-flow-navy-3 focus:ring-1 focus:ring-flow-navy-3/30 disabled:opacity-50 transition-colors"
        />
        <button
          onClick={handleSend}
          disabled={loading || !input.trim()}
          className="bg-gradient-navy text-white p-2 rounded-lg hover:opacity-90 disabled:opacity-50 transition-opacity shadow-navy-glow-sm"
        >
          <Send className="w-5 h-5" />
        </button>
      </div>
    </div>
  );
}
