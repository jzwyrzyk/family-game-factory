/** Parent Mode controls shared-device access to local reports and family tools.
 * A local confirmation never grants server authority, consent or Adult Private.
 * Remote actions recheck the existing live device and parent-management grant.
 */
export type ParentAccessScope = 'verified-family' | 'local-device';
export interface ParentAccessState {
  mode: 'loading' | 'remote' | 'local' | 'unavailable';
  unlocked: boolean;
  expiresAt: number | null;
  reason?: string;
}
export interface ParentAccessGrant {
  scope: ParentAccessScope;
  expiresAt: number;
  assertCurrent(): void;
  recheck(): Promise<void>;
}
export type ParentAccessApi = (path: string, body?: unknown) => Promise<any>;
export type ParentAccessPrompt = (request: { purpose: string; state: ParentAccessState }) => Promise<boolean>;
export class ParentAccessError extends Error {
  constructor(readonly code: string, message: string) { super(message); this.name = 'ParentAccessError'; }
}
const LIFETIME = 15 * 60_000;
const messages: Record<string, string> = {
  PARENT_UNLOCK_REQUIRED: 'Open Parent Mode with your parent passphrase to continue.',
  LOCAL_PARENT_REQUIRED: 'Open this device’s grown-up view to continue. This does not verify an adult or unlock online services.',
  PARENT_ACCESS_CHANGED: 'The player or parent access changed. Open this action again.',
  PARENT_ACCESS_CANCELLED: 'The action was cancelled. Your saved work is unchanged.',
  PARENT_ACCESS_UNAVAILABLE: 'Parent access could not be checked. Reconnect and try again; your saved work is unchanged.',
  PARENT_ACCESS_LOADING: 'The family connection is still opening. Try again in a moment.',
  PARENT_LOCK_UNCONFIRMED: 'Parent Mode is closed on this screen. Reconnect to confirm that online parent access has ended.',
  INVALID_PARENT_ACCESS: 'Check your parent passphrase and try again.',
  PARENT_LOCKED: 'Too many passphrase attempts. Try again in 15 minutes.',
};
const fail = (code: string) => new ParentAccessError(code, messages[code] ?? messages.PARENT_ACCESS_UNAVAILABLE);
export const parentAccessMessage = (code?: string) => messages[code ?? ''] ?? messages.PARENT_ACCESS_UNAVAILABLE;

/** The injectable controller also lets tests exercise revocation and late replies
 * without credentials, synthetic global browser flags or a second auth service. */
