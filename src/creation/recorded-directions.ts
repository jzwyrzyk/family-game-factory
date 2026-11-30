import firstSteps from './audio/first-steps.mp3?inline';
import tryAgain from './audio/try-again.mp3?inline';
import reachedTheGem from './audio/reached-the-gem.mp3?inline';
import welcome from './audio/welcome.mp3?inline';

export const INTRO_DIRECTIONS = 'Can you reach the gem? Choose arrows. Press Play. See what happens. You can skip for now.';
export const INTRO_TRY_AGAIN = 'Where did your dragon stop? Change a step and try again.';
export const INTRO_COMPLETE = 'You reached it! Your steps made that happen.';
export const STUDIO_WELCOME = 'Creative Studio. Make a scene, rebuild a scene, or try an experiment. Choose what you want to make.';

// Only authored text can select a clip. Typed names and other scene text keep
// the regular live or local-voice policy.
const clips = new Map([
  [INTRO_DIRECTIONS, firstSteps],
  [INTRO_TRY_AGAIN, tryAgain],
  [INTRO_COMPLETE, reachedTheGem],
  [STUDIO_WELCOME, welcome],
]);

export function studioDirectionRecording(text: string): Blob | undefined {
  const clip = clips.get(text);
  if (!clip) return undefined;
  const bytes = Uint8Array.from(atob(clip.slice(clip.indexOf(',') + 1)), character => character.charCodeAt(0));
  return new Blob([bytes], {type: 'audio/mpeg'});
}
