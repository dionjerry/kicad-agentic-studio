import { useEffect, useRef, useState } from "react";
import { Send, Square, Trash2, Bot, Zap, Brain, ChevronDown } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import { cn } from "@/lib/utils";
import type { ChatMessage } from "../types";

const SUGGESTED = [
  "Design an LED blinker with a 555 timer",
  "Create a 3.3V LDO power supply from 5V",
  "Add ESP32 with BME280 temperature sensor",
];

function ThinkingBlock({ thinking, isStreaming }: { thinking: string; isStreaming: boolean }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="mb-1.5">
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors group"
      >
        {isStreaming ? (
          <div className="w-3 h-3 border border-primary border-t-transparent rounded-full animate-spin" />
        ) : (
          <Brain size={11} className="text-primary/60" />
        )}
        <span className={isStreaming ? "animate-pulse" : ""}>
          {isStreaming ? "Thinking…" : "Thought"}
        </span>
        {!isStreaming && (
          <ChevronDown
            size={11}
            className={cn("transition-transform duration-200", open && "rotate-180")}
          />
        )}
      </button>

      {open && !isStreaming && (
        <div className="mt-1.5 text-xs text-muted-foreground bg-muted/40 border border-border/50 rounded-lg px-3 py-2.5 font-mono whitespace-pre-wrap leading-relaxed max-h-60 overflow-y-auto">
          {thinking}
        </div>
      )}
    </div>
  );
}

function MessageBubble({ message, isStreaming }: { message: ChatMessage; isStreaming: boolean }) {
  const isUser = message.role === "user";
  const isThinking = !isUser && !message.content && !!message.thinking;
  const stillStreaming = isStreaming && message.id === message.id; // will be narrowed by parent

  return (
    <div className={cn("flex gap-2.5 px-4 py-2", isUser ? "flex-row-reverse" : "flex-row")}>
      <div
        className={cn(
          "w-7 h-7 rounded-full flex items-center justify-center shrink-0 mt-0.5 text-xs font-semibold",
          isUser ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground"
        )}
      >
        {isUser ? "U" : <Bot size={13} />}
      </div>

      <div className="max-w-[84%]">
        {/* Thinking section — only for assistant messages */}
        {!isUser && message.thinking && (
          <ThinkingBlock thinking={message.thinking} isStreaming={isThinking && stillStreaming} />
        )}

        {/* Main bubble */}
        <div
          className={cn(
            "rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed",
            isUser
              ? "bg-primary text-primary-foreground rounded-tr-sm"
              : "bg-muted text-foreground rounded-tl-sm"
          )}
        >
          {message.content || (
            <span className="text-muted-foreground italic text-xs">
              {message.thinking ? "Writing response…" : "Thinking…"}
            </span>
          )}
          {message.toolCalls && message.toolCalls.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1">
              {message.toolCalls.map((tc, i) => (
                <Badge key={i} variant="secondary" className="text-xs font-mono gap-1">
                  <Zap size={10} />
                  {tc.name}
                </Badge>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

interface ChatPanelProps {
  messages: ChatMessage[];
  isStreaming: boolean;
  error: string | null;
  onSend: (msg: string) => void;
  onStop: () => void;
  onClear: () => void;
}

export function ChatPanel({ messages, isStreaming, error, onSend, onStop, onClear }: ChatPanelProps) {
  const [input, setInput] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  function handleSend() {
    const text = input.trim();
    if (!text || isStreaming) return;
    setInput("");
    onSend(text);
    setTimeout(() => textareaRef.current?.focus(), 0);
  }

  function handleKey(e: React.KeyboardEvent) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }

  const lastMsgId = messages.length > 0 ? messages[messages.length - 1].id : null;

  return (
    <div className="flex flex-col h-full bg-sidebar">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3">
        <span className="text-sm font-semibold">Chat</span>
        {messages.length > 0 && (
          <Button
            variant="ghost"
            size="icon"
            className="h-6 w-6 text-muted-foreground"
            onClick={onClear}
          >
            <Trash2 size={13} />
          </Button>
        )}
      </div>
      <Separator />

      {/* Messages */}
      <ScrollArea className="flex-1">
        {messages.length === 0 ? (
          <div className="flex flex-col items-center justify-center min-h-64 gap-4 px-4 py-8 text-center">
            <div className="w-12 h-12 rounded-2xl bg-primary/15 flex items-center justify-center">
              <Bot size={22} className="text-primary" />
            </div>
            <div>
              <p className="font-medium text-sm">KiCad Agentic Studio</p>
              <p className="text-muted-foreground text-xs mt-1">Describe the circuit you want</p>
            </div>
            <div className="w-full space-y-2 mt-1">
              {SUGGESTED.map((s) => (
                <button
                  key={s}
                  onClick={() => onSend(s)}
                  className="w-full text-left text-xs text-muted-foreground bg-muted/50 hover:bg-muted rounded-lg px-3 py-2 transition-colors"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="py-2">
            {messages.map((m) => (
              <MessageBubble
                key={m.id}
                message={m}
                isStreaming={isStreaming && m.id === lastMsgId}
              />
            ))}
            <div ref={bottomRef} />
          </div>
        )}
      </ScrollArea>

      {/* Error */}
      {error && (
        <div className="mx-3 mb-2 px-3 py-2 rounded-lg bg-destructive/10 border border-destructive/20 text-destructive text-xs">
          {error}
        </div>
      )}

      <Separator />
      {/* Input */}
      <div className="p-3 space-y-2">
        <Textarea
          ref={textareaRef}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKey}
          placeholder="Describe your circuit…"
          rows={2}
          className="resize-none text-sm min-h-15 max-h-30 bg-muted/50 border-border"
        />
        <div className="flex items-center justify-between">
          <span className="text-muted-foreground text-xs">⏎ send · ⇧⏎ newline</span>
          <Button
            size="sm"
            variant={isStreaming ? "destructive" : "default"}
            onClick={isStreaming ? onStop : handleSend}
            disabled={!isStreaming && !input.trim()}
            className="h-7 px-3 text-xs gap-1.5"
          >
            {isStreaming ? (
              <>
                <Square size={11} /> Stop
              </>
            ) : (
              <>
                <Send size={11} /> Send
              </>
            )}
          </Button>
        </div>
      </div>
    </div>
  );
}
