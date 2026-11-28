import { useAuthStore } from "@/store/auth";

export interface RealtimeEvent {
  type: string;
  data?: Record<string, unknown>;
  presence?: string[];
  ts?: string;
}
type Listener = (e: RealtimeEvent) => void;

/**
 * One shared WebSocket per tab. Auth token goes in the first frame (never in the URL).
 * Reconnects with exponential backoff and re-subscribes to every active project room.
 */
class SocketClient {
  private ws: WebSocket | null = null;
  private ready = false;
  private listeners = new Set<Listener>();
  private rooms = new Map<string, number>(); // project id -> refcount
  private retry = 0;
  private timer: number | undefined;
  private pingTimer: number | undefined;
  private wanted = false;

  connect() {
    this.wanted = true;
    if (this.ws && this.ws.readyState <= WebSocket.OPEN) return;
    const token = useAuthStore.getState().accessToken;
    if (!token) return;
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/api/v1/ws`);
    this.ws = ws;
    ws.onopen = () => ws.send(JSON.stringify({ type: "auth", token: useAuthStore.getState().accessToken }));
    ws.onmessage = (ev) => {
      let msg: RealtimeEvent;
      try { msg = JSON.parse(ev.data); } catch { return; }
      if (msg.type === "auth.ok") {
        this.ready = true;
        this.retry = 0;
        this.rooms.forEach((_, id) => this.send({ type: "subscribe", project_id: id }));
        window.clearInterval(this.pingTimer);
        this.pingTimer = window.setInterval(() => this.send({ type: "ping" }), 25_000);
        this.emit({ type: "socket.connected" });
        return;
      }
      this.emit(msg);
    };
    ws.onclose = (ev) => {
      this.ready = false;
      window.clearInterval(this.pingTimer);
      this.ws = null;
      if (ev.code === 4401) {
        // Access token expired: the next REST call refreshes it; try again shortly after.
        this.retry = Math.max(this.retry, 2);
      }
      if (this.wanted) {
        const delay = Math.min(15_000, 500 * 2 ** this.retry++);
        this.timer = window.setTimeout(() => this.connect(), delay);
      }
    };
  }

  disconnect() {
    this.wanted = false;
    window.clearTimeout(this.timer);
    window.clearInterval(this.pingTimer);
    this.ws?.close();
    this.ws = null;
    this.ready = false;
  }

  private send(obj: unknown) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(obj));
  }
  private emit(e: RealtimeEvent) { this.listeners.forEach((l) => l(e)); }

  on(l: Listener) {
    this.listeners.add(l);
    return () => { this.listeners.delete(l); };
  }

  subscribe(projectId: string) {
    const n = this.rooms.get(projectId) ?? 0;
    this.rooms.set(projectId, n + 1);
    if (n === 0 && this.ready) this.send({ type: "subscribe", project_id: projectId });
    return () => {
      const c = (this.rooms.get(projectId) ?? 1) - 1;
      if (c <= 0) {
        this.rooms.delete(projectId);
        this.send({ type: "unsubscribe", project_id: projectId });
      } else this.rooms.set(projectId, c);
    };
  }
}

export const socket = new SocketClient();