export class ParentAccessController {
  private transport?: ParentAccessApi;
  private mode: ParentAccessState['mode'] = 'loading';
  private opened = false;
  private until: number | null = null;
  private epoch = 0;
  private prompt?: ParentAccessPrompt;
  private prompting?: Promise<boolean>;
  private pendingUnlocks = new Set<Promise<ParentAccessState>>();
  private locking?: Promise<void>;
  constructor(private environment: {
    beta: () => boolean;
    owner: () => string;
    betaApi: ParentAccessApi;
    now?: () => number;
    changed?: (state: ParentAccessState) => void;
  }) {}
  private now() { return (this.environment.now ?? Date.now)(); }
  private effectiveMode() { return this.environment.beta() ? 'remote' : this.mode; }
  private api() { return this.environment.beta() ? this.environment.betaApi : this.transport; }
  private state(reason?: string): ParentAccessState {
    const unlocked = this.opened && this.until !== null && this.until > this.now();
    return { mode: this.effectiveMode(), unlocked, expiresAt: unlocked ? this.until : null, ...(reason ? { reason } : {}) };
  }
  private publish(reason?: string) { const state = this.state(reason); this.environment.changed?.(state); return state; }
  configure(input: { mode: 'remote' | 'local' | 'unavailable'; api?: ParentAccessApi }) {
    if (input.mode === 'remote' && !input.api) throw fail('PARENT_ACCESS_UNAVAILABLE');
    this.transport = input.api;
    if (this.mode !== input.mode && !this.environment.beta()) this.closeLocal();
    this.mode = input.mode;
    this.publish();
  }
  setPrompt(prompt: ParentAccessPrompt) { this.prompt = prompt; }
  /** Invalidate captured work on a profile switch, without making an existing
   * family parent session belong to the previous child. */
  ownerChanged() { this.epoch++; }
  closeLocal() { this.epoch++; this.opened = false; this.until = null; this.publish(); }
  async check(): Promise<ParentAccessState> {
    const mode = this.effectiveMode();
    if (mode === 'loading') return this.state('PARENT_ACCESS_LOADING');
    if (mode === 'unavailable') return this.state('PARENT_ACCESS_UNAVAILABLE');
    if (!this.opened || this.until === null || this.until <= this.now()) {
      if (this.opened) this.closeLocal();
      return this.state(mode === 'local' ? 'LOCAL_PARENT_REQUIRED' : 'PARENT_UNLOCK_REQUIRED');
    }
    if (mode === 'local') return this.state();
    const api = this.api(), epoch = this.epoch, owner = this.environment.owner();
    if (!api) { this.closeLocal(); return this.state('PARENT_ACCESS_UNAVAILABLE'); }
    try {
      const result = await api('/v1/devices');
      if (epoch !== this.epoch || owner !== this.environment.owner()) throw fail('PARENT_ACCESS_CHANGED');
      if (!result || !Array.isArray(result.devices)) throw fail('PARENT_ACCESS_UNAVAILABLE');
      if (result.parentExpiresAt !== undefined) {
        if (!Number.isSafeInteger(result.parentExpiresAt) || result.parentExpiresAt <= this.now()) throw fail('PARENT_UNLOCK_REQUIRED');
        this.until = Math.min(this.until!, result.parentExpiresAt);
      }
      if (this.until! <= this.now()) throw fail('PARENT_UNLOCK_REQUIRED');
      return this.state();
    } catch (error) {
      if (epoch !== this.epoch || owner !== this.environment.owner()) return { ...this.state('PARENT_ACCESS_CHANGED'), unlocked: false, expiresAt: null };
      this.closeLocal();
      const code = error instanceof ParentAccessError ? error.code : error instanceof Error ? error.message : '';
      return this.state(/FORBIDDEN|UNAUTHENTICATED|PARENT_UNLOCK_REQUIRED/.test(code) ? 'PARENT_UNLOCK_REQUIRED' : 'PARENT_ACCESS_UNAVAILABLE');
    }
  }
  async unlock(passphrase: string): Promise<ParentAccessState> {
    if (this.locking) throw fail('PARENT_ACCESS_CHANGED');
    const pending = this.performUnlock(passphrase); this.pendingUnlocks.add(pending);
    try { return await pending; } finally { this.pendingUnlocks.delete(pending); }
  }
  private async performUnlock(passphrase: string): Promise<ParentAccessState> {
    if (this.effectiveMode() !== 'remote') throw fail(this.effectiveMode() === 'local' ? 'LOCAL_PARENT_REQUIRED' : 'PARENT_ACCESS_UNAVAILABLE');
    if (typeof passphrase !== 'string' || passphrase.length < 12 || passphrase.length > 128) throw fail('INVALID_PARENT_ACCESS');
    const api = this.api(), epoch = this.epoch, owner = this.environment.owner();
    if (!api) throw fail('PARENT_ACCESS_UNAVAILABLE');
    let result: any;
    try { result = await api('/v1/devices/unlock', { parentPassphrase: passphrase }); }
    catch (error) { const code = error instanceof Error ? error.message : ''; throw fail(code === 'PARENT_LOCKED' || code === 'INVALID_PARENT_ACCESS' ? code : 'PARENT_ACCESS_UNAVAILABLE'); }
    if (epoch !== this.epoch || owner !== this.environment.owner()) {
      // A response can install its cookie after another tab closed Parent Mode
      // or this tab changed players. Revoke that unadopted grant as well.
      try {
        const closed = await api(this.environment.beta() ? '/entry/parent-lock' : '/v1/devices/lock', {});
        if (closed?.locked !== true) throw fail('PARENT_LOCK_UNCONFIRMED');
      } catch { throw fail('PARENT_LOCK_UNCONFIRMED'); }
      throw fail('PARENT_ACCESS_CHANGED');
    }
    if (result?.unlocked !== true || !Number.isSafeInteger(result.expiresAt) || result.expiresAt <= this.now()) throw fail('PARENT_ACCESS_UNAVAILABLE');
    // Server time can be ahead of this device. Its live check remains the
    // authority; the local view never stays open for more than fifteen minutes.
    this.opened = true; this.until = Math.min(result.expiresAt, this.now() + LIFETIME);
    const checked = await this.check();
    if (!checked.unlocked) throw fail(checked.reason ?? 'PARENT_ACCESS_UNAVAILABLE');
    return this.publish();
  }
  confirmLocal(): ParentAccessState {
    if (this.effectiveMode() !== 'local') throw fail('PARENT_ACCESS_UNAVAILABLE');
    this.epoch++; this.opened = true; this.until = this.now() + LIFETIME;
    return this.publish();
  }
  async require(purpose: string, options: { prompt?: boolean } = {}): Promise<ParentAccessGrant> {
    const requestedOwner = this.environment.owner();
    let state = await this.check();
    if (!state.unlocked && options.prompt !== false && this.prompt) {
      if (!this.prompting) this.prompting = Promise.resolve(this.prompt({ purpose, state })).finally(() => { this.prompting = undefined; });
      if (!await this.prompting) throw fail('PARENT_ACCESS_CANCELLED');
      state = await this.check();
    }
    if (requestedOwner !== this.environment.owner()) throw fail('PARENT_ACCESS_CHANGED');
    if (!state.unlocked) throw fail(state.reason ?? 'PARENT_UNLOCK_REQUIRED');
    const epoch = this.epoch, owner = this.environment.owner(), until = this.until!;
    const assertCurrent = () => {
      if (epoch !== this.epoch || owner !== this.environment.owner() || !this.opened || this.until === null || Math.min(until, this.until) <= this.now()) throw fail('PARENT_ACCESS_CHANGED');
    };
    return { scope: state.mode === 'local' ? 'local-device' : 'verified-family', expiresAt: until, assertCurrent,
      recheck: async () => { assertCurrent(); const checked = await this.check(); if (!checked.unlocked) throw fail(checked.reason ?? 'PARENT_UNLOCK_REQUIRED'); assertCurrent(); } };
  }
  async lock(): Promise<void> {
    const mode = this.effectiveMode(), api = this.api();
    this.closeLocal();
    if (mode !== 'remote') return;
    if (this.locking) return this.locking;
    // A late unlock response can set an HttpOnly cookie even after this screen
    // closes. Revoke only after all already-started unlock responses settle.
    const locking = (async () => {
      await Promise.allSettled([...this.pendingUnlocks]);
      try {
        if (!api) throw fail('PARENT_LOCK_UNCONFIRMED');
        const result = await api(this.environment.beta() ? '/entry/parent-lock' : '/v1/devices/lock', {});
        if (result?.locked !== true) throw fail('PARENT_LOCK_UNCONFIRMED');
      } catch { throw fail('PARENT_LOCK_UNCONFIRMED'); }
    })();
    this.locking = locking;
    try { await locking; } finally { if (this.locking === locking) this.locking = undefined; }
  }
}

