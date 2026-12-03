import {clearParentAccess, registerParentAccessTransport} from './access';
import {installParentCenter} from './center';
import {familyRequest} from './family-service';
import {createRequestDesk} from './request-desk';
import {createAction} from '../design-system/components/action';

// This bundle is served only as static parent UI. Every data read/mutation still
// requires the existing same-origin trusted-device and purpose-specific grant.
document.documentElement.dataset.privateBeta = 'true';
registerParentAccessTransport({mode: 'remote', api: familyRequest});
const host = document.getElementById('parentEntry');
if (host) installParentCenter({host, family: true, entry: true, onReturn: lockPending => location.assign(lockPending ? '/acknowledge#parent-lock-unconfirmed' : '/acknowledge')});

const rights = document.getElementById('parentRightsEntry');
if (rights) {
  rights.classList.add('parent-center');
  const form = document.getElementById('requestUnlock') as HTMLFormElement;
  const status = document.getElementById('message')!;
  const area = document.createElement('section'); area.hidden = true;
  let until = 0, epoch = 0, timer: ReturnType<typeof setTimeout> | undefined;
  let pendingUnlock: Promise<any> | undefined;
  const current = () => until > Date.now() && !area.hidden;
  const authorize = async () => {if (!current()) throw Error('Unlock privacy requests again to continue.'); await familyRequest('/entry/requests');};
  const desk = createRequestDesk({authorize, current, profileName: (_id, i) => `Explorer ${i + 1}`, onExport: () => {
    // Export release has its own independent proof; no play or consent renewal.
    location.assign('/privacy-export');
  }});
  const close = () => {epoch++; until = 0; clearTimeout(timer); area.hidden = true; form.hidden = false; form.reset(); desk.clear();};
  const lock = createAction({label: 'Lock privacy requests', onPress: () => {
    close();
    void (async () => {try {await pendingUnlock?.catch(() => {}); await clearParentAccess(); status.textContent = 'Privacy requests locked.';} catch {status.textContent = 'This view is closed. Reconnect to confirm online access has ended.';}})();
  }});
  area.append(lock, desk.element); rights.append(area);
  form.onsubmit = event => {
    event.preventDefault(); if (!form.reportValidity()) return;
    const button = form.querySelector('button')!; if (button.disabled) return; button.disabled = true;
    const at = epoch, pass = form.elements.namedItem('passphrase') as HTMLInputElement;
    void (async () => {
      try {
        pendingUnlock = familyRequest('/entry/requests-unlock', {parentPassphrase: pass.value});
        const result = await pendingUnlock; pass.value = '';
        if (at !== epoch) {await clearParentAccess(); return;}
        if (result.unlocked !== true || !Number.isSafeInteger(result.expiresAt) || result.expiresAt <= Date.now()) throw Error('Privacy request access could not be verified.');
        until = Math.min(result.expiresAt, Date.now() + 15 * 60_000); area.hidden = false; form.hidden = true;
        await desk.load(); if (at !== epoch || !current()) return;
        status.textContent = 'You can review requests. Play and optional processing remain unchanged.';
        timer = setTimeout(() => {close(); status.textContent = 'Privacy request access expired. Unlock again to continue.';}, Math.max(0, until - Date.now()));
      } catch (error) {if (at === epoch) {close(); status.textContent = error instanceof Error ? error.message : 'Access could not be verified. Use the contact link for help.';}}
      finally {pendingUnlock = undefined; button.disabled = false;}
    })();
  };
  addEventListener('pagehide', close);
  addEventListener('factory-parent-access', event => {if (!(event as CustomEvent).detail.unlocked) {close(); status.textContent = 'Privacy request access is closed. Unlock again when you are ready.';}});
  document.addEventListener('visibilitychange', () => {if (!document.hidden && current()) void desk.load().catch(() => {close(); status.textContent = 'Privacy request access has ended. Unlock again to continue.';});});
}
// Back/forward must not resurrect a previously unlocked parent view.
addEventListener('pageshow', event => {if (event.persisted) location.reload();});
