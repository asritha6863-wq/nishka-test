// Tiny event hook: api.ts reports a rejected session (401) here; SessionGuard
// listens and signs the user out. Avoids an api.ts ↔ authStore import cycle.
type Handler = (code: string) => void;
let handler: Handler | null = null;

export function onUnauthorized(h: Handler | null) { handler = h; }
export function emitUnauthorized(code: string) { try { handler?.(code); } catch {} }
