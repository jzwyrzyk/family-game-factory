import {ABOUT_JEMS} from '../brand/about-jems';
import {hostArtworkPath} from '../design-system/artwork';
import {createAction} from '../design-system/components/action';

/** Informational presentation only; the Parent Center keeps all access authority. */
export function createParentAbout(options: {entry: boolean; onHelp(): void}): HTMLElement {
  const make = <K extends keyof HTMLElementTagNameMap>(tag: K, text = '', className = '') => {
    const element = document.createElement(tag); element.textContent = text; element.className = className; return element;
  };
  const a = ABOUT_JEMS, root = make('div', '', 'pc-about');
  const hero = make('section', '', 'pc-card pc-about-hero'), intro = make('div');
  intro.append(make('h2', a.title), make('p', a.heading, 'pc-about-heading'), make('p', a.mission, 'pc-about-mission'), make('p', a.introduction));
  const illustration = make('img'); illustration.src = options.entry ? '/welcome-assets/' + a.illustration : hostArtworkPath('firstIdea'); illustration.alt = ''; illustration.width = 240; illustration.height = 240;
  hero.append(intro, illustration); root.append(hero);
  const story = make('section', '', 'pc-card'); story.append(make('h2', a.founderHeading), make('p', a.founder), make('p', a.founderAttribution, 'pc-detail'), make('p', a.possibilities), make('p', a.agency)); root.append(story);
  const values = make('div', '', 'pc-card-grid');
  for (const value of a.values) {const section = make('section', '', 'pc-card'); section.append(make('h3', value.title), make('p', value.text)); values.append(section);}
  root.append(values);
  for (const [title, text] of [[a.grownupsHeading, a.grownups], [a.betaHeading, a.beta]]) {const section = make('section', '', 'pc-card'); section.append(make('h2', title), make('p', text)); root.append(section);}
  const actions = make('div', '', 'pc-links');
  actions.append(createAction({label: a.contact, variant: 'primary', onPress: options.onHelp}));
  root.append(actions); return root;
}
