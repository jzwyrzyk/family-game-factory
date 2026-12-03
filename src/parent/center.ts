import {createAction} from '../design-system/components/action';
import {createPageHeader} from '../design-system/components/page-header';
import {createContextNavigation} from '../design-system/components/context-navigation';
import {createDashboardCard} from '../design-system/components/dashboard-card';
import {createIcon} from '../brand/icons';
import {containDialogFocus} from '../design-system/interactions/dialog';
import {gradeLabel} from '../learning/grades';
import {checkParentAccess, clearParentAccess, confirmLocalParentAccess, requireParentAccess, setParentAccessPrompt, unlockParentAccess, type ParentAccessState} from './access';
import {familyRequest, prepareFamilyExport, safeContact, saveDownload, type RequestKind, type RequestList} from './family-service';
import {createRequestDesk} from './request-desk';
import {createParentAbout} from './about';
import {createArtworkRecovery} from './artwork-recovery';
import '../design-system/tokens.css';
import './center.css';

export type WorkshopConnection = 'trusted' | 'unconnected' | 'unknown';
export type ParentSection = 'family' | 'learning' | 'privacy' | 'account' | 'help' | 'about';
const sectionNames: Record<ParentSection, string> = {family: 'Family', learning: 'Learning & play', privacy: 'Privacy & data', account: 'Account & devices', help: 'Help', about: 'About jems'};
const node = <K extends keyof HTMLElementTagNameMap>(tag: K, text = '', cls = '') => { const el = document.createElement(tag); el.textContent = text; el.className = cls; if (el instanceof HTMLFormElement) el.method = 'post'; return el; };
const card = (title: string, copy: string) => { const el = node('section', '', 'pc-card'); el.append(node('h2', title), node('p', copy)); return el; };
const link = (text: string, href: string) => { const el = node('a', text, 'pc-link'); el.href = href; return el; };
const field = (label: string, control: HTMLElement) => { const el = node('label', label); el.append(control); return el; };
const check = (name: string, text: string, required = false) => { const input = node('input'); input.type = 'checkbox'; input.name = name; input.required = required; const label = node('label', '', 'pc-check'); label.append(input, node('span', text)); return label; };
const showDate = (time: number | undefined) => time ? new Date(time).toLocaleString(undefined, {dateStyle: 'medium', timeStyle: 'short'}) : 'Not available';
const copyLabels: Record<string, string> = {profiles: 'Explorer settings', games: 'Games and saved versions', creative: 'Coding and creative projects', learning: 'Learning history', artwork: 'Original artwork', conversation: 'Conversations and notebooks', rewards: 'Rewards and GEM Pals', notifications: 'Notifications', backups: 'Complete recovery copies (all included categories required)'};
interface Profile {id: string; name: string; grade?: any; icon?: string;}
export interface ParentCenterOptions {
  host: HTMLElement;
  family: boolean;
  entry?: boolean;
  reports?: HTMLElement;
  onReports?(): void;
  onLearningSettings?(): void;
  onReturn(lockPending?: boolean): void | Promise<void>;
  onArt?(): void;
}

