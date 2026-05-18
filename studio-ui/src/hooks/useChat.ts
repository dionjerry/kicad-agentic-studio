import { useCallback, useRef, useState } from "react";
import type { ChatMessage, ToolCall } from "../types";

interface UseChatOptions {
  backendUrl: string;
  projectPath?: string;
}

export function useChat({ backendUrl, projectPath }: UseChatOptions) {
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
      setMessages((prev) => [...prev, userMsg]);

      const assistantId = crypto.randomUUID();
      const assistantMsg: ChatMessage = {
        id: assistantId,
        role: "assistant",
        content: "",
        timestamp: Date.now(),
        toolCalls: [],
      };
      setMessages((prev) => [...prev, assistantMsg]);
      setIsStreaming(true);
      abortRef.current = false;

      // Connect via WebSocket for streaming
      const wsUrl = backendUrl
        .replace(/^http/, "ws")
        .replace(/^https/, "wss");

      try {
        const ws = new WebSocket(`${wsUrl}/chat`);
        wsRef.current = ws;

        ws.onopen = () => {
          ws.send(
            JSON.stringify({
              message: content,
              projectPath,
              history: messages.slice(-10).map((m) => ({
                role: m.role,
                content: m.content,
              })),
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
              token?: string;
              tool?: ToolCall;
              error?: string;
            };

            if (data.type === "token" && data.token) {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? { ...m, content: m.content + data.token }
                    : m
                )
              );
            } else if (data.type === "tool_call" && data.tool) {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? { ...m, toolCalls: [...(m.toolCalls ?? []), data.tool!] }
                    : m
                )
              );
            } else if (data.type === "done") {
              setIsStreaming(false);
              ws.close();
            } else if (data.type === "error") {
              setError(data.error ?? "Unknown error");
              setIsStreaming(false);
              ws.close();
            }
          } catch {
            // non-JSON frame, ignore
          }
        };

        ws.onerror = () => {
          setError("Connection to agent backend failed. Is it running?");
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
    [backendUrl, isStreaming, messages, projectPath]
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
