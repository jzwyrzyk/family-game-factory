import {createAction} from '../design-system/components/action';
import {containDialogFocus} from '../design-system/interactions/dialog';
import {createReadAloudControl} from '../speech/read-aloud-control';

/** A safe exit and adult handoff, never an automatic report or content upload. */
export function installChildConcernHelp(options: {leave(): Promise<void>; parent(): Promise<void>}) {
  const dialog = document.createElement('dialog'); dialog.id = 'jemsConcernHelp'; dialog.className = 'pc-dialog jems-child-help';
  dialog.setAttribute('aria-labelledby', 'jemsConcernTitle');
  const title = document.createElement('h2'); title.id = 'jemsConcernTitle'; title.textContent = 'Let’s take a break.';
  const message = document.createElement('p'); message.textContent = 'Get your grown-up. You can leave anything that feels wrong.';
  const detail = document.createElement('p'); detail.textContent = 'jems is a computer helper. It can make mistakes.';
  const status = document.createElement('p'); status.setAttribute('role', 'status');
  const reading = createReadAloudControl({text: () => `${title.textContent} ${message.textContent} ${detail.textContent}`, label: 'Read to me', deviceOnly: true, canRead: () => dialog.open});
  const back = createAction({label: 'Stay on My Jems', onPress: () => close()}); back.id = 'jemsConcernStay';
  const parent = createAction({label: 'For parents', icon: 'parent', variant: 'primary', onPress: () => void handoff()}); parent.id = 'jemsConcernParent';
  dialog.append(title, message, detail, reading.element, status, parent, back); document.body.append(dialog);
  let dispose: (() => void) | undefined, opening = false, leaveFailed = false, opener: HTMLElement | null = null, pendingLeave: Promise<void> | undefined;
  function close() {reading.stop(); dispose?.(); dispose = undefined; if (dialog.open) dialog.close(); if (opener?.isConnected && opener.getClientRects().length) opener.focus();}
  dialog.addEventListener('cancel', event => {event.preventDefault(); close();});
  function startLeave() {
    opening = true; leaveFailed = false;
    const attempt = Promise.resolve().then(() => options.leave());
    pendingLeave = attempt;
    // Keep this dialog open through every save-first exit, including an
    // explicit retry after a storage failure. A rejected promise is not a
    // permanent barrier to the next For parents action.
    void attempt.then(
      () => {if (pendingLeave === attempt) opening = false;},
      () => {if (pendingLeave === attempt) {opening = false; leaveFailed = true;}},
    );
    return attempt;
  }
  async function handoff() {
    if (!dialog.open || parent.disabled) return; parent.disabled = true; reading.stop();
    try {await (leaveFailed || !pendingLeave ? startLeave() : pendingLeave); if (!dialog.open) return; await options.parent(); close();}
    catch {status.textContent = 'Your grown-up can help here. Keep this page open while work still needs saving.';}
    finally {parent.disabled = false;}
  }
  async function open() {
    if (dialog.open) return; opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    status.textContent = ''; dialog.showModal(); dispose = containDialogFocus(dialog, parent); title.tabIndex = -1; title.focus();
    const attempt = startLeave();
    try {await attempt;} catch {if (dialog.open && pendingLeave === attempt) status.textContent = 'Ask your grown-up before closing this page. Some work may still need saving.';}
  }
  window.addEventListener('factory-content-concern', () => void open());
  window.addEventListener('factory-profile-changing', close);
  window.addEventListener('factory-page', () => {if (!opening) close();});
  return {open, close};
}
