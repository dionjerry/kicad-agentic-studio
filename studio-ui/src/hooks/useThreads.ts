import { useState, useCallback } from "react";
import type { ChatMessage } from "../types";

export interface Thread {
  id: string;
  name: string;
  createdAt: number;
  updatedAt: number;
}

const THREADS_KEY = "kicad-studio:threads";
const msgKey = (id: string) => `kicad-studio:messages:${id}`;

function loadThreads(): Thread[] {
  try {
    return JSON.parse(localStorage.getItem(THREADS_KEY) ?? "[]") as Thread[];
  } catch {
    return [];
  }
}

export function loadMessages(threadId: string): ChatMessage[] {
  try {
    return JSON.parse(localStorage.getItem(msgKey(threadId)) ?? "[]") as ChatMessage[];
  } catch {
    return [];
  }
}

export function saveMessages(threadId: string, messages: ChatMessage[]) {
  localStorage.setItem(msgKey(threadId), JSON.stringify(messages));
}

function persistThreads(threads: Thread[]) {
  localStorage.setItem(THREADS_KEY, JSON.stringify(threads));
}

function makeThread(): Thread {
  return { id: crypto.randomUUID(), name: "New chat", createdAt: Date.now(), updatedAt: Date.now() };
}

export function useThreads() {
  const [threads, setThreads] = useState<Thread[]>(() => {
    const saved = loadThreads();
    if (saved.length > 0) return saved;
    const t = makeThread();
    persistThreads([t]);
    return [t];
  });

  const [activeId, setActiveId] = useState<string>(() => {
    const saved = loadThreads();
    return saved[0]?.id ?? makeThread().id;
  });

  const createThread = useCallback((): string => {
    const t = makeThread();
    setThreads((prev) => {
      const updated = [t, ...prev];
      persistThreads(updated);
      return updated;
    });
    setActiveId(t.id);
    return t.id;
  }, []);

  const deleteThread = useCallback((id: string) => {
    localStorage.removeItem(msgKey(id));
    setThreads((prev) => {
      let updated = prev.filter((t) => t.id !== id);
      if (updated.length === 0) {
        const t = makeThread();
        updated = [t];
      }
      persistThreads(updated);
      setActiveId((cur) => (cur === id ? updated[0].id : cur));
      return updated;
    });
  }, []);

  const renameThread = useCallback((id: string, name: string) => {
    setThreads((prev) => {
      const updated = prev.map((t) =>
        t.id === id ? { ...t, name, updatedAt: Date.now() } : t
      );
      persistThreads(updated);
      return updated;
    });
  }, []);

  const touchThread = useCallback((id: string) => {
    setThreads((prev) => {
      const updated = prev.map((t) =>
        t.id === id ? { ...t, updatedAt: Date.now() } : t
      );
      persistThreads(updated);
      return updated;
    });
  }, []);

  return {
    threads,
    activeId,
    activeThread: threads.find((t) => t.id === activeId) ?? threads[0],
    switchThread: setActiveId,
    createThread,
    deleteThread,
    renameThread,
    touchThread,
  };
}
