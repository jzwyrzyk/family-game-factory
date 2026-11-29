import {createAction} from '../design-system/components/action';
import {getArtworkContinuity, installArtworkContinuity, readArtworkLibraryCapacity, type ArtworkContinuityStatus} from '../family-beta/artwork-continuity';
import type {ArtworkCopyReceipt} from '../family-beta/artwork-contract';
import type {ParentAccessGrant} from './access';

interface Profile {id: string; name: string;}
interface Options {
  family: boolean;
  entry: boolean;
  current(): boolean;
  authorize(purpose: string): Promise<ParentAccessGrant>;
  confirm(title: string, copy: string, action: () => Promise<void>): void;
  help(): void;
  copies(): void;
}
const el = <K extends keyof HTMLElementTagNameMap>(tag: K, text = '', cls = '') => {const value = document.createElement(tag); value.textContent = text; value.className = cls; return value;};
const when = (value: number) => new Date(value).toLocaleString(undefined, {dateStyle: 'medium', timeStyle: 'short'});
const size = (bytes: number) => bytes < 1024 ? `${bytes} bytes` : bytes < 1024 * 1024 ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
const waiting = (at: number) => {const minutes = Math.max(0, Math.floor((Date.now() - at) / 60_000)); return minutes < 1 ? 'less than a minute' : minutes < 60 ? `${minutes} minute${minutes === 1 ? '' : 's'}` : `${Math.floor(minutes / 60)} hour${minutes < 120 ? '' : 's'}`;};
const save = (blob: Blob, name: string) => {const url = URL.createObjectURL(blob), a = el('a'); a.href = url; a.download = name; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 60_000);};

