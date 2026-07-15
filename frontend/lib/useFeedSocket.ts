"use client";

import { useEffect, useRef } from "react";
import { feedSocketUrl } from "@/lib/api";
import { FeedEvent } from "@/lib/types";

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
      ws.onclose = () => {
        if (!closedByClient) retryTimer = setTimeout(connect, 3000);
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
