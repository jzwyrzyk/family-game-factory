/** Host illustrations already used by the merged child experience. This registry
 * supplies presentation paths, never ownership or permission to use private art.
 * Gem Pals stay with pals/catalog + presentation-image (mask/provenance authority);
 * Spark/Nova ranks stay with brand/maker-identity. Do not flatten those registries. */
export const HOST_ARTWORK = {
  firstIdea: {path: './jems-art/spot_first_idea.webp', provenance: 'docs/brand/LIBRARY_V1_2.md'},
  companionWave: {path: './jems-art/character_spark_wave.webp', provenance: 'docs/brand/LIBRARY_V1_2.md'},
  blocks: {path: './jems-blocks.svg', provenance: 'docs/brand/README.md'},
  gemChest: {path: './jems-art/spot_safe_storage.webp', provenance: 'docs/brand/LIBRARY_V1_2.md'},
  creativeStudio: {path: './art/creative-studio/scene-and-code-v1.webp', provenance: 'docs/brand/README.md#creative-studio'},
  creativeStudioTile: {path: './art/creative-studio/scene-and-code-tile-v1.webp', provenance: 'docs/brand/README.md#creative-studio'},
  creativeStudioIntro: {path: './art/creative-studio/intro-backdrop-v1.webp', provenance: 'docs/brand/README.md#creative-studio'},
} as const;
export type HostArtwork = keyof typeof HOST_ARTWORK;
export function hostArtworkPath(key: HostArtwork): string { return HOST_ARTWORK[key].path; }
