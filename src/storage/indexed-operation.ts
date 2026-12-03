// A suspended browser can stop delivering IndexedDB events. Each operation must
// release its caller even when the final event is lost. A timeout is never a
// receipt: the caller must reconcile the saved version before claiming success.
export async function storageDeadline<T>(work: Promise<T>, message: string, cancel?: () => void): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const expired = new Promise<never>((_, reject) => {
    timer = setTimeout(() => {
      reject(Error(message));
      cancel?.();
    }, 15_000);
  });
  try { return await Promise.race([work, expired]); }
  finally { clearTimeout(timer); }
}

function abort(transaction: IDBTransaction | null) {
  try { transaction?.abort(); }
  catch { /* A completed transaction can only be reconciled by reading it. */ }
}

export async function openLocalDatabase(
  request: IDBOpenDBRequest,
  upgrade: (database: IDBDatabase, transaction: IDBTransaction) => void,
  message: string,
): Promise<IDBDatabase> {
  let abandoned = false;
  let upgrading: IDBTransaction | null = null;
  const cancel = () => { abandoned = true; abort(upgrading); };
  const opened = new Promise<IDBDatabase>((resolve, reject) => {
    request.onblocked = () => { cancel(); reject(Error(message)); };
    request.onupgradeneeded = () => {
      upgrading = request.transaction;
      if (abandoned) { abort(upgrading); return; }
      try { upgrade(request.result, upgrading!); }
      catch (error) { cancel(); reject(error); }
    };
    request.onerror = () => reject(request.error ?? Error(message));
    request.onsuccess = () => {
      if (abandoned) { request.result.close(); return; }
      request.result.onversionchange = () => request.result.close();
      resolve(request.result);
    };
  });
  return storageDeadline(opened, message, cancel);
}

export async function completeLocalTransaction<T>(
  transaction: IDBTransaction,
  work: (transaction: IDBTransaction) => T | Promise<T>,
  message: string,
): Promise<T> {
  const finished = new Promise<void>((resolve, reject) => {
    transaction.oncomplete = () => resolve();
    transaction.onabort = transaction.onerror = () => reject(transaction.error ?? Error(message));
  });
  // Start work before yielding. WebKit can deactivate the transaction once
  // the creating task yields without submitting an initial request.
  try {
    const [value] = await storageDeadline(Promise.all([work(transaction), finished]), message);
    return value;
  } catch (error) {
    void finished.catch(() => {});
    abort(transaction);
    throw error;
  }
}
