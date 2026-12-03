import labels from './role-labels.json';
export const roleLabels=labels;
export type GameArtRole = keyof typeof roleLabels;

export function validateArtRoles(value: unknown): GameArtRole[] {
  if (!Array.isArray(value) || value.length < 1 || value.length > 8 ||
      value.some((role,i) => typeof role !== 'string' || !Object.hasOwn(roleLabels,role) || i > 0 && value[i-1] >= role))
    throw Error('INVALID_ART_ROLES');
  return [...value] as GameArtRole[];
}
export const gameArtSlot = (role:GameArtRole) => 'slot_'+role;
