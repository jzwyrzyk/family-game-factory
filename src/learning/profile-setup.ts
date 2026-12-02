import {gradeLabel} from './grades';
import {profileGrade} from './engine';
import type {LearnerProfile} from './types';
import './profile-setup.css';

const difficulties = {gentle:'Gentle', balanced:'Balanced', stretch:'Stretch'} as const;

/** The Parent Center owns the one learning-settings form. The child header
 * identifies the current explorer without exposing or duplicating that form. */
export function installLearningProfileSetup() {
  const FG=(window as any).FG;
  if(!FG?.store||FG.learningProfiles)return FG?.learningProfiles;
  function refresh() {
    const profile:LearnerProfile=FG.store.current();
    const heading=document.getElementById('parentLearningProfile'),note=document.getElementById('parentLearningSummary');
    if(heading)heading.textContent=`Learning settings for ${profile.name||'this player'}`;
    if(note)note.textContent=`${gradeLabel(profileGrade(profile))} · ${difficulties[profile.intensity as keyof typeof difficulties]||'Gentle'}`
      +(profile.learningSetupComplete?'':' · Choose a level and save to finish setup.');
  }
  // Retain the existing entry API for callers, using the ordinary guarded
  // parent route. Opening it never grants Parent Mode or changes a grade.
  function open() {
    if(FG.store.loadError||FG.store.adultProfileId||FG.learning?.active)return false;
    const entry=document.getElementById('studioMenuParent')||document.querySelector<HTMLElement>('footer [data-page="parent"]');
    if(!entry)return false;
    entry.click();FG.parentDashboard?.openTab('settings');return true;
  }
  window.addEventListener('factory-profile',refresh);
  window.addEventListener('factory-profile-choices',refresh);
  window.addEventListener('factory-learning-settings',refresh);
  refresh();
  FG.learningProfiles={open,refresh};
  return FG.learningProfiles;
}
