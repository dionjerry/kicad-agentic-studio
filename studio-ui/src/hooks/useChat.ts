import { useCallback, useEffect, useRef, useState } from "react";
import type { ChatMessage, ToolCall } from "../types";
import { loadMessages, saveMessages } from "./useThreads";

interface UseChatOptions {
  backendUrl: string;
  projectPath?: string;
  provider?: string;
  apiKey?: string;
  model?: string;
  threadId: string;
  mode?: string;
  onRenameThread?: (name: string) => void;
  onTouchThread?: () => void;
}

export function useChat({
  backendUrl,
  projectPath,
  provider,
  apiKey,
  model,
  threadId,
  mode,
  onRenameThread,
  onTouchThread,
}: UseChatOptions) {
  const [messages, setMessages] = useState<ChatMessage[]>(() => loadMessages(threadId));
  const [isStreaming, setIsStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const abortRef = useRef<boolean>(false);
  const namedRef = useRef<boolean>(false);

  // Reload messages when thread switches
  useEffect(() => {
    setMessages(loadMessages(threadId));
    setIsStreaming(false);
    setError(null);
    namedRef.current = false;
  }, [threadId]);

  // Persist messages to localStorage on every change
  useEffect(() => {
    saveMessages(threadId, messages);
  }, [threadId, messages]);

  const sendMessage = useCallback(
    (content: string) => {
      if (isStreaming) return;
      setError(null);

      const userMsg: ChatMessage = {
        id: crypto.randomUUID(),
        role: "user",
        content,
        timestamp: Date.now(),
      };

      const assistantId = crypto.randomUUID();
      const assistantMsg: ChatMessage = {
        id: assistantId,
        role: "assistant",
        content: "",
        timestamp: Date.now(),
        toolCalls: [],
      };

      // Auto-name the thread from the first user message
      if (!namedRef.current && onRenameThread) {
        namedRef.current = true;
        onRenameThread(content.slice(0, 48) + (content.length > 48 ? "…" : ""));
      }

      // Snapshot history before adding new messages
      const history = messages
        .filter((m) => m.content)
        .slice(-20)
        .map((m) => ({ role: m.role, content: m.content }));

      setMessages((prev) => [...prev, userMsg, assistantMsg]);
      setIsStreaming(true);
      abortRef.current = false;
      onTouchThread?.();

      const wsUrl = backendUrl.replace(/^http/, "ws").replace(/^https/, "wss");

      try {
        const ws = new WebSocket(`${wsUrl}/chat/ws`);
        wsRef.current = ws;

        ws.onopen = () => {
          ws.send(
            JSON.stringify({
              type: "message",
              messages: [...history, { role: "user", content }],
              project_path: projectPath ?? null,
              provider: provider ?? "claude",
              api_key: apiKey ?? "",
              model: model ?? "claude-sonnet-4-6",
              mode: mode ?? "build",
            })
          );
        };

        ws.onmessage = (event) => {
          if (abortRef.current) {
            ws.close();
            return;
          }
          try {
            const data = JSON.parse(event.data as string) as {
              type: string;
              content?: string;
              name?: string;
              id?: string;
              result?: string;
              message?: string;
              args?: Record<string, unknown>;
            };

            if (data.type === "thinking" && data.content) {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? { ...m, thinking: (m.thinking ?? "") + data.content! }
                    : m
                )
              );
            } else if (data.type === "text" && data.content) {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId ? { ...m, content: m.content + data.content! } : m
                )
              );
            } else if (data.type === "tool_call" && data.name) {
              const newTc: ToolCall = {
                id: data.id ?? crypto.randomUUID(),
                name: data.name,
                status: "pending",
                result: {},
              };
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? { ...m, toolCalls: [...(m.toolCalls ?? []), newTc] }
                    : m
                )
              );
            } else if (data.type === "tool_executing" && data.id) {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? {
                        ...m,
                        toolCalls: (m.toolCalls ?? []).map((tc) =>
                          tc.id === data.id ? { ...tc, status: "executing" as const } : tc
                        ),
                      }
                    : m
                )
              );
            } else if (data.type === "tool_result" && data.id) {
              let parsedResult: Record<string, unknown> = {};
              try {
                parsedResult = JSON.parse(data.result ?? "{}") as Record<string, unknown>;
              } catch {
                parsedResult = { text: data.result ?? "" };
              }
              // Merge tool input args so schematic_path / pcb_path are visible
              // even when the tool result doesn't echo them back.
              if (data.args && typeof data.args === "object") {
                parsedResult = { ...(data.args as Record<string, unknown>), ...parsedResult };
              }
              const isError = (data.result ?? "").startsWith("Tool error:");
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? {
                        ...m,
                        toolCalls: (m.toolCalls ?? []).map((tc) =>
                          tc.id === data.id
                            ? {
                                ...tc,
                                status: isError ? ("error" as const) : ("done" as const),
                                result: parsedResult,
                              }
                            : tc
                        ),
                      }
                    : m
                )
              );
            } else if (data.type === "done") {
              setIsStreaming(false);
              ws.close();
            } else if (data.type === "error") {
              setError(data.message ?? "Unknown error from backend");
              setIsStreaming(false);
              ws.close();
            }
          } catch {
            // non-JSON frame, ignore
          }
        };

        ws.onerror = () => {
          setError("Connection to agent backend failed. Is it running on " + backendUrl + "?");
          setIsStreaming(false);
        };

        ws.onclose = () => {
          setIsStreaming(false);
        };
      } catch {
        setError("Failed to connect to agent backend.");
        setIsStreaming(false);
      }
    },
    [backendUrl, isStreaming, projectPath, provider, apiKey, model, onRenameThread, onTouchThread]
  );

  const stop = useCallback(() => {
    abortRef.current = true;
    wsRef.current?.close();
    setIsStreaming(false);
  }, []);

  const clear = useCallback(() => {
    setMessages([]);
    setError(null);
    saveMessages(threadId, []);
  }, [threadId]);

  return { messages, isStreaming, error, sendMessage, stop, clear };
}