/** Metadata-only parent recovery view. No gallery or child image is rendered. */
export function createArtworkRecovery(options: Options) {
  const root = el('section', '', 'pc-card'); root.id = 'parentArtworkRecovery';
  root.append(el('h2', 'Their artwork, safely kept'), el('p', 'Drawing drafts save on this browser as they work. A verified family copy is a separate step and only runs when you choose private artwork copies. Keep a download before clearing a browser or changing devices.'));
  const label = el('label', 'Explorer'), select = el('select'); select.id = 'parentArtworkProfile'; label.htmlFor = select.id; label.append(select);
  const status = el('p', '', 'pc-notice'); status.id = 'parentArtworkStatus'; status.setAttribute('role', 'status'); status.setAttribute('aria-live', 'polite');
  const detail = el('p', '', 'pc-detail'), message = el('p', '', 'pc-status'); message.id = 'parentArtworkMessage'; message.setAttribute('role', 'status');
  const capacity = el('p', '', 'pc-detail'); capacity.id = 'parentArtworkDeviceCapacity'; capacity.hidden = true;
  const list = el('div', '', 'pc-artwork-copies'); list.id = 'parentArtworkCopies';
  let selected = '', epoch = 0, capacityEpoch = 0, workshopProfile = '', after: string | null = null, busy = false, checkedStatus: ArtworkContinuityStatus | null = null;
  const owner = () => options.current() && selected ? selected : null;
  const controller = options.family ? installArtworkContinuity({key: 'parent-artwork', owner, autoSync: false}) : undefined;
  const refresh = createAction({label: 'Check family artwork copies', onPress: () => void run(refresh, 'review saved artwork', async check => {await load('', check);})}); refresh.id = 'parentArtworkRefresh';
  const retry = createAction({label: 'Retry this device’s artwork copy', onPress: () => void run(retry, 'retry an artwork copy', async check => {
    const active = getArtworkContinuity(); if (!active || active.status().profile !== selected) throw Error('Open this explorer in the workshop to copy this device’s artwork.');
    await active.retry(); check(); renderStatus();
  })}); retry.id = 'parentArtworkRetry';
  const older = createAction({label: 'More copies', onPress: () => void run(older, 'review more artwork copies', async check => {if (after) await load(after, check);})}); older.hidden = true;
  const before = createAction({label: 'Download work from before recovery', onPress: () => void run(before, 'download the safety copy', async check => {
    const blob = await controller!.downloadBeforeRestore(); check(); const grant = await options.authorize('release the recovery safety copy'); await grant.recheck(); check(); save(blob, 'jems-artwork-before-recovery.json'); message.textContent = 'Safety-copy download requested. Keep this file private.';
  })}); before.id = 'parentArtworkBeforeRestore';
  const actions = el('div', '', 'pc-row'); actions.append(refresh, retry);
  const safety = el('details'); safety.append(el('summary', 'Recovery safety copy'), el('p', 'Recovering a family copy first saves the artwork already on this browser. Download that safety copy here if you need help undoing a recovery.'), before);
  const scope = el('p', 'Artwork copies include exact original images, editable drawing drafts and motion projects. Games, scenes, learning records and account access have their own recovery tools.', 'pc-detail');
  const choices = createAction({label: 'Review private-copy choices', variant: 'quiet', onPress: options.copies}); choices.hidden = !options.family;
  root.append(label, status, detail, capacity, actions, message, list, older, safety, scope, choices, createAction({label: 'Get help with saved work', variant: 'quiet', onPress: options.help}));
  if (!options.family) {label.hidden = true; actions.hidden = true; safety.hidden = true; status.textContent = 'Artwork stays on this device'; detail.textContent = 'This local build has no private family artwork service. Use My Art downloads and this browser’s recovery backup.';}

  function renderStatus() {
    if (!options.family) return;
    refresh.disabled = !selected; before.disabled = !selected;
    const current: ArtworkContinuityStatus | undefined = getArtworkContinuity()?.status();
    retry.hidden = options.entry || !selected || current?.profile !== selected;
    if (!selected) {status.textContent = 'Choose an explorer to check their artwork.'; detail.textContent = ''; return;}
    if (checkedStatus?.profile === selected && checkedStatus.state === 'device-only') {status.textContent = 'Private artwork copies are off for this explorer'; detail.textContent = 'Review your copy choices below. If copying is unavailable or you withdrew it, use a local download or request retained family data through Privacy & data. You do not need to restart optional processing to make a privacy request.'; return;}
    if (!current || current.profile !== selected || options.entry) {
      const observed = checkedStatus?.profile === selected ? checkedStatus : null;
      status.textContent = observed ? observed.lastVerifiedAt ? 'Verified family copies are available' : 'No family copy has been verified yet' : 'Check verified family copies below';
      const parts = ['These copies cover the selected explorer. This entrance does not scan or upload local artwork.'];
      if (observed?.lastVerifiedAt) parts.push(`Last verified family copy: ${when(observed.lastVerifiedAt)}.`);
      if (observed && observed.capacityBytes > 0) parts.push(`Family artwork storage: ${size(observed.bytes)} of ${size(observed.capacityBytes)}.`);
      detail.textContent = parts.join(' '); return;
    }
    const labels: Record<ArtworkContinuityStatus['state'], string> = {'device-only': 'Device only · Private artwork copies are off', 'saved-device': 'Saved on this device', copying: 'Copying to your family', 'saved-family': 'Saved to your family', 'waiting-connection': 'Saved here · Waiting for a connection', 'needs-help': 'Saved here · Family copy needs attention'};
    status.textContent = labels[current.state];
    const parts = [current.lastVerifiedAt ? `Last verified family copy: ${when(current.lastVerifiedAt)}.` : 'A current family copy has not been verified.'];
    if (current.pendingCount) parts.push(`${current.pendingCount} artwork cop${current.pendingCount === 1 ? 'y is' : 'ies are'} waiting${current.oldestPendingAt ? `; the oldest has waited ${waiting(current.oldestPendingAt)}` : ''}. Keep this browser until the pending artwork copy is verified.`);
    if (current.capacityBytes > 0) parts.push(`Family artwork storage: ${size(current.bytes)} of ${size(current.capacityBytes)}.`);
    if (current.branched) parts.push('Work arrived from more than one device. Check each copy before removing anything.');
    if (current.state === 'needs-help') parts.push('Retry, keep a local download, or contact jems. Your original is not automatically deleted to free space.');
    detail.textContent = parts.join(' ');
  }
  async function refreshLocalCapacity() {
    const ticket = ++capacityEpoch, at = epoch, profile = selected;
    if (options.entry || !options.current() || !profile || profile !== workshopProfile) {capacity.hidden = true; capacity.textContent = ''; return;}
    const check = () => {if (ticket !== capacityEpoch || at !== epoch || !options.current() || selected !== profile || workshopProfile !== profile) throw Error('ARTWORK_PROFILE_CHANGED');};
    capacity.hidden = false; capacity.textContent = 'Checking artwork space on this browser…';
    try {
      const value = await readArtworkLibraryCapacity(check); check();
      capacity.textContent = `This browser’s artwork library: ${size(value.usedBytes)} of ${size(value.capacityBytes)}. Explorers share this library limit. Recovery copies and browser overhead use additional space.`;
    } catch {if (ticket === capacityEpoch && at === epoch && options.current()) capacity.textContent = 'This browser’s artwork space could not be checked. Try reopening the workshop.';}
  }
  async function run(button: HTMLButtonElement, purpose: string, action: (check: () => void) => Promise<void>) {
    if (busy || !owner() || !controller) return;
    const at = epoch, profile = selected; busy = true; button.disabled = true; message.textContent = '';
    try {
      const grant = await options.authorize(purpose);
      const check = () => {grant.assertCurrent(); if (at !== epoch || owner() !== profile) throw Error('The explorer or parent access changed. Open this action again.');};
      check(); await action(check); check();
    } catch (error) {if (at === epoch && options.current()) message.textContent = error instanceof Error && !/^[A-Z_]+$/.test(error.message) ? error.message : 'This artwork copy could not be checked. Reconnect, unlock Parent Mode and try again, or contact jems. Existing saved work has not been removed.';}
    finally {busy = false; button.disabled = false; renderStatus(); void refreshLocalCapacity();}
  }
  async function load(cursor: string, check: () => void) {
    checkedStatus = await controller!.refreshStatus(); check(); renderStatus();
    if (checkedStatus.state === 'device-only') {list.replaceChildren(); after = null; older.hidden = true; message.textContent = 'No artwork was uploaded or changed.'; return;}
    const page = await controller!.listCopies(cursor); check(); after = page.next; older.hidden = !after; list.replaceChildren();
    for (const copy of page.copies) list.append(copyRow(copy));
    if (!page.copies.length) list.append(el('p', 'No verified artwork copy is available for this explorer. Check the original device, your private-copy choices or a downloaded backup.', 'pc-empty'));
    message.textContent = page.copies.length ? 'Verified copies found. Choose a download or recover one onto this browser.' : '';
  }
  function copyRow(copy: ArtworkCopyReceipt) {
    const listedProfile = selected, listedEpoch = epoch;
    const stillListed = () => owner() === listedProfile && epoch === listedEpoch;
    const row = el('article', '', 'pc-artwork-copy'); row.dataset.artworkSnapshot = copy.operation;
    row.append(el('h3', when(copy.verifiedAt)), el('p', `${copy.objects} saved image file${copy.objects === 1 ? '' : 's'} · ${size(copy.bytes)}${copy.branched ? ' · Includes a separate device version' : ''}`, 'pc-detail'));
    const download = createAction({label: 'Download this artwork copy', onPress: () => {if (!stillListed()) return; void run(download, 'download saved artwork', async check => {
      const blob = await controller!.downloadCopy(copy.operation); check(); const grant = await options.authorize('release this artwork download'); await grant.recheck(); check();
      save(blob, 'jems-family-artwork.json'); message.textContent = 'Artwork download requested. This file contains private creations; keep it somewhere safe.';
    });}});
    const recover = createAction({label: 'Recover artwork on this browser', onPress: () => {
      if (!stillListed()) return;
      options.confirm('Recover this explorer’s artwork?', 'This adds the verified artwork copy to this explorer on this browser and first saves the artwork already here. Newer local drafts are preserved. It does not restore games, learning records or account access.', async () => {
        if (!stillListed()) {message.textContent = 'The explorer or parent access changed. Check this explorer’s copies again before recovering.'; return;}
        await run(recover, 'recover saved artwork', async check => {
          await controller!.restoreCopy(copy.operation, check); check(); message.textContent = 'Artwork recovered on this browser. Existing originals and newer drafts were preserved. Open this explorer’s My Art to continue.'; renderStatus();
        });
      });
    }});
    const actions = el('div', '', 'pc-row'); actions.append(download, recover); row.append(actions); return row;
  }
  select.onchange = () => {epoch++; controller?.invalidate(); selected = select.value; after = null; checkedStatus = null; list.replaceChildren(); message.textContent = ''; older.hidden = true; renderStatus(); void refreshLocalCapacity();};
  window.addEventListener('jems-artwork-copy-status', () => {if (options.current()) {if (getArtworkContinuity()?.status().profile === selected) checkedStatus = null; renderStatus();}});
  function update(profiles: Profile[], activeProfile = '') {
    checkedStatus = null; workshopProfile = activeProfile;
    if (!profiles.some(profile => profile.id === selected)) {epoch++; controller?.invalidate(); selected = !options.entry && profiles.some(profile => profile.id === activeProfile) ? activeProfile : ''; list.replaceChildren(); after = null; checkedStatus = null; older.hidden = true;}
    select.replaceChildren(new Option('Choose an explorer', ''), ...profiles.map(profile => new Option(profile.name, profile.id))); select.value = selected;
    refresh.disabled = !profiles.length; renderStatus(); void refreshLocalCapacity();
  }
  function clear() {epoch++; capacityEpoch++; controller?.invalidate(); selected = ''; workshopProfile = ''; select.replaceChildren(new Option('Choose an explorer', '')); list.replaceChildren(); message.textContent = ''; detail.textContent = ''; status.textContent = ''; capacity.textContent = ''; capacity.hidden = true; after = null; checkedStatus = null; older.hidden = true;}
  return {element: root, update, clear};
}
