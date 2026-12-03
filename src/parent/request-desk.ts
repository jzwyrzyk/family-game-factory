import {createAction} from '../design-system/components/action';
import {familyRequest, requestKinds, requestTopics, safeContact, type FamilyRequest, type RequestKind, type RequestList} from './family-service';

const node = <K extends keyof HTMLElementTagNameMap>(tag: K, text = '', cls = '') => {
  const element = document.createElement(tag); element.textContent = text; element.className = cls; return element;
};
const statusNames: Record<FamilyRequest['status'], string> = {received: 'Received', 'in-review': 'Being reviewed', 'awaiting-parent': 'Your reply is needed', ready: 'Ready', closed: 'Closed'};
const coverageNames: Record<string, string> = {localDevices: 'Devices', serverRecords: 'Server records', privateCopies: 'Private copies', providers: 'Providers', backups: 'Backups', queuedWork: 'Work in progress'};
export interface RequestDeskOptions {
  authorize(): Promise<unknown>;
  current(): boolean;
  profileName(id: string, index: number): string;
  onExport?(): void;
}
/** One request composer/history used by the app and the access-independent entry page. */
export function createRequestDesk(options: RequestDeskOptions) {
  const root = node('section', '', 'pc-card pc-request-desk'); root.id = 'parentRequests';
  const title = node('h2', 'Requests to jems'); title.tabIndex = -1;
  root.append(title, node('p', 'Ask for help, review your family’s information, or request a change. You choose what to send.'));
  const privacy = node('p', 'Use nicknames and leave out real names, school details, recordings and private conversations. No artwork, learning answers or diagnostics are attached automatically. Unsent text is cleared when you lock or leave. Check request history after an interrupted submission.', 'pc-detail');
  const form = node('form'); form.id = 'parentRequestForm'; form.method = 'post';
  const kind = node('select'); kind.name = 'kind'; kind.id = 'parentRequestKind';
  for (const [value, label] of Object.entries(requestKinds)) kind.append(new Option(label, value));
  const scope = node('select'); scope.name = 'profileId'; scope.id = 'parentRequestScope';
  const topic = node('select'); topic.name = 'topic'; topic.id = 'parentRequestTopic';
  for (const [value, label] of Object.entries(requestTopics)) topic.append(new Option(label, value));
  const message = node('textarea'); message.name = 'message'; message.id = 'parentRequestMessage'; message.maxLength = 1000; message.rows = 4;
  message.autocomplete = 'off'; message.setAttribute('aria-describedby', 'parentRequestPrivacy'); privacy.id = 'parentRequestPrivacy';
  const hint = node('p', '', 'pc-notice'); hint.id = 'parentRequestScopeHint';
  const label = (text: string, control: HTMLElement) => { const wrap = node('label', text); wrap.append(control); return wrap; };
  const submit = createAction({label: 'Send request', variant: 'primary'}); submit.type = 'submit'; submit.id = 'parentRequestSubmit';
  const feedback = node('p', '', 'pc-status'); feedback.id = 'parentRequestStatus'; feedback.setAttribute('role', 'status'); feedback.setAttribute('aria-live', 'polite');
  const contact = node('div', '', 'pc-contact');
  form.append(label('What would you like to do?', kind), label('Who is this about?', scope), label('Topic', topic), hint, label('What would you like us to know? (optional)', message), privacy, submit);
  const history = node('div', '', 'pc-request-history'); history.id = 'parentRequestHistory';
  const refresh = createAction({label: 'Refresh requests', onPress: () => void load().catch(showError)}); refresh.id = 'parentRequestsRefresh';
  const more = createAction({label: 'Show earlier requests', onPress: () => void loadMore().catch(showError)}); more.hidden = true;
  const another = createAction({label: 'Start another request', onPress: () => void startAnother()}); another.id = 'parentRequestAnother'; another.hidden = true; form.append(another);
  root.append(form, feedback, contact, node('h3', 'Your request history'), refresh, history, more);
  let operationId = crypto.randomUUID(), generation = 0, data: RequestList | null = null, busy = false, next = '';
  let pendingScope: string | null | undefined, invalidScope = false;
  type Submission = {operationId: string; kind: string; profileId: string | null; topic: string; message: string};
  let pending: Submission | null = null;
  // The family origin isolates this tab's opaque reference. Message text,
  // request kind and profile never leave the protected composer as a draft.
  const referenceKey = 'jems-parent-request-reference';
  function savedReference() {
    try {const ref=sessionStorage.getItem(referenceKey);return ref && /^[a-f0-9-]{36}$/.test(ref) ? ref : null;}
    catch {return null;}
  }
  function forgetReference(id:string) {
    try {if(sessionStorage.getItem(referenceKey)===id)sessionStorage.removeItem(referenceKey);}catch{}
  }
  submit.disabled = true;
  function showError(error: unknown) { feedback.textContent = error instanceof Error ? error.message : 'The request could not be confirmed. Check your request history before trying again.'; }
  function controls() {
    const held = busy || !!pending;
    kind.disabled = held; topic.disabled = held; message.disabled = held;
    scope.disabled = held || kind.value === 'guardian-change';
    submit.disabled = busy || !data || invalidScope;
    submit.textContent = pending ? 'Check request again' : 'Send request';
    refresh.disabled = busy; more.disabled = busy;
    another.hidden = !pending; another.disabled = busy;
  }
  function describe() {
    if (kind.value === 'guardian-change') {scope.value = ''; pendingScope = undefined; invalidScope = false;}
    controls();
    const child = scope.value !== '';
    hint.textContent = kind.value === 'deletion'
      ? (child ? 'This asks jems to review removal for the selected child while preserving siblings’ work. Sending this request does not erase anything.' : 'This asks jems to review removal for the whole family. Sending this request does not erase anything.')
      : kind.value === 'export' ? 'Your data copy needs a verified release. It can include server records and this browser; other devices and provider records need separate handling.'
      : kind.value === 'guardian-change' ? 'The team will verify the adult separately before changing access. A second device is not a second guardian account.'
      : kind.value === 'safety' ? 'Leave the concerning activity and keep your child with a trusted grown-up. You can describe the issue without copying private child content.'
      : 'The team will review your request and tell you the next step here. If you cannot access this page later, use the contact below.';
  }
  kind.onchange = describe; scope.onchange = () => {pendingScope = undefined; invalidScope = false; describe();};
  function renderRow(item: FamilyRequest) {
    const row = node('article', '', 'pc-request'); row.dataset.requestId = item.id;
    const heading = node('div', '', 'pc-row'); heading.append(node('strong', requestKinds[item.kind] ?? 'Family request'), node('span', statusNames[item.status] ?? 'Check with jems', 'pc-badge'));
    row.append(heading, node('p', item.reference, 'pc-reference'));
    const index = data?.profiles.indexOf(item.profileId ?? '') ?? -1;
    const date = new Date(item.updatedAt).toLocaleDateString(undefined, {month: 'short', day: 'numeric', year: 'numeric'});
    row.append(node('p', `${item.profileId ? options.profileName(item.profileId, Math.max(0, index)) : 'Whole family'} · Updated ${date}`, 'pc-detail'));
    if (item.outcome) row.append(node('p', item.outcome === 'fulfilled' ? 'A verified response has been recorded. Review its scope below.' : item.outcome === 'cancelled' ? 'This request was cancelled.' : 'This request was closed without completion.', 'pc-notice'));
    row.append(node('p', item.nextStep || 'The team is reviewing the next step.'));
    if (item.response) row.append(node('p', item.response, 'pc-response'));
    if (item.coverage) {
      const detail = node('details'); detail.append(node('summary', 'Scope of the recorded response'));
      const list = node('dl', '', 'pc-coverage');
      for (const [key, value] of Object.entries(item.coverage)) list.append(node('dt', coverageNames[key] ?? key), node('dd', value === 'verified' ? 'Verified by the operator' : value === 'not-applicable' ? 'Does not apply' : 'Still needs handling'));
      detail.append(list); row.append(detail);
    }
    if (item.message) { const detail = node('details'); detail.append(node('summary', 'What you sent'), node('p', item.message)); row.append(detail); }
    if (item.kind === 'export' && item.status === 'ready' && options.onExport) row.append(createAction({label: 'Download approved copy', onPress: options.onExport}));
    return row;
  }
  function update(value: RequestList) {
    data = value; next = value.next ?? ''; more.hidden = !next;
    const selected = pendingScope === undefined ? scope.value : pendingScope ?? '';
    scope.replaceChildren(new Option('Whole family', ''));
    value.profiles.forEach((id, index) => scope.append(new Option(options.profileName(id, index), id)));
    if (value.profiles.includes(selected)) scope.value = selected;
    invalidScope = !!selected && !value.profiles.includes(selected);
    if (!invalidScope) pendingScope = undefined;
    submit.disabled = busy || invalidScope;
    history.replaceChildren(...value.requests.map(renderRow));
    const reference = pending?.operationId ?? savedReference();
    const recovered = reference && value.requests.find(item => item.id === reference);
    if (recovered) {
      pending = null; operationId = crypto.randomUUID(); message.value = '';
      forgetReference(recovered.id);
      feedback.textContent = `Your earlier request is saved · ${recovered.reference}. ${recovered.nextStep}`;
    }
    if (reference && !recovered && !pending) feedback.textContent = 'An earlier send is unconfirmed. Check earlier requests or contact jems with reference JEMS-' + reference.toUpperCase() + '.';
    if (!value.requests.length) history.append(node('p', 'No requests yet. When you send one, its reference and next step will appear here.', 'pc-empty'));
    contact.replaceChildren();
    const email = safeContact(value.operatorContact);
    if (email) {
      const a = node('a', email); a.href = 'mailto:' + encodeURIComponent(email).replaceAll('%40', '@');
      const copy = createAction({label: 'Copy email address', variant: 'quiet', onPress: () => {
        void navigator.clipboard?.writeText(email).then(() => {feedback.textContent = 'Email address copied.';}).catch(() => {feedback.textContent = 'Select and copy the email address shown here.';});
      }});
      contact.append(node('p', 'Need to reply or cannot use your account? Contact jems and include the request reference.'), a, copy);
    } else contact.append(node('p', 'Use the private contact provided with your invitation. A public support address has not been configured for this build.', 'pc-detail'));
    describe();
    if (invalidScope) hint.textContent = 'This child is no longer available in the family list. Choose the intended scope again before sending.';
  }
  async function load(fromSubmission = false) {
    if (busy && !fromSubmission) return;
    const at = ++generation; await options.authorize();
    const value = await familyRequest<RequestList>('/entry/requests');
    if (at !== generation || !options.current()) return;
    update(value);
  }
  async function loadMore() {
    if (busy || !next || !data) return; const at = generation;
    await options.authorize(); const value = await familyRequest<{requests: FamilyRequest[]; next: string}>('/entry/requests/page', {after: next});
    if (at !== generation || !options.current()) return;
    const known = new Set(data.requests.map(x => x.id));
    update({...data, requests: [...data.requests, ...value.requests.filter(x => !known.has(x.id))], next: value.next});
  }
  async function startAnother() {
    if (busy || !pending) return;
    busy = true; controls();
    try {
      await load(true); if (!options.current()) return;
      if (pending && !confirm('Your earlier request may already have been received. Check the request history before starting a different request. Start another request?')) return;
      pending = null; operationId = crypto.randomUUID(); message.value = ''; controls(); message.focus();
      feedback.textContent = 'You can write a new request. Earlier requests keep their own references and progress.';
    } catch (error) {showError(error);} finally {busy = false; controls();}
  }
  form.onsubmit = event => {
    event.preventDefault(); if (busy || !data || invalidScope || !form.reportValidity() || !options.current()) return;
    const at = generation;
    const body = pending ?? {operationId, kind: kind.value, profileId: kind.value === 'guardian-change' ? null : scope.value || null, topic: topic.value, message: message.value.trim()};
    busy = true; controls(); feedback.textContent = 'Sending your request…';
    void (async () => {
      try {
        await options.authorize(); if (at !== generation || !options.current()) return;
        try {sessionStorage.setItem(referenceKey,body.operationId);}catch{}
        const result = await familyRequest<{request: FamilyRequest; duplicate: boolean}>('/entry/requests', body);
        if (at !== generation || !options.current()) return;
        forgetReference(body.operationId);pending = null; operationId = crypto.randomUUID(); message.value = '';
        feedback.textContent = `${result.duplicate ? 'Your earlier request is saved' : 'Request received'} · ${result.request.reference}. ${result.request.nextStep}`;
        await load(true);
      } catch (error) { if (at === generation && options.current()) {pending = body; showError(error); feedback.append(' Request reference: JEMS-' + body.operationId.toUpperCase() + '. Check this reference in your history before starting another request.');} }
      finally { busy = false; controls(); }
    })();
  };
  function open(requestKind: RequestKind, profileId: string | null = null, requestTopic = 'privacy') {
    if (busy || pending) {feedback.textContent = pending ? 'Check your earlier request or choose Start another request before changing its details.' : 'Let this request finish before changing the child or starting another. Your current request keeps its original scope.'; return;}
    pendingScope = profileId;
    kind.value = requestKind; scope.value = profileId ?? ''; topic.value = requestTopic;
    invalidScope = !!profileId && !!data && !data.profiles.includes(profileId);
    submit.disabled = !data || invalidScope;
    describe(); title.focus(); root.scrollIntoView({block: 'start'});
  }
  function clear() { generation++; data = null; next = ''; pending = null; pendingScope = undefined; invalidScope = false; history.replaceChildren(); scope.replaceChildren(); message.value = ''; feedback.textContent = ''; contact.replaceChildren(); more.hidden = true; operationId = crypto.randomUUID(); controls(); }
  describe();
  return {element: root, load, update, open, clear};
}
