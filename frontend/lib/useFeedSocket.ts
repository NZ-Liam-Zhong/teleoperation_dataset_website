"use client";

import { useEffect, useRef } from "react";
import { clearSession, feedSocketUrl } from "@/lib/api";
import { FeedEvent } from "@/lib/types";

// Matches the close code the backend sends for a missing/invalid/expired
// token (backend/app/routers/ws.py). Reconnecting after this would just
// loop forever against the same rejected session.
const WS_AUTH_FAILED_CODE = 4401;

export function useFeedSocket(onEvent: (event: FeedEvent) => void) {
  const handlerRef = useRef(onEvent);

  useEffect(() => {
    handlerRef.current = onEvent;
  });

  useEffect(() => {
    let ws: WebSocket | null = null;
    let closedByClient = false;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;

    function connect() {
      ws = new WebSocket(feedSocketUrl());
      ws.onmessage = (msg) => {
        try {
          const event = JSON.parse(msg.data) as FeedEvent;
          handlerRef.current(event);
        } catch {
          // ignore malformed frames
        }
      };
      ws.onclose = (event) => {
        if (closedByClient) return;
        if (event.code === WS_AUTH_FAILED_CODE) {
          clearSession();
          if (typeof window !== "undefined" && window.location.pathname !== "/login") {
            window.location.href = "/login";
          }
          return;
        }
        retryTimer = setTimeout(connect, 3000);
      };
    }

    connect();

    return () => {
      closedByClient = true;
      if (retryTimer) clearTimeout(retryTimer);
      ws?.close();
    };
  }, []);
}
