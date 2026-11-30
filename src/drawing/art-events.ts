/** A committed local change is a wake-up signal, never a remote save receipt.
 * Keep pixels, names and editable source out of event/analytics payloads. */
export interface ArtChange {
  owner: string;
  kind: 'drawing' | 'rig' | 'movement-draft' | 'sketch-draft';
  id: string;
  operation: 'save' | 'delete';
  revision?: number;
}
export function artChanged(change: ArtChange) {
  if (typeof window !== 'undefined') window.dispatchEvent(new CustomEvent<ArtChange>('jems-art-changed', {detail: change}));
}
