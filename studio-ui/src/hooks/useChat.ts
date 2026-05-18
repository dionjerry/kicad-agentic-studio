import { useCallback, useRef, useState } from "react";
import type { ChatMessage, ToolCall } from "../types";

interface UseChatOptions {
  backendUrl: string;
  projectPath?: string;
  provider?: string;
  apiKey?: string;
  model?: string;
}

export function useChat({ backendUrl, projectPath, provider, apiKey, model }: UseChatOptions) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const abortRef = useRef<boolean>(false);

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

      // Capture current messages before setState (closure captures stale state intentionally)
      const historyMessages = messages;

      setMessages((prev) => [...prev, userMsg, assistantMsg]);
      setIsStreaming(true);
      abortRef.current = false;

      const wsUrl = backendUrl.replace(/^http/, "ws").replace(/^https/, "wss");

      try {
        const ws = new WebSocket(`${wsUrl}/chat/ws`);
        wsRef.current = ws;

        ws.onopen = () => {
          // Send history + new user message to backend
          const history = historyMessages
            .filter((m) => m.content)
            .slice(-20)
            .map((m) => ({ role: m.role, content: m.content }));

          ws.send(
            JSON.stringify({
              type: "message",
              messages: [...history, { role: "user", content }],
              project_path: projectPath ?? null,
              provider: provider ?? "claude",
              api_key: apiKey ?? "",
              model: model ?? "claude-sonnet-4-6",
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
                result: {},
              };
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? { ...m, toolCalls: [...(m.toolCalls ?? []), newTc] }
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
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? {
                        ...m,
                        toolCalls: (m.toolCalls ?? []).map((tc) =>
                          tc.id === data.id ? { ...tc, result: parsedResult } : tc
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
    [backendUrl, isStreaming, messages, projectPath, provider, apiKey, model]
  );

  const stop = useCallback(() => {
    abortRef.current = true;
    wsRef.current?.close();
    setIsStreaming(false);
  }, []);

  const clear = useCallback(() => {
    setMessages([]);
    setError(null);
  }, []);

  return { messages, isStreaming, error, sendMessage, stop, clear };
}
