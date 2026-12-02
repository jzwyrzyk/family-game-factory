import './control-gestures.css';

/** Native game buttons own their hold/tap gesture. Long-press selection and
 * context menus must not steal that gesture, including inside a retained
 * game's shadow root. Reading text and editable fields remain ordinary DOM. */
export function installGameControlGestures(target: HTMLElement) {
  const controller = new AbortController();
  let disposed = false;
  target.classList.add('jems-game-controls');
  const preventControlGesture = (event: Event) => {
    for (const node of event.composedPath()) {
      if (node === target) break;
      if (node instanceof Element && node.matches('button,[role="button"]')) {
        event.preventDefault();
        return;
      }
    }
  };
  for (const type of ['contextmenu', 'selectstart', 'dragstart']) {
    target.addEventListener(type, preventControlGesture, {capture: true, signal: controller.signal});
  }
  return () => {
    if (disposed) return;
    disposed = true;
    controller.abort();
    target.classList.remove('jems-game-controls');
  };
}
