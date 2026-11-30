import {hostArtworkPath} from '../design-system/artwork';
import { createCollectionHeader as createPageHeader } from '../design-system/templates/collection';
import {createContextNavigation} from '../design-system/components/context-navigation';

export {createDestinationCard as destinationTile} from '../design-system/components/destination-card';
import {createDestinationCard as destinationTile} from '../design-system/components/destination-card';

export function installJourneySections(actions:{overview:()=>void;pals:()=>void;rewards:()=>void}){
 const routes=[['page-jems-journey','overview','My Journey'],['page-jems-pals','pals','My Pals'],['page-jems-rewards','rewards','Gems & achievements']] as const;
 for(const [pageId,current] of routes){
  const page=document.getElementById(pageId);if(!page)continue;
  page.classList.add('jems-world-page');
  const nav=createContextNavigation('My Journey sections', routes.map(([,key,label])=>({key,label,onOpen:actions[key]})), current);
  page.prepend(nav);
 }
 const overview=document.createElement('section');overview.className='jems-world-overview';overview.setAttribute('aria-label','My gems and Pals');
 const page=document.getElementById('page-jems-journey')!;
 page.querySelector('.jems-journey-hero')?.before(overview);
 if(!overview.isConnected)page.append(overview);
 // Rank details remain in the original component; disclosure does not change earned state.
 const trail=page.querySelector('.jems-journey-trail');
 if(trail){const details=document.createElement('details');details.className='jems-rank-details';const summary=document.createElement('summary');summary.textContent='Explore maker ranks';trail.before(details);details.append(summary);const heading=page.querySelector('.jems-journey-trail-heading');if(heading)details.append(heading);details.append(trail);}
 return {overview};
}

export function installPracticePage(actions:{scenes:()=>void;experiments:()=>void}){
 const page=document.getElementById('page-lab')!;
 const oldHeader=page.querySelector('.page-head')!;
 const back=document.createElement('button');
 back.type='button';
 back.onclick=()=>document.getElementById('studioNavHome')?.click();
 const header=createPageHeader(page, { title:oldHeader.querySelector('h1')!, description:oldHeader.querySelector('p')!, back, backLabel:'My Games' });
 oldHeader.replaceWith(header);

 const more=document.createElement('section');
 more.className='practice-more';
 const heading=document.createElement('h2');
 heading.id='practiceMoreTitle';
 heading.textContent='More to try';
 more.setAttribute('aria-labelledby',heading.id);
 const activities=document.createElement('div');
 activities.className='practice-more-activities';
 activities.append(
  destinationTile('journeyScenePractice','Rebuild a scene','Try some coding.',hostArtworkPath('creativeStudioTile'),actions.scenes),
  destinationTile('journeyExperimentPractice','Try an experiment','Make a guess. Try it out.',hostArtworkPath('creativeStudioTile'),actions.experiments)
 );
 more.append(heading,activities);
 document.getElementById('labActivity')!.after(more);
}
