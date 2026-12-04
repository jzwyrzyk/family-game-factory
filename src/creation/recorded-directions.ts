import welcome from './audio/welcome.mp3?inline';
import chooseWhatToMake from './audio/choose-what-to-make.mp3?inline';

export const MAKE_SCENE_PROMPT = 'Choose what you want to make.';
export const STUDIO_WELCOME = 'Creative Studio. Make a scene, rebuild a scene, or try an experiment. ' + MAKE_SCENE_PROMPT;

// Only authored text can select a clip. Typed names and other scene text keep
// the regular live or local-voice policy.
const recordings = new Map([[STUDIO_WELCOME, welcome], [MAKE_SCENE_PROMPT, chooseWhatToMake]]);
export function studioDirectionRecording(text: string): Blob | undefined {
  const recording = recordings.get(text);
  if (!recording) return undefined;
  const bytes = Uint8Array.from(atob(recording.slice(recording.indexOf(',') + 1)), character => character.charCodeAt(0));
  return new Blob([bytes], {type: 'audio/mpeg'});
}
