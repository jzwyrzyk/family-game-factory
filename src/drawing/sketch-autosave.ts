import {checkpointSketchDraft, type SketchCheckpoint, type SketchDraft} from './sketch-drafts';
import type {ArtGuard} from './library';

export type SketchSaveState = {kind:'idle'|'saving'|'saved'} | {kind:'failed';message:string};

/** Serialize local checkpoints while drawing remains responsive. A new edit
 * never changes an in-flight snapshot; success acknowledges only that snapshot. */
export function sketchAutosave(options: {
  owner: string;
  revision: number;
  guard: ArtGuard;
  state(state: SketchSaveState): void;
} & ({snapshot(): {input:Omit<SketchCheckpoint,'revision'>;canvas:HTMLCanvasElement};checkpoint?:never} | {checkpoint(revision:number):Promise<SketchDraft>;snapshot?:never})) {
  let revision = options.revision, change = 0, acknowledged = 0;
  let timer: ReturnType<typeof setTimeout> | undefined, due = 0, disposed = false;
  let flight: Promise<boolean> | undefined, failed = false, drain = false, nextDelay = 250;
  const pending = () => change !== acknowledged || Boolean(flight);
  const publish = (state: SketchSaveState) => {if (!disposed) options.state(state);};
  function clearTimer() {if (timer) clearTimeout(timer);timer=undefined;due=0;}
  function schedule(delay:number) {
    const next=performance.now()+delay;
    if (!timer || next<due) {
      clearTimer();due=next;timer=setTimeout(()=>{timer=undefined;void flush(false);},delay);
    }
  }
  async function flush(force=true): Promise<boolean> {
    clearTimer();
    if (flight) {if(force)drain=true;return flight;}
    if (disposed || !options.guard()) return false;
    if (change === acknowledged) return true;
    failed=false;drain=force;publish({kind:'saving'});
    flight=Promise.resolve().then(async () => {
      try {
        while (!disposed && change !== acknowledged) {
          if (!options.guard()) throw Error('Saving is paused. Reopen this drawing in its own profile.');
          const captured=change;
          let record:SketchDraft;
          if(options.checkpoint)record=await options.checkpoint(revision);
          else{
            const {input,canvas}=options.snapshot();
            record=await checkpointSketchDraft(options.owner,{...input,revision},canvas,options.guard);
          }
          revision=record.revision;acknowledged=captured;
          if (!drain) break;
        }
        if (!disposed && change===acknowledged) publish({kind:'saved'});
        return !disposed;
      } catch(error) {
        failed=true;
        publish({kind:'failed',message:(error as Error).message || 'This device could not save the latest changes.'});
        return false;
      } finally {
        flight=undefined;
        if (!disposed && !failed && change!==acknowledged) schedule(nextDelay);
      }
    });
    return flight;
  }
  return {
    get revision() {return revision;},
    pending,
    flush,
    changed(delay=250) {
      if (disposed) return;
      change++;nextDelay=delay;
      if (failed || flight) return;
      publish({kind:'saving'});
      // A continuous gesture has a bounded checkpoint interval. Completing it
      // shortens that interval, rather than extending a debounce indefinitely.
      schedule(delay);
    },
    dispose() {disposed=true;clearTimer();},
  };
}
