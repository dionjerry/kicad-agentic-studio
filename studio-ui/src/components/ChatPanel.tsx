import { useEffect, useRef, useState } from "react";
import { Send, Square, Trash2, Cpu } from "lucide-react";
import clsx from "clsx";
import type { ChatMessage } from "../types";

interface ChatPanelProps {
  messages: ChatMessage[];
  isStreaming: boolean;
  error: string | null;
  onSend: (message: string) => void;
  onStop: () => void;
  onClear: () => void;
}

function MessageBubble({ message }: { message: ChatMessage }) {
  const isUser = message.role === "user";
  return (
    <div className={clsx("flex gap-3 px-4 py-3", isUser ? "flex-row-reverse" : "flex-row")}>
      <div
        className={clsx(
          "w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold shrink-0 mt-0.5",
          isUser
            ? "bg-indigo-600 text-white"
            : "bg-zinc-700 text-zinc-300"
        )}
      >
        {isUser ? "U" : <Cpu size={14} />}
      </div>
      <div
        className={clsx(
          "max-w-[85%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed",
          isUser
            ? "bg-indigo-600 text-white rounded-tr-sm"
            : "bg-zinc-800 text-zinc-100 rounded-tl-sm"
        )}
      >
        {message.content || (
          <span className="text-zinc-500 italic">Thinking…</span>
        )}
        {message.toolCalls && message.toolCalls.length > 0 && (
          <div className="mt-2 space-y-1">
            {message.toolCalls.map((tc, i) => (
              <div key={i} className="text-xs bg-zinc-900 rounded px-2 py-1 text-indigo-400 font-mono">
                ⚙ {tc.name}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export function ChatPanel({ messages, isStreaming, error, onSend, onStop, onClear }: ChatPanelProps) {
  const [input, setInput] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  function handleSend() {
    const trimmed = input.trim();
    if (!trimmed || isStreaming) return;
    setInput("");
    onSend(trimmed);
    setTimeout(() => textareaRef.current?.focus(), 0);
  }

  function handleKeyDown(e: React.KeyboardEvent) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }

  const isEmpty = messages.length === 0;

  return (
    <div className="flex flex-col h-full bg-[#141820]">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-zinc-800">
        <span className="text-sm font-semibold text-zinc-300">Chat</span>
        {messages.length > 0 && (
          <button
            onClick={onClear}
            className="text-zinc-600 hover:text-zinc-400 transition-colors"
            title="Clear chat"
          >
            <Trash2 size={14} />
          </button>
        )}
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto">
        {isEmpty ? (
          <div className="flex flex-col items-center justify-center h-full gap-3 text-center px-6">
            <div className="w-12 h-12 rounded-2xl bg-indigo-600/20 flex items-center justify-center">
              <Cpu size={24} className="text-indigo-400" />
            </div>
            <div>
              <p className="text-zinc-300 font-medium">KiCad Agentic Studio</p>
              <p className="text-zinc-600 text-xs mt-1">
                Describe the circuit you want to design
              </p>
            </div>
            <div className="flex flex-col gap-2 w-full mt-2">
              {[
                "Design me an LED blinker with a 555 timer",
                "Create a 3.3V power supply from 5V input",
                "Add an ESP32 with BME280 temperature sensor",
              ].map((prompt) => (
                <button
                  key={prompt}
                  onClick={() => onSend(prompt)}
                  className="text-left text-xs text-zinc-400 bg-zinc-800/60 hover:bg-zinc-800 rounded-lg px-3 py-2 transition-colors"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="py-2">
            {messages.map((m) => (
              <MessageBubble key={m.id} message={m} />
            ))}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      {/* Error */}
      {error && (
        <div className="mx-4 mb-2 px-3 py-2 bg-red-900/30 border border-red-800 rounded-lg text-xs text-red-400">
          {error}
        </div>
      )}

      {/* Input */}
      <div className="px-4 pb-4 pt-2 border-t border-zinc-800">
        <div className="flex gap-2 items-end">
          <textarea
            ref={textareaRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Describe your circuit…"
            rows={1}
            className="flex-1 bg-zinc-800 border border-zinc-700 rounded-xl px-3 py-2.5 text-sm text-zinc-100 placeholder-zinc-600 resize-none focus:outline-none focus:border-indigo-500 transition-colors"
            style={{ minHeight: "40px", maxHeight: "120px" }}
          />
          <button
            onClick={isStreaming ? onStop : handleSend}
            disabled={!isStreaming && !input.trim()}
            className={clsx(
              "w-9 h-9 rounded-xl flex items-center justify-center transition-colors shrink-0",
              isStreaming
                ? "bg-red-600 hover:bg-red-500 text-white"
                : input.trim()
                ? "bg-indigo-600 hover:bg-indigo-500 text-white"
                : "bg-zinc-800 text-zinc-600 cursor-not-allowed"
            )}
          >
            {isStreaming ? <Square size={14} /> : <Send size={14} />}
          </button>
        </div>
        <p className="text-zinc-700 text-xs mt-1.5 text-center">
          Enter to send · Shift+Enter for newline
        </p>
      </div>
    </div>
  );
}
