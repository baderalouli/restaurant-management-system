import { useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { API_URL } from '../api/client';
import {
  nextBackoffMs, queryKeysForEvent, websocketUrl, type RealtimeEvent,
} from './realtime';

export type RealtimeStatus = 'connected' | 'disconnected' | 'connecting';

const LAST_EVENT_KEY = 'rms_last_event_id';

/**
 * Connexion WebSocket temps réel avec reconnexion automatique (backoff)
 * et reprise des événements manqués (resume depuis le dernier id reçu).
 * En cas d'échec, l'application continue en polling (refetchInterval des
 * écrans) : le temps réel est un accélérateur, pas une dépendance.
 */
export function useRealtime(token: string | null): RealtimeStatus {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<RealtimeStatus>('disconnected');
  const attemptRef = useRef(0);

  useEffect(() => {
    if (!token) {
      setStatus('disconnected');
      return;
    }
    let closed = false;
    let socket: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

    const invalidate = (keys: string[][]) => {
      keys.forEach((queryKey) =>
        queryClient.invalidateQueries({ queryKey }));
    };

    const connect = () => {
      if (closed) return;
      setStatus('connecting');
      socket = new WebSocket(websocketUrl(API_URL));
      socket.onopen = () => {
        socket?.send(JSON.stringify({ type: 'auth', token }));
      };
      socket.onmessage = (raw) => {
        let msg: RealtimeEvent;
        try {
          msg = JSON.parse(raw.data as string) as RealtimeEvent;
        } catch {
          return;
        }
        if (msg.type === 'hello') {
          attemptRef.current = 0;
          setStatus('connected');
          const since = Number(localStorage.getItem(LAST_EVENT_KEY) ?? 0);
          if (since > 0) {
            socket?.send(JSON.stringify({ type: 'resume', since }));
          } else if (typeof msg.id === 'number') {
            localStorage.setItem(LAST_EVENT_KEY, String(msg.id));
          }
          const latest = (msg as { latest_event_id?: number }).latest_event_id;
          if (since === 0 && typeof latest === 'number') {
            localStorage.setItem(LAST_EVENT_KEY, String(latest));
          }
          return;
        }
        if (msg.type === 'ping') {
          socket?.send(JSON.stringify({ type: 'pong' }));
          return;
        }
        if (msg.type === 'resync_required') {
          queryClient.invalidateQueries();
          return;
        }
        if (typeof msg.id === 'number') {
          localStorage.setItem(LAST_EVENT_KEY, String(msg.id));
        }
        invalidate(queryKeysForEvent(msg.type));
      };
      socket.onclose = () => {
        if (closed) return;
        setStatus('disconnected');
        const delay = nextBackoffMs(attemptRef.current);
        attemptRef.current += 1;
        reconnectTimer = setTimeout(connect, delay);
      };
      socket.onerror = () => socket?.close();
    };

    connect();
    return () => {
      closed = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      socket?.close();
    };
  }, [token, queryClient]);

  return status;
}
