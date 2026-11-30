/** Canonical, static public story. No family data, remote calls or capability claims. */
export const ABOUT_JEMS = {
  title: 'About jems',
  heading: 'Room for little ideas',
  mission: 'Children lead the ideas. jems helps them make, try and discover.',
  introduction: 'A place for children to turn their own ideas into games, artwork and playful discoveries.',
  founderHeading: 'A family idea',
  founder: 'jems starts with family. Its name is inspired by my children, and its purpose is simple: give children’s ideas room to grow.',
  founderAttribution: 'Joseph, the parent behind jems',
  possibilities: 'A funny thought can become a game. A drawing can become a creation to keep. A first try can lead to a new question.',
  agency: 'Children lead the creative choices. jems helps them explore what they mean, try things out and choose what to keep. There is room to wonder, change their minds and try again.',
  values: [
    {title: 'Imagine', text: 'Start with their idea. A little “what if?” has room to become something of their own.'},
    {title: 'Make', text: 'Draw, build a scene, explore movement or try a game. Their choices shape what happens.'},
    {title: 'Try again', text: 'Notice what happened, change a little, and choose what to keep. A first try is a beginning.'},
  ],
  grownupsHeading: 'Grown-ups are part of the adventure',
  grownups: 'During the family beta, a grown-up supervises play. Our youngest makers create together with a grown-up. For parents brings together the available learning settings, permissions and ways to look after your family’s work.',
  betaHeading: 'We are growing together',
  beta: 'We’re still building and learning, too. Our family beta is for a small group of invited families who will help make jems clearer, more useful and more fun to create with. If something is confusing, breaks or doesn’t feel right, we’d like to hear from you.',
  contact: 'Contact the jems team',
  illustration: 'jems-art/spot_first_idea.webp',
} as const;

export function escapeAboutText(value: string): string {
  return value.replace(/[&<>"']/g, character => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[character]!));
}

/** Used by the public hub and the separately packaged public front door. */
export function aboutJemsHtml(): string {
  const a = ABOUT_JEMS, e = escapeAboutText;
  return `<p class="eyebrow">${e(a.title)}</p><h1>${e(a.heading)}</h1><p class="lead about-mission">${e(a.mission)}</p><p>${e(a.introduction)}</p>` +
    `<img class="about-illustration" src="/welcome-assets/${a.illustration}" alt="" width="400" height="400">` +
    `<section><h2>${e(a.founderHeading)}</h2><p>${e(a.founder)}</p><p class="about-attribution">${e(a.founderAttribution)}</p><p>${e(a.possibilities)}</p><p>${e(a.agency)}</p></section>` +
    `<div class="about-values">${a.values.map(value => `<section class="ops"><h2>${e(value.title)}</h2><p>${e(value.text)}</p></section>`).join('')}</div>` +
    `<section><h2>${e(a.grownupsHeading)}</h2><p>${e(a.grownups)}</p></section><section><h2>${e(a.betaHeading)}</h2><p>${e(a.beta)}</p></section>` +
    `<div class="actions"><a class="primary" href="/contact">${e(a.contact)}</a><a class="secondary" href="/login">Family login</a></div>`;
}
