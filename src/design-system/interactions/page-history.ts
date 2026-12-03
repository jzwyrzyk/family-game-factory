/** Browser entries hold only the page and an optional opaque saved item. Opening
 * a history entry always goes through its feature's existing guarded action. */
export interface HistoryPage { page: string; item?: string }
interface PageEntry extends HistoryPage { owner: string; index: number; series: string }
const key = 'jemsPage';
const samePage = (a: HistoryPage | null, b: HistoryPage) => a?.page === b.page && a.item === b.item;
function readEntry(state: any): PageEntry | undefined {
  const entry = state?.[key];
  if (entry && typeof entry.page === 'string' && typeof entry.owner === 'string' &&
      (entry.item === undefined || typeof entry.item === 'string') && typeof entry.series === 'string' &&
      Number.isSafeInteger(entry.index) && entry.index >= 0) return entry;
}

export function installPageHistory(host: {
  owner(): string;
  current(): HistoryPage | null;
  open(target: HistoryPage): void | Promise<void>;
  home: HistoryPage;
  direct?: HistoryPage;
  report(text: string): void;
}) {
  // A fresh document navigation to the same URL may carry the old entry in
  // Chromium. Only reload and browser traversal should resume its view.
  const navigation = performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming | undefined;
  const activation = (window as Window & { navigation?: { activation?: NavigationActivation | null } }).navigation?.activation;
  // The Navigation API also identifies the committed document when navigation
  // timing entries are unavailable. Never classify the URL or its marker as a reload.
  const kind = navigation?.type ?? activation?.navigationType;
  const previous = kind === 'reload' || kind === 'back_forward' || kind === 'traverse'
    ? readEntry(history.state) : undefined;
  const initial = host.direct ?? host.current() ?? host.home;
  let entry: PageEntry = previous ?? { ...initial, owner: host.owner(), index: 0, series: crypto.randomUUID() };
  let restoring = false, queued: PageEntry | undefined;
  let reversing: number | undefined;
  let pending: { hash: string; entry: PageEntry } | undefined;
  function replace(next: PageEntry) {
    history.replaceState({ ...history.state, [key]: next }, '');
    entry = next;
  }
  function commitFragment() {
    // Match the native location against the navigation this document started.
    // The URL is committed before hashchange is delivered in some engines.
    if (!pending || location.hash !== pending.hash) return false;
    replace(pending.entry);
    pending = undefined;
    queueMicrotask(record);
    return true;
  }
  function record() {
    if (pending || restoring || reversing !== undefined) return;
    const page = host.current(), owner = host.owner();
    if (!page || (entry.owner === owner && samePage(entry, page))) return;
    // Ask the browser to create a genuine fragment-navigation entry. WebKit
    // can fail to reload or leave a document with synthetic pushState entries.
    const hash = '#jems-view-' + crypto.randomUUID();
    pending = { hash, entry: { ...page, owner, series: entry.series, index: entry.index + 1 } };
    location.hash = hash;
    commitFragment();
  }
  async function restore(target: PageEntry, reload = false) {
    if (restoring) { queued = target; return; }
    restoring = true;
    try {
      const page = target.owner === host.owner() ? {page: target.page, item: target.item} : host.home;
      if (!samePage(host.current(), page)) {
        if (document.querySelector('dialog[open]')) throw Error('Close the open window to leave this page.');
        await host.open(page);
      }
      if (!samePage(host.current(), page)) throw Error('Finish the current activity or use its exit to leave.');
      entry = target;
      if (target.owner !== host.owner()) replace({ ...page, owner: host.owner(), series: target.series, index: target.index });
    } catch (error) {
      host.report(error instanceof Error ? error.message : 'This page could not open.');
      if (!queued && !reload && target.series === entry.series && target.index !== entry.index) {
        reversing = entry.index;
        history.go(entry.index - target.index);
      } else if (!queued) {
        replace({...(host.current() ?? host.home), owner: host.owner(), series: target.series, index: target.index});
      }
    } finally {
      restoring = false;
      const next = queued; queued = undefined;
      if (next) void restore(next);
    }
  }
  // Observe only the actual page hosts. Components can change nested panels or
  // update accessible labels without generating browser entries.
  const observer = new MutationObserver(record);
  for (const page of document.querySelectorAll('main > .page')) {
    observer.observe(page, {attributes: true, attributeFilter: ['hidden', 'class']});
  }
  window.addEventListener('hashchange', event => {
    // Bind only the entry created by this document, once the browser commits
    // it. A pasted or traversed URL alone never selects an owner or a project.
    if (event.newURL === location.href) commitFragment();
  });
  window.addEventListener('popstate', event => {
    if (commitFragment()) return;
    pending = undefined;
    const target = readEntry(event.state);
    if (!target) return;
    if (reversing === target.index) { reversing = undefined; return; }
    reversing = undefined;
    void restore(target);
  });
  window.addEventListener('factory-profile', () => queueMicrotask(record));
  if (previous) void restore(previous, true);
  else {
    replace(entry);
    if (host.direct) void restore(entry, true);
  }
}
