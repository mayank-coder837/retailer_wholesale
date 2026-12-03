import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";

import { useApi } from "@/api/use-api";
import { errorCode, unwrap } from "@/routes/catalog/queries";
import type { PosSaleIn } from "@/routes/pos/queries";

/**
 * Sales rung up while the branch PC cannot be reached. Each one is kept on this PC with the Idempotency-Key it was
 * rung with, so sending it again (when the connection is back) can never ring it twice. A sale the server refuses
 * for a reason (not a lost connection) stays in the list marked with the reason, for the cashier to look at.
 */
export type QueuedSale = {
  key: string;
  body: PosSaleIn;
  at: string;
  /** What the cashier saw as the total, for the list. */
  total: string;
  /** The server's error code when it refused the sale. */
  failed?: string;
};

const storageKey = (shiftId: string) => `smartbiz.till.queue.${shiftId}`;

export function loadQueue(shiftId: string): QueuedSale[] {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(storageKey(shiftId)) ?? "[]");
    return Array.isArray(parsed) ? (parsed as QueuedSale[]) : [];
  } catch {
    return [];
  }
}

function saveQueue(shiftId: string, items: QueuedSale[]): void {
  try {
    if (items.length === 0) localStorage.removeItem(storageKey(shiftId));
    else localStorage.setItem(storageKey(shiftId), JSON.stringify(items));
  } catch {
    // Private mode or a full disk: the queue then lasts only until the page is closed.
  }
}

/** fetch rejects with a TypeError when the server cannot be reached; a refusal comes back as an answer. */
export function isUnreachable(error: unknown): boolean {
  return error instanceof TypeError;
}

export type OfflineQueue = {
  items: QueuedSale[];
  /** Sales still to be sent (not counting the refused ones). */
  waiting: number;
  enqueue: (sale: QueuedSale) => void;
  discard: (key: string) => void;
  /** Tries to send the waiting sales now, oldest first; stops at the first one that cannot be reached. */
  flush: () => Promise<void>;
};

const RETRY_MS = 30_000;

export function useOfflineQueue(shiftId: string): OfflineQueue {
  const api = useApi();
  const queryClient = useQueryClient();
  const [items, setItems] = useState<QueuedSale[]>(() => loadQueue(shiftId));
  const latest = useRef(items);
  const busy = useRef(false);

  const update = useCallback(
    (change: (current: QueuedSale[]) => QueuedSale[]) => {
      latest.current = change(latest.current);
      setItems(latest.current);
      saveQueue(shiftId, latest.current);
    },
    [shiftId],
  );

  const flush = useCallback(async () => {
    if (busy.current) return;
    busy.current = true;
    let sent = false;
    try {
      for (const item of latest.current.filter((i) => !i.failed)) {
        try {
          unwrap(await api.POST("/pos/sales", { body: item.body, headers: { "Idempotency-Key": item.key } }));
          update((c) => c.filter((x) => x.key !== item.key));
          sent = true;
        } catch (error) {
          if (isUnreachable(error)) break;
          update((c) => c.map((x) => (x.key === item.key ? { ...x, failed: errorCode(error) } : x)));
        }
      }
    } finally {
      busy.current = false;
    }
    if (sent) {
      void queryClient.invalidateQueries({ queryKey: ["pos", "shift"] });
      void queryClient.invalidateQueries({ queryKey: ["stock"] });
    }
  }, [api, queryClient, update]);

  const waiting = items.filter((i) => !i.failed).length;

  // Sales left over from before (a reload, a restart) are sent as soon as the till opens.
  useEffect(() => {
    if (latest.current.some((i) => !i.failed)) void flush();
  }, [flush]);

  // While sales are waiting, try again every half minute and whenever the browser says it is back online.
  const hasWaiting = waiting > 0;
  useEffect(() => {
    if (!hasWaiting) return;
    const timer = window.setInterval(() => void flush(), RETRY_MS);
    const onOnline = () => void flush();
    window.addEventListener("online", onOnline);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("online", onOnline);
    };
  }, [hasWaiting, flush]);

  return {
    items,
    waiting,
    enqueue: (sale) => update((c) => [...c, sale]),
    discard: (key) => update((c) => c.filter((x) => x.key !== key)),
    flush,
  };
}