async function sameOriginApi(path: string, body?: unknown) {
  const deadline = AbortSignal.timeout(15_000);
  const response = await fetch(path, { method: body === undefined ? 'GET' : 'POST', credentials: 'same-origin', cache: 'no-store', redirect: 'error', signal: deadline,
    ...(body === undefined ? {} : { headers: { 'Content-Type': 'application/json', 'X-Factory-Request': '1' }, body: JSON.stringify(body) }) });
  const data = await response.json(); deadline.throwIfAborted();
  if (!response.ok) throw Error(typeof data?.errorCode === 'string' ? data.errorCode : 'PARENT_ACCESS_UNAVAILABLE');
  return data;
}
const controller = new ParentAccessController({
  beta: () => typeof document !== 'undefined' && document.documentElement.dataset.privateBeta === 'true',
  owner: () => { const store = typeof window === 'undefined' ? undefined : (window as any).FG?.store; return String(store?.current?.().id ?? '') + ':' + String(store?.adultProfileId ?? 'family'); },
  betaApi: sameOriginApi,
  changed: state => { if (typeof window !== 'undefined') window.dispatchEvent(new CustomEvent('factory-parent-access', { detail: state })); },
});
export const registerParentAccessTransport = (input: { mode: 'remote' | 'local' | 'unavailable'; api?: ParentAccessApi }) => controller.configure(input);
export const setParentAccessPrompt = (prompt: ParentAccessPrompt) => controller.setPrompt(prompt);
export const checkParentAccess = () => controller.check();
export const unlockParentAccess = (passphrase: string) => controller.unlock(passphrase);
export const confirmLocalParentAccess = () => controller.confirmLocal();
export const requireParentAccess = (purpose: string, options: { prompt?: boolean } = {}) => controller.require(purpose, options);
const lockChannel = typeof window !== 'undefined' && typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel('jems-parent-access-v1') : undefined;
if (lockChannel) lockChannel.onmessage = event => { if (event.data === 'locked') controller.closeLocal(); };
export const clearParentAccess = () => { lockChannel?.postMessage('locked'); return controller.lock(); };
if (typeof window !== 'undefined') {
  window.addEventListener('factory-profile-changing', () => controller.ownerChanged());
  window.addEventListener('pagehide', () => controller.closeLocal());
}
