import type {CompleteBackup} from './complete-backup';
import type {RecoveryPoint} from './recovery-format';

const rows=(value:unknown):any[]|null=>Array.isArray(value)?value:null;
const label=(value:unknown)=>String(value??'').replace(/[\r\n\t\u0000-\u001f\u007f]/g,' ');
const count=(value:any[]|null)=>value===null?'unavailable — see the preserved recovery records':String(value.length);
const recoveryFields:Record<string,string>={factoryStateRecoveryRaw:'profiles and learning progress',factoryWorkspaceRecoveryRaw:'saved native games',factoryStudioRecoveryRaw:'notebooks and conversations',factoryCreationRecoveryRaw:'coding scenes',factoryProblemSolvingRecoveryRaw:'problem-solving observations',factoryRewardsRecovery:'gem history',factoryPalsRecovery:'GEM Pals'};

/** A separate, readable index. It neither rewrites the archive nor re-encodes art.
 * Callers validate a complete archive before passing it here. Missing/damaged
 * domains are reported as unavailable, never silently counted as zero. */
export function backupGuide(progress:Record<string,any>,options:{origin:string;audience:string;createdAt:string;complete?:CompleteBackup;point?:RecoveryPoint}):string {
 const snapshot=options.complete,point=options.point,profiles=rows(progress.profiles);
 const preserved=Object.entries(recoveryFields).filter(([field])=>Object.hasOwn(progress,field));
 const lines=[
  'Jems — guide to your copy',
  '',
  `Copy type: ${snapshot?'complete recovery copy for this device':'progress-only copy for this device'}`,
  `Copy date: ${label(point?.createdAt??options.createdAt)}`,
  `Source: ${label(point?.scope.origin??options.origin)}`,
  `Workspace: ${(point?.scope.audience??options.audience)==='family'?'family players on this browser':'the selected private adult workspace'}`,
  ...(point?[`Recovery identity: ${label(point.id)}`,`Archive fingerprint (SHA-256): ${point.checksum}`]:[]),
  '',
  'What this copy covers',
  'Saved records available in this browser and the selected workspace at the copy date. It does not include another browser, device, family or private adult workspace.',
  snapshot?'The complete JSON file keeps original picture bytes, picture fingerprints, movement versions, drafts, saved game sources, notebooks, profiles and progress together. This guide is an index of those records.':'The progress JSON file includes saved profiles, learning progress and the available local game, notebook, scene, observation, gem and GEM Pal records. It does not include the separate original artwork database or prepared player libraries.',
  snapshot?.workshop?`Workshop originals are stored in the approved family workshop copy ${snapshot.workshop.pointId}, fingerprint ${snapshot.workshop.checksum}. A grown-up must restore this linked copy from the family workspace to recover playable versions. The JSON contains the reference. Keep both copies available.`:'Online account records, guardian checks, support requests, server logs, approved cloud copies and server-only workshop originals are separate. Use the family data request and approved recovery tools for those records.',
  'No online or all-device completeness is claimed. This copy does not delete anything. A downloaded copy is no longer protected by Parent Mode; keep it somewhere private.',
  '',
  'Record checks',
  preserved.length?'Some records need recovery. Their original preserved content is in the JSON file; the affected structured counts below are unavailable.':'No preserved-recovery warning fields were found. This does not prove that records absent from this browser exist nowhere else.',
  ...preserved.map(([field,name])=>`- ${name}: preserved under ${field}; repair is needed before an ordinary restore.`),
  `Players in this copy: ${count(profiles)}`,
  '',
 ];
 for(const profile of profiles??[]){
  const owner=String(profile.id),native=snapshot?.native?.find(row=>row.owner===owner)?.workspace??progress.factoryWorkspace;
  const nativeProjects=rows(native?.projects)?.filter(row=>row.owner===owner)??null,nativeIds=new Set(nativeProjects?.map(row=>row.id));
  const versions=rows(native?.revisions)?.filter(row=>nativeIds.has(row.projectId))??null;
  const notebook=snapshot?.notebooks?.find(row=>row.owner===owner)?.notebook??progress.factoryStudio;
  const sessions=rows(notebook?.sessions)?.filter(row=>row.owner===owner)??null;
  const chapters=notebook?rows(notebook.conversationChapters??[])?.filter(row=>row.owner===owner)??null:null;
  const scenes=snapshot?.creations?.find(row=>row.owner===owner)?.workspace??progress.factoryCreation;
  const sceneProjects=rows(scenes?.projects)?.filter(row=>row.owner===owner)??null,sceneIds=new Set(sceneProjects?.map(row=>row.id));
  const sceneVersions=rows(scenes?.revisions)?.filter(row=>sceneIds.has(row.projectId))??null,sceneDrafts=rows(scenes?.drafts)?.filter(row=>sceneIds.has(row.projectId))??null;
  const episodes=rows(progress.factoryProblemSolving?.episodes)?.filter(row=>row.owner===owner)??null;
  const drafts=rows(progress.factoryProblemSolving?.drafts)?.filter(row=>row.episode?.owner===owner)??null;
  const ledgers=rows(progress.factoryRewards?.data?.profiles),receipts=ledgers===null?null:rows(ledgers.find(row=>row.owner===owner)?.receipts??[]);
  const pals=rows(progress.factoryPals?.data?.profiles),pal=pals?.find(row=>row.owner===owner);
  const art=snapshot?.art.find(row=>row.owner===owner)?.bundle;
  lines.push(`Player: ${label(profile.name)||'Unnamed player'} (${label(owner)})`,
   `- Profile and learning record: included in progress.profiles (${profile.grade===undefined?'grade not recorded':'grade '+label(profile.grade)}).`,
   `- Native saved games: ${count(nativeProjects)}; saved versions: ${count(versions)}.`,
   `- Notebooks: ${count(sessions)}; saved conversation chapters: ${count(chapters)}. Original words remain in the JSON copy.`,
   `- Coding scenes: ${count(sceneProjects)}; saved versions: ${count(sceneVersions)}; drafts: ${count(sceneDrafts)}.`,
   `- Problem-solving episodes: ${count(episodes)}; unfinished drafts: ${count(drafts)}. These observations are not a general ability score.`,
   `- Gem receipts: ${count(receipts)}${receipts?`; recorded gem awards: ${receipts.reduce((total,row)=>total+(Number.isFinite(row.amount)?row.amount:0),0)}`:''}.`,
   `- GEM Pals: ${pals===null?'unavailable — see the preserved recovery records':String(rows(pal?.owned??[])?.length??0)}${pal?.activeId?`; selected Pal: ${label(pal.activeId)}`:''}.`,
   `- Local feedback notes: ${count(rows(progress.feedback)?.filter(row=>row.profile===owner)??null)}.`,
   art?`- Artwork: ${art.drawings.length} picture records; ${art.rigs.length} movement versions; ${art.drafts?.length??0} unfinished movement drafts.`:'- Original artwork: not included in this progress-only copy. Use a complete recovery copy.',
   '');
  for(const [kind,items] of [['Native game',nativeProjects],['Notebook',sessions],['Coding scene',sceneProjects]] as const){
   for(const item of items??[])lines.push(`${kind}: ${label(item.title??item.name??item.id)} [${label(item.id)}]`);
  }
  for(const picture of art?.drawings??[])lines.push(`Picture: ${label(picture.name)} [${label(picture.id)}]`,
   `  SHA-256: ${picture.sha256}; format: ${picture.mime}; created: ${label(picture.createdAt)}${picture.sourceId?`; original/source record: ${label(picture.sourceId)}`:''}${picture.archived?'; archived: yes':''}`);
  for(const rig of art?.rigs??[])lines.push(`Movement version: ${label(rig.id)}; picture: ${label(rig.assembly.sourceId)}; picture SHA-256: ${rig.assembly.sourceSha256}`);
  lines.push('');
 }
 if(point)lines.push('Parts in the complete JSON file',...point.parts.map(part=>`- ${part.name}: ${part.size} bytes; SHA-256 ${part.sha256}`),'');
 lines.push('Using this copy',
  'Keep this guide beside its JSON file. This guide cannot restore your work by itself. Do not edit the JSON file or its fingerprints.',
  'Open a complete copy only in a supported, approved recovery flow. Family beta does not accept recovery-file uploads; keep the original file and use existing on-device, approved cloud or workshop recovery options.',
  'If a copy is missing data or cannot be checked, keep the original browser and file. Ask the Jems team for recovery help before clearing browser storage.','');
 return lines.join('\n');
}