/** One actual parent shell for the workshop and its pre-play family entrance. */
export function installParentCenter(options: ParentCenterOptions) {
  const {host, family} = options;
  const root = node('div', '', 'parent-center'); root.id = 'parentCenter';
  const heading = node('h1', 'For parents'); heading.id = 'parentCenterTitle';
  const description = node('p', 'A little support for their next big idea.');
  const returnButton = createAction({label: 'Back to jems', onPress: () => void leave()}); returnButton.id = 'parentReturnToPlay';
  const header = createPageHeader(root, {title: heading, description, back: returnButton, backLabel: 'Back to jems'});
  const lockButton = createAction({label: 'Lock parent area', icon: 'lock', variant: 'quiet', onPress: () => void lock()}); lockButton.id = 'parentLock'; lockButton.hidden = true;
  header.append(lockButton); root.append(header);
  const status = node('p', '', 'pc-status'); status.id = 'parentCenterStatus'; status.setAttribute('role', 'status'); status.setAttribute('aria-live', 'polite');
  const gate = card('Your family’s space', family ? 'Use your parent passphrase to manage your family. Child play and adult development access have their own permissions.' : 'Check learning, keep a copy of saved work, and find the right help.'); gate.id = 'parentAccessGate';
  const gateText = node('p', '', 'pc-notice'); gateText.id = 'parentAccessScope';
  const form = node('form'); form.id = 'parentUnlock';
  const password = node('input'); password.type = 'password'; password.name = 'passphrase'; password.id = 'parentCenterPassphrase'; password.autocomplete = 'current-password'; password.minLength = 12; password.maxLength = 128; password.required = true;
  const passwordLabel = field('Parent passphrase', password);
  const submit = createAction({label: 'Unlock family controls', variant: 'primary'}); submit.type = 'submit';
  const localContinue = createAction({label: 'Open this device’s parent area', variant: 'primary', onPress: () => { confirmLocalParentAccess(); void activate(); }}); localContinue.id = 'parentLocalContinue'; localContinue.hidden = true;
  let workshop: WorkshopConnection | undefined;
  let recheckWorkshop: (() => void) | undefined;
  const retry = createAction({label: 'Check connection again', onPress: () => {
    if (!family && state?.mode === 'remote' && recheckWorkshop) recheckWorkshop();
    else void activate();
  }}); retry.hidden = true;
  form.append(passwordLabel, submit); gate.append(gateText, form, localContinue, retry);
  const connectionRecovery = node('details'); connectionRecovery.id = 'parentConnectionRecovery'; connectionRecovery.hidden = family;
  connectionRecovery.append(node('summary', 'Connect or recover this device'), node('p', 'A grown-up can issue a one-use invitation from a trusted family browser. For the family’s first device, ask the workshop owner for an invitation.'));
  const connectionRecoverySlot = node('div'); connectionRecoverySlot.id = 'parentConnectionRecoverySlot'; connectionRecovery.append(connectionRecoverySlot); gate.append(connectionRecovery);
  if (family) { const links = node('div', '', 'pc-links'); links.append(link('Help with access', '/contact'), link('Privacy requests without restarting play', '/privacy-requests'), link('About jems', '/about')); gate.append(links); }
  const content = node('div', '', 'pc-content'); content.id = 'familyControls'; content.hidden = true; content.inert = true;
  let selected: ParentSection = 'family', state: ParentAccessState | null = null, epoch = 0, timer: ReturnType<typeof setTimeout> | undefined;
  let requestData: RequestList | null = null, account: any, storage: any, active = false;
  const sections = new Map<ParentSection, HTMLElement>();
  const nav = createContextNavigation('Parent sections', (Object.keys(sectionNames) as ParentSection[]).map(key => ({key, label: sectionNames[key], onOpen: () => open(key)})), selected);
  nav.id = 'parentCenterNavigation';
  for (const key of Object.keys(sectionNames) as ParentSection[]) {
    const section = node('section', '', 'pc-section'); section.id = 'parentSection-' + key; section.hidden = key !== selected; section.setAttribute('aria-label', sectionNames[key]); sections.set(key, section);
    nav.querySelector<HTMLButtonElement>(`[data-journey-section="${key}"]`)!.dataset.parentSection = key;
  }
  const discardNotice = node('p', 'Leaving clears unsent text and unsaved learning settings. Choose Save or Send first to keep them.', 'pc-detail');
  discardNotice.hidden = true;
  const onEdit = (event:Event) => {
    const control = event.target as HTMLElement | null;
    if (control?.id === 'parentRequestMessage' || control?.closest('#parentPanel-settings')) {
      discardNotice.hidden = false;
    }
  };
  content.addEventListener('input', onEdit);
  header.append(discardNotice);
  const scopeBadge = node('p', '', 'pc-session-scope'); scopeBadge.id = 'parentSessionScope';
  content.append(scopeBadge, nav, ...sections.values()); root.append(status, gate, content); host.append(root);
  const visible = () => options.entry || !host.classList.contains('hidden');
  const current = () => active && !content.hidden && visible();
  const profiles = (): Profile[] => {
    const local: Profile[] = (window as any).FG?.store?.familyProfiles?.() ?? [];
    const ids = family && requestData ? requestData.profiles : local.map(profile => profile.id);
    return ids.map((id, i) => local.find(profile => profile.id === id) ?? {id, name: `Explorer ${i + 1}`});
  };
  const profileName = (id: string, index: number) => profiles().find(p => p.id === id)?.name ?? `Explorer ${index + 1}`;
  const message = (text: string) => { status.textContent = text; };
  const errorMessage = (error: unknown) => message(error instanceof Error ? error.message : 'This action could not be completed. Your saved work is unchanged.');
  async function act(button: HTMLButtonElement, action: () => Promise<void>) {
    if (button.disabled) return; button.disabled = true; message('');
    try { const grant = await requireParentAccess('manage your family'); grant.assertCurrent(); await action(); }
    catch (error) { errorMessage(error); }
    finally { button.disabled = false; }
  }
  const desk = createRequestDesk({authorize: () => requireParentAccess('review family requests'), current, profileName, onExport: () => void exportFamily()});

  const familyPanel = sections.get('family')!;
  const familyIntro = card('Room for every little creator', 'Each child has their own learning settings and creative work. Use a nickname; jems does not need a real name, birthday or school.');
  const profileList = node('div', '', 'pc-profile-list'); profileList.id = 'parentFamilyProfiles';
  const profileCount = node('p', '', 'pc-detail'); profileCount.id = 'profiles';
  familyIntro.append(profileCount, profileList);
  const add = createAction({label: 'Add an explorer', icon: 'add', onPress: () => void act(add, async () => { await familyRequest('/entry/profiles', {}); await loadFamily(); message('Explorer added. Open the workshop to choose their nickname and learning grade.'); })}); add.id = 'addProfile'; add.hidden = !family;
  familyIntro.append(add); familyPanel.append(familyIntro);
  const shortcuts = node('div', '', 'pc-card-grid');
  for (const [title, copy, target, icon] of [
    ['See their discoveries', 'Understand what they tried and the help they used.', 'learning', 'book'],
    ['Keep their creations', 'Know what is saved and choose a useful download.', 'privacy', 'download'],
    ['A hand when you need it', 'Get help with access, missing work or a concern.', 'help', 'help'],
  ] as const) { const item = createDashboardCard(title, copy, () => open(target)); item.artwork.append(createIcon(icon)); shortcuts.append(item.element); }
  familyPanel.append(shortcuts);
  const scopeCard = card('Who can manage this family?', 'The private beta has one independently verified guardian. You can connect additional devices for that guardian. Adding a device does not add another adult account.');
  if (family) scopeCard.append(createAction({label: 'Ask to update adult access', onPress: () => startRequest('guardian-change', null, 'account')}));
  else scopeCard.lastElementChild!.textContent = 'This build keeps local profiles on this browser. A local parent-area confirmation does not verify a guardian or activate online services.';
  familyPanel.append(scopeCard);

  const learningPanel = sections.get('learning')!;
  if (options.reports) learningPanel.append(node('p', 'Choose Save learning settings to keep changes before leaving the parent area.', 'pc-detail'), options.reports);
  else { const info = card('Learning follows your child', 'The workshop holds each child’s grade, subjects, learning settings and retained observations. Changing grade does not automatically reset their work.'); info.append(link('Open the workshop to review learning', '/acknowledge')); learningPanel.append(info); }

  const privacyPanel = sections.get('privacy')!;
  const artworkRecovery = createArtworkRecovery({family, entry: options.entry === true, current,
    authorize: purpose => requireParentAccess(purpose), confirm: (title, copy, action) => void confirmAction(title, copy, action),
    help: () => family ? startRequest('support', null, 'saving') : open('help'),
    copies: () => {storageState.tabIndex = -1; storageState.scrollIntoView({block: 'center'}); storageState.focus({preventScroll: true});}});
  privacyPanel.append(artworkRecovery.element);
  const downloads = card('Choose the copy you need', 'Creations, learning summaries, recovery backups and a complete privacy response serve different purposes.'); downloads.id = 'parentDownloads';
  const downloadGrid = node('div', '', 'pc-download-grid');
  const artCard = card('Creations', 'Keep exact original drawings and the project files supported by their editor. A game may still need jems to play.');
  if (options.onArt) artCard.append(createAction({label: 'Choose artwork to download', onPress: options.onArt})); else artCard.append(link('Open My Art in the workshop', '/acknowledge'));
  const summaryCard = card('Learning summary', 'A readable record for one child and report period. You choose whether to share it.');
  summaryCard.append(createAction({label: options.reports ? 'Choose a learning summary' : 'Open learning reports', onPress: () => {open('learning'); options.onReports?.();}}));
  const backupCard = card('Recovery backup', 'A restorable copy of this browser’s saved work. Other offline devices need their own copy.'); backupCard.id = 'parentBackupHome';
  const backupDetails = node('details', '', 'pc-backup-details'); backupDetails.id = 'parentBackupTools';
  backupDetails.append(node('summary', 'Back up or recover this browser'));
  const backupSlot = node('div'); backupSlot.id = 'parentBackupSlot'; backupDetails.append(backupSlot);
  backupCard.append(createAction({label: 'Open recovery tools', onPress: () => {backupDetails.open = true; backupDetails.scrollIntoView({block: 'start'}); backupDetails.querySelector('summary')?.focus();}}));
  if (options.entry) backupSlot.append(link('Open backups in the workshop', '/acknowledge'));
  const dataCard = card('Family data', 'Request retained family information, including server records. The team verifies and releases the copy before download.');
  const approved = createAction({label: 'Download approved family export', onPress: () => void exportFamily()}); approved.id = 'familyExport';
  if (family) dataCard.append(createAction({label: 'Request my family’s data', onPress: () => startRequest('export')}), approved);
  else dataCard.append(node('p', 'Account-data requests are available in a connected private family workshop.', 'pc-detail'));
  downloadGrid.append(artCard, summaryCard, backupCard, dataCard); downloads.append(downloadGrid, backupDetails); privacyPanel.append(downloads);
  const permissionCard = card('Your family’s privacy choices', 'AI generation, conversation coaching and remote speech are separate choices for the whole family. Saving choices asks for verification; it does not activate a provider.'); permissionCard.id = 'parentPermissions'; permissionCard.hidden = !family;
  const privacyForm = node('form'); privacyForm.id = 'privacyChoice';
  privacyForm.append(check('generation', 'AI game generation'), check('conversation', 'AI conversation coaching'), check('remoteSpeech', 'Remote speech processing'), check('guardianAffirmed', 'I am the authorized parent or guardian.', true), check('providerAcknowledged', 'I have read the processing and provider disclosures for these choices.', true));
  const saveChoices = createAction({label: 'Request independent verification', variant: 'primary'}); saveChoices.type = 'submit'; privacyForm.append(saveChoices);
  const privacyState = node('p', '', 'pc-notice'); privacyState.id = 'privacyState';
  const withdraw = createAction({label: 'Withdraw processing consent', onPress: () => void confirmAction('Stop optional remote processing?', 'This affects the whole family. Existing saved work remains. Deletion is a separate request.', () => act(withdraw, async () => {await familyRequest('/v1/devices/privacy/revoke', {}); await loadFamily(); message('Optional processing permission withdrawn for this family.');}))}); withdraw.id = 'withdraw';
  permissionCard.append(privacyState, privacyForm, withdraw, link('Read the current privacy notice', '/privacy')); privacyPanel.append(permissionCard);
  privacyForm.onsubmit = event => { event.preventDefault(); if (!privacyForm.reportValidity()) return; void act(saveChoices, async () => {const policy = await familyRequest('/entry/status'); const values = new FormData(privacyForm); await familyRequest('/v1/devices/privacy', {noticeVersion: policy.notice, guardianAffirmed: values.has('guardianAffirmed'), providerAcknowledged: values.has('providerAcknowledged'), scopes: Object.fromEntries(['generation', 'conversation', 'remoteSpeech'].map(k => [k, values.has(k)]))}); privacyForm.reset(); await loadFamily(); message('Your choices are recorded for independent verification.'); }); };
  const copies = card('Where saved work lives', 'Local work stays in this browser. Private copies are separate and only cover the children and categories you choose. Turning off copies stops new transfers; existing copies need the deletion process.');
  const storageState = node('p', family ? 'Check your private-copy settings below.' : 'This build keeps its saved work on this browser. Keep a recovery backup before changing devices or clearing browser data.', 'pc-notice'); storageState.id = 'storageState';
  const storageForm = node('form'); storageForm.id = 'storageConsent'; storageForm.hidden = true;
  const storageProfiles = node('fieldset'); storageProfiles.id = 'storageProfiles'; storageProfiles.append(node('legend', 'Children to copy'));
  const storageDomains = node('fieldset'); storageDomains.id = 'storageDomains'; storageDomains.append(node('legend', 'Work to copy privately'));
  const saveCopies = createAction({label: 'Save my copy choices', variant: 'primary'}); saveCopies.type = 'submit';
  storageForm.append(storageProfiles, storageDomains, check('acknowledged', 'I understand these copies leave this device and are stored privately by jems.', true), saveCopies);
  const stopCopies = createAction({label: 'Stop private copies', onPress: () => void act(stopCopies, async () => {await familyRequest('/entry/storage-consent', {notice: storage.notice, profiles: [], domains: [], acknowledged: true}); window.dispatchEvent(new Event('jems-artwork-choices')); await loadFamily(); message('Future private transfers stopped. Existing copies have not been erased.');})}); stopCopies.id = 'withdrawStorage'; stopCopies.hidden = true;
  storageForm.onsubmit = event => {event.preventDefault(); if (!storageForm.reportValidity()) return; void act(saveCopies, async () => {const values = new FormData(storageForm); await familyRequest('/entry/storage-consent', {notice: storage.notice, profiles: storage.profiles.filter((id: string) => values.has(id)), domains: storage.available.filter((id: string) => values.has(id)), acknowledged: values.has('acknowledged')}); window.dispatchEvent(new Event('jems-artwork-choices')); await loadFamily(); message('Your private-copy choices are saved.');});};
  copies.append(storageState, storageForm, stopCopies); privacyPanel.append(copies);
  const removal = card('Change or remove information', 'Resetting learning, archiving a creation, removing a device copy and deleting retained personal data have different effects. A request lets you choose the scope before anything is removed.');
  if (family) removal.append(createAction({label: 'Request removal or deletion', onPress: () => startRequest('deletion')}), createAction({label: 'Ask to correct a record', onPress: () => startRequest('correction')}));
  else removal.append(node('p', 'Keep a backup before a local reset. Reset controls explain their own scope; they do not remove provider or server records.', 'pc-detail'));
  privacyPanel.append(removal); if (family) privacyPanel.append(desk.element);

  const accountPanel = sections.get('account')!;
  const devicesCard = card('The devices your family trusts', 'Use a familiar name such as “Kitchen tablet”. Removing trust ends that device’s online access. It does not erase files already saved or downloaded there.'); devicesCard.hidden = !family;
  const devices = node('div', '', 'pc-device-list'); devices.id = 'devices';
  const invite = createAction({label: 'Create a ten-minute device code', onPress: () => void act(invite, async () => {code.textContent = (await familyRequest('/v1/devices/invite', {})).invitation; message('Use this code with your parent passphrase on the new device. Keep it private.');})}); invite.id = 'inviteDevice';
  const code = node('output'); code.id = 'deviceCode'; code.setAttribute('aria-live', 'polite');
  devicesCard.append(devices, invite, code); accountPanel.append(devicesCard);
  const accountInfo = card('Adult contact and recovery', 'Ask jems to update the verified adult contact or help recover access. The team verifies the adult separately before changing the family account.');
  if (family) accountInfo.append(createAction({label: 'Get account help', onPress: () => startRequest('guardian-change', null, 'account')}), link('Recover access from an invitation', '/recovery'), link('Privacy requests while play is paused', '/privacy-requests'));
  else accountInfo.append(node('p', 'Your connected-workshop controls, when configured, appear here. A local confirmation never grants online parent or developer authority.', 'pc-detail'));
  const connectionSlot = node('div'); connectionSlot.id = 'parentConnectionSlot'; accountInfo.append(connectionSlot); accountPanel.append(accountInfo);
  const sessionCard = card('Finish safely on a shared device', 'Back to jems locks parent management and returns to child activities. If you started Make together, that separate short session continues: end guided creation before leaving your child. End play stops the play session. Forget device also removes this device’s trusted access. Local files need their own handling.');
  sessionCard.append(createAction({label: 'Lock parent area', onPress: () => void lock()}));
  if (family) sessionCard.append(link('Open family login and recovery', '/login'));
  accountPanel.append(sessionCard);

  const helpPanel = sections.get('help')!;
  const helpIntro = card('We’re here to help', 'Start with the issue you are having. You can send a short description and follow its progress in your request history.');
  const helpGrid = node('div', '', 'pc-help-grid');
  for (const [text, topic, kind] of [['Access or a lost device', 'account', 'support'], ['Missing work or saving', 'saving', 'support'], ['Learning or family settings', 'learning', 'support'], ['Reading, sound or accessibility', 'accessibility', 'support'], ['Something concerning', 'inappropriate-content', 'safety']] as const) {
    const button = createAction({label: text, onPress: () => family ? startRequest(kind, null, topic) : message('Use the contact provided with your family invitation. This local review build cannot submit a request.')}); helpGrid.append(button);
  }
  helpIntro.append(helpGrid); if (family) helpIntro.append(link('Contact jems without signing in', '/contact')); helpPanel.append(helpIntro);
  const how = card('A few useful answers', 'Keep their discoveries safe and make the next visit easy.');
  for (const [question, answer] of [
    ['Where are the drawings and games?', 'My Art holds original drawings. My Jems holds kept games and their versions. Saving locally does not automatically copy them to another device.'],
    ['What does the AI helper do?', 'It helps children explore their own ideas and can make mistakes. It is a computer system. A grown-up can review saved work and learning observations.'],
    ['When is the microphone listening?', 'Recording starts only after the child chooses Speak and the applicable permission is available. They review the words before sending. Read aloud has separate controls.'],
    ['What happens if we leave the beta?', 'Keep the creations you want, make any necessary backups, and contact jems about retained records. Ask for the applicable retention and backup schedule before leaving.'],
    ['Can I share my child’s work?', 'Keep original art and private reports somewhere you control. Share only the files you choose, with people you choose; a support request never attaches them automatically.'],
  ]) { const detail = node('details'); detail.append(node('summary', question), node('p', answer)); how.append(detail); }
  helpPanel.append(how);
  sections.get('about')!.append(createParentAbout({entry: options.entry === true, onHelp: () => open('help')}));

  const dialog = node('dialog', '', 'pc-dialog'); dialog.id = 'parentAccessDialog'; dialog.setAttribute('aria-labelledby', 'parentDialogTitle'); root.append(dialog);
  let dialogResolve: ((value: boolean) => void) | undefined, disposeTrap: (() => void) | undefined, opener: HTMLElement | null = null;
  function closeDialog(value: boolean) { if (dialog.open) dialog.close(); disposeTrap?.(); disposeTrap = undefined; const resolve = dialogResolve; dialogResolve = undefined; resolve?.(value); if (opener?.isConnected) opener.focus(); dialog.replaceChildren(); }
  dialog.addEventListener('cancel', event => {event.preventDefault(); closeDialog(false);});
  function openDialog(title: string, body: HTMLElement) {
    opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const h = node('h2', title); h.id = 'parentDialogTitle'; const cancel = createAction({label: 'Cancel', onPress: () => closeDialog(false)});
    dialog.replaceChildren(h, body, cancel); dialog.showModal(); disposeTrap = containDialogFocus(dialog, cancel); ([...body.querySelectorAll<HTMLElement>('input,button')].find(control => control.getClientRects().length > 0) ?? cancel).focus();
    return new Promise<boolean>(resolve => {dialogResolve = resolve;});
  }
  async function confirmAction(title: string, copy: string, action: () => Promise<void>) {
    const body = node('div', '', 'pc-dialog-body'); body.append(node('p', copy)); const confirm = createAction({label: 'Continue', variant: 'primary', onPress: () => closeDialog(true)}); body.append(confirm);
    if (await openDialog(title, body)) await action();
  }
  setParentAccessPrompt(async ({purpose, state: requestedState}) => {
    if (requestedState.mode !== 'remote' && requestedState.mode !== 'local') {message('The family connection is still unavailable. Try again after reconnecting.'); return false;}
    const body = node('form'); const info = node('p', requestedState.mode === 'local' ? 'This is a local-device view. It does not verify an adult or enable online services.' : 'Enter your parent passphrase. This unlocks family controls briefly.');
    const pass = node('input'); pass.type = 'password'; pass.autocomplete = 'current-password'; pass.minLength = 12; pass.maxLength = 128; pass.required = requestedState.mode === 'remote';
    const label = field('Parent passphrase', pass); label.hidden = requestedState.mode !== 'remote';
    const submit = createAction({label: requestedState.mode === 'local' ? 'Continue on this device' : 'Unlock', variant: 'primary'}); submit.type = 'submit';
    const result = node('p'); result.setAttribute('role', 'status'); body.append(info, label, submit, result);
    body.onsubmit = event => {event.preventDefault(); if (!body.reportValidity()) return; submit.disabled = true; void (async () => {try {if (requestedState.mode === 'local') confirmLocalParentAccess(); else await unlockParentAccess(pass.value); pass.value = ''; closeDialog(true); void activate();} catch (error) {result.textContent = error instanceof Error ? error.message : 'Parent access could not be verified.';} finally {submit.disabled = false;}})();};
    return openDialog('Parent access to ' + purpose, body);
  });
  form.onsubmit = event => {event.preventDefault(); if (!form.reportValidity()) return; submit.disabled = true; message('Checking parent access…'); void (async () => {try {await unlockParentAccess(password.value); password.value = ''; message(''); await activate();} catch (error) {password.value = ''; errorMessage(error);} finally {submit.disabled = false;}})();};

  function renderProfiles() {
    const list = profiles(); profileCount.textContent = list.length + ' explorer profiles.';
    artworkRecovery.update(list, String((window as any).FG?.store?.current?.().id ?? ''));
    profileList.replaceChildren();
    for (const [index, profile] of list.entries()) {
      const item = node('article', '', 'pc-profile');
      const avatar = node('span', profile.icon || '◇', 'pc-profile-avatar'); avatar.setAttribute('aria-hidden', 'true');
      const text = node('div'); text.append(node('h3', profile.name), node('p', profile.grade === undefined ? 'Choose their learning grade in the workshop' : gradeLabel(profile.grade), 'pc-detail'));
      const actions = node('div', '', 'pc-row');
      const settings = createAction({label: 'Learning settings', onPress: () => {const FG = (window as any).FG; if (FG?.store) {if (!FG.store.choose(profile.id)) return; FG.app.refreshProfiles(); window.dispatchEvent(new Event('factory-profile')); open('learning'); options.onLearningSettings?.();} else location.assign('/acknowledge');}});
      actions.append(settings);
      if (family) actions.append(createAction({label: 'Data or removal', variant: 'quiet', onPress: () => startRequest('deletion', profile.id)}));
      item.append(avatar, text, actions); item.dataset.profilePosition = String(index); profileList.append(item);
    }
    if (!list.length) profileList.append(node('p', 'Add an explorer to begin. Their learning grade is chosen in the workshop.', 'pc-empty'));
  }
  function renderDevices() {
    devices.replaceChildren();
    for (const device of account.devices ?? []) {
      const row = node('article', '', 'pc-device'); row.dataset.deviceId = device.id;
      const h = node('h3', device.name || 'Family device'); if (device.current) h.append(node('span', 'This device', 'pc-badge'));
      row.append(h, node('p', `Last used: ${showDate(device.lastSeenAt)}${device.revoked ? ' · Access removed' : ''}`, 'pc-detail'));
      if (!device.revoked) {
        const rename = node('form'); const name = node('input'); name.value = device.name; name.maxLength = 40; name.required = true; name.autocomplete = 'off';
        const save = createAction({label: 'Save device name'}); save.type = 'submit'; rename.append(field('Device nickname', name), save);
        rename.onsubmit = event => {event.preventDefault(); if (!rename.reportValidity()) return; void act(save, async () => {await familyRequest('/entry/device-name', {deviceId: device.id, name: name.value.trim()}); await loadFamily(); message('Device name saved.');});};
        const revoke = createAction({label: device.current ? 'Forget this device' : 'Remove device access', variant: 'quiet', onPress: () => void confirmAction('Remove this device’s access?', 'This ends its trusted online access. Saved and downloaded files on the device are not erased.', () => act(revoke, async () => {await familyRequest('/v1/devices/revoke', {deviceId: device.id}); if (device.current) location.assign('/login'); else {await loadFamily(); message('Device access removed.');}}))});
        row.append(rename, revoke);
      }
      devices.append(row);
    }
  }
  function renderStorage() {
    const selected = storage.selected?.notice === storage.notice && !storage.selected?.revokedAt ? storage.selected : {profiles: [], domains: []};
    storageState.textContent = !storage.enabled ? 'Private copies are not enabled. Work stays on this device.' : !storage.available.length ? 'Private copies have not been released for this family.' : storage.reviewRequired ? 'Review your copy choices before transfers can restart.' : 'Only the checked profiles and categories may be copied. Unchecked work stays local.';
    storageForm.hidden = !storage.enabled || !storage.available.length; stopCopies.hidden = !storage.withdrawable;
    storageProfiles.replaceChildren(node('legend', 'Children to copy')); storageDomains.replaceChildren(node('legend', 'Work to copy privately'));
    for (const [i, id] of storage.profiles.entries()) {const label = check(id, profileName(id, i)); label.querySelector('input')!.checked = selected.profiles.includes(id); storageProfiles.append(label);}
    for (const id of storage.available) {const label = check(id, copyLabels[id] ?? id); label.querySelector('input')!.checked = selected.domains.includes(id); storageDomains.append(label);}
  }
  async function loadFamily() {
    if (!family || !current()) return; const at = epoch;
    const grant = await requireParentAccess('review family controls', {prompt: false});
    const results = await Promise.all([familyRequest<RequestList>('/entry/requests'), familyRequest('/entry/account'), familyRequest('/v1/devices/privacy'), familyRequest('/entry/storage-consent')]);
    grant.assertCurrent(); if (at !== epoch || !current()) return;
    requestData = results[0]; account = results[1]; const privacy = results[2]; storage = results[3];
    renderProfiles(); renderDevices(); renderStorage(); desk.update(requestData);
    const names: Record<string, string> = {pending: 'Awaiting independent guardian verification', verified: 'Guardian verification recorded; provider and product approvals remain separate', revoked: 'Permission withdrawn', expired: 'Permission expired', none: 'No processing permission recorded'};
    privacyState.textContent = names[privacy.status] ?? 'No processing permission recorded';
    for (const key of ['generation', 'conversation', 'remoteSpeech']) privacyForm.querySelector<HTMLInputElement>(`[name="${key}"]`)!.checked = !!privacy.scopes?.[key];
    withdraw.hidden = !['pending', 'verified'].includes(privacy.status);
    const contact = safeContact(account.operatorContact);
    if (contact) helpIntro.querySelector('.pc-contact-address')?.remove();
    if (contact) {const contactLine = node('p', '', 'pc-contact-address'); contactLine.append(link(contact, 'mailto:' + encodeURIComponent(contact).replaceAll('%40', '@'))); helpIntro.append(contactLine);}
  }
  async function exportFamily() {
    if (approved.disabled) return; approved.disabled = true;
    try {const grant = await requireParentAccess('download family data'); message('Preparing the approved copy. Keep this page open.'); const data = await prepareFamilyExport(); await grant.recheck(); if (!current()) return; saveDownload('jems-private-family-export.json', JSON.stringify(data, null, 2), 'application/json'); message(data.deviceExportIncomplete ? 'The server copy was downloaded. This browser’s records need separate recovery; keep this device and contact jems.' : 'Download requested. The copy describes its coverage and limitations. Keep it private.');}
    catch (error) {errorMessage(error);} finally {approved.disabled = false;}
  }
  function startRequest(kind: RequestKind, profileId: string | null = null, topic = 'privacy') {open('privacy'); desk.open(kind, profileId, topic);}
  function open(section: ParentSection) {
    selected = section; for (const [key, panel] of sections) panel.hidden = key !== section;
    for (const button of nav.querySelectorAll<HTMLButtonElement>('button')) {if (button.dataset.parentSection === section) button.setAttribute('aria-current', 'page'); else button.removeAttribute('aria-current');}
    if (current() && section === 'learning') options.onReports?.();
    const h = sections.get(section)?.querySelector<HTMLElement>('h2'); if (h && current()) {h.tabIndex = -1; h.focus({preventScroll: true});}
  }
  function closeLocal() {
    discardNotice.hidden = true; epoch++; active = false; clearTimeout(timer); content.hidden = true; content.inert = true; gate.hidden = false; lockButton.hidden = true;
    password.value = ''; code.textContent = ''; privacyForm.reset(); storageForm.reset(); desk.clear(); artworkRecovery.clear(); profileList.replaceChildren(); devices.replaceChildren(); requestData = null; account = null;
    if (dialog.open) closeDialog(false);
  }
  async function lock() {closeLocal(); try {await clearParentAccess(); message('Parent area locked. Saved work is unchanged.');} catch (error) {errorMessage(error);} await activate();}
  async function leave() {
    const wasUnlocked = active || state?.unlocked === true;
    closeLocal();
    state = null;
    // lock() invalidates every local proof synchronously. The remote lock can
    // fail independently. Keep its outcome visible when a grown-up returns.
    const lockResult = clearParentAccess().then(() => true, () => false);
    let confirmed = true;
    if (wasUnlocked) {
      message('Parent controls are closed here. Checking the online lock…');
      let timeout: ReturnType<typeof setTimeout> | undefined;
      try {
        confirmed = await Promise.race([lockResult, new Promise<false>(resolve => {
          timeout = setTimeout(() => resolve(false), 3000);
        })]);
      } finally { clearTimeout(timeout); }
      if (!confirmed) message('Parent controls closed here. Reconnect to confirm the online lock.');
    }
    try { await options.onReturn(!confirmed); } catch (error) { errorMessage(error); }

  }
  function renderGate(access: ParentAccessState) {
    const local = access.mode === 'local';
    const remoteWorkshop = !family && access.mode === 'remote';
    const needsConnection = remoteWorkshop && workshop === 'unconnected';
    form.hidden = access.mode !== 'remote' || needsConnection;
    localContinue.hidden = !local;
    retry.hidden = !(access.mode === 'loading' || access.mode === 'unavailable' ||
      (remoteWorkshop && (needsConnection || workshop === 'unknown')));
    connectionRecovery.hidden = family || local;
    if (needsConnection) {
      connectionRecovery.open = true;
      gateText.textContent = 'This browser needs an active family workshop session. If you have used it here before, check the connection again. To trust a new browser, use a private invitation and the family’s parent passphrase below.';
    } else {
      gateText.textContent = local ? 'This is a local-device view, not verified parent access. Anyone with access to this browser can confirm it. Online family permissions are separate.' : access.mode === 'remote' ? 'Parent Mode lasts up to 15 minutes. Lock it when you are finished on a shared device.' : 'The family connection is not ready. You can retry without changing saved work.';
    }
  }
  function setWorkshopConnection(value: WorkshopConnection, recheck: () => void) {
    if (family) return;
    if (value === 'trusted' && workshop === 'unconnected') connectionRecovery.open = false;
    workshop = value; recheckWorkshop = recheck;
    if (state && !state.unlocked && visible()) renderGate(state);
  }
  async function activate() {
    if (!visible()) return; const at = ++epoch; state = await checkParentAccess(); if (at !== epoch || !visible()) return;
    if (!state.unlocked) {
      active = false; gate.hidden = false; content.hidden = true; content.inert = true; lockButton.hidden = true;
      renderGate(state);
      return;
    }
    active = true; gate.hidden = true; content.hidden = false; content.inert = false; lockButton.hidden = false;
    scopeBadge.textContent = state.mode === 'local' ? 'This browser · Local parent view · Online permissions remain separate' : 'Verified parent access · Family-wide choices are labeled · Lock when finished';
    renderProfiles(); options.onReports?.();
    clearTimeout(timer); timer = setTimeout(() => {closeLocal(); void clearParentAccess().catch(errorMessage); message('Parent access expired. Unlock again to continue.'); void activate();}, Math.max(0, (state.expiresAt ?? Date.now()) - Date.now()));
    if (family) try {await loadFamily();} catch (error) {if (at === epoch && current()) errorMessage(error);}
  }
  window.addEventListener('factory-page', event => {if ((event as CustomEvent).detail === 'parent') queueMicrotask(() => void activate()); else if (active) {closeLocal(); void clearParentAccess().catch(() => {});}});
  window.addEventListener('factory-profile', () => {if (visible()) {renderProfiles(); if (family) void loadFamily().catch(errorMessage);}});
  window.addEventListener('factory-parent-access', event => {
    const access = (event as CustomEvent<ParentAccessState>).detail;
    if (access.unlocked) return;
    if (active) {
      closeLocal();
      void activate();
    } else if (visible() && state?.mode !== access.mode) {
      // A restored Parent page can mount while the builder is still loading.
      // Recheck its gate when the actual local or family mode becomes known.
      void activate();
    }
  });
  window.addEventListener('pagehide', closeLocal);
  document.addEventListener('visibilitychange', () => {if (!document.hidden && current()) void activate();});
  if (options.entry) void activate();
  async function openConnection() {
    open('account'); await activate();
    if (!current() && !family) {connectionRecovery.hidden = false; connectionRecovery.open = true; connectionRecovery.scrollIntoView({block: 'start'}); connectionRecovery.querySelector('summary')?.focus();}
    else {const target = connectionSlot.querySelector<HTMLElement>('#builderConnection'); target?.focus(); target?.scrollIntoView({block: 'start'});}
  }
  return {element: root, open, activate, lock, setWorkshopConnection, canRead: current, backupSlot, connectionSlot, connectionRecoverySlot, openConnection, privacyPanel, startRequest, refreshFamily: loadFamily};
}
