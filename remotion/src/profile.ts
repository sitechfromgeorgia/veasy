// Layout profiles for Veasy's vertical (9:16) and horizontal (16:9) films.
// The vertical numbers are the existing 1080x1920 layout. Apply the active profile before a
// composition renders; components should read these live bindings or useProfile().

export type ProfileKey = "vertical" | "horizontal";

export interface Profile {
  aspect: string;
  W: number;
  H: number;
  FPS: number;
  SIDE: number;
  SCENE_TOP: number;
  SCENE_BOTTOM: number;
  CAPTION_BOTTOM: number;
  CAPTION_LEFT: number;
  CAPTION_RIGHT: number;
  RAIL_X: number | null;
  RAIL_Y: number | null;
  HAS_RAIL: boolean;
}

export const PROFILES: Record<ProfileKey, Profile> = {
  vertical: {
    aspect: "9:16", W: 1080, H: 1920, FPS: 30,
    SIDE: 64, SCENE_TOP: 248, SCENE_BOTTOM: 1380,
    CAPTION_BOTTOM: 1552, CAPTION_LEFT: 140, CAPTION_RIGHT: 908,
    RAIL_X: 940, RAIL_Y: 1100, HAS_RAIL: true,
  },
  horizontal: {
    aspect: "16:9", W: 1920, H: 1080, FPS: 30,
    SIDE: 96, SCENE_TOP: 160, SCENE_BOTTOM: 800,
    CAPTION_BOTTOM: 920, CAPTION_LEFT: 96, CAPTION_RIGHT: 1824,
    RAIL_X: null, RAIL_Y: null, HAS_RAIL: false,
  },
};

export const DEFAULT_PROFILE: ProfileKey = "vertical";

// Live bindings (same idea as brand.ts's colours): vertical defaults preserve existing renders.
export let aspect = PROFILES.vertical.aspect;
export let W = PROFILES.vertical.W;
export let H = PROFILES.vertical.H;
export let FPS = PROFILES.vertical.FPS;
export let SIDE = PROFILES.vertical.SIDE;
export let SCENE_TOP = PROFILES.vertical.SCENE_TOP;
export let SCENE_BOTTOM = PROFILES.vertical.SCENE_BOTTOM;
export let CAPTION_BOTTOM = PROFILES.vertical.CAPTION_BOTTOM;
export let CAPTION_LEFT = PROFILES.vertical.CAPTION_LEFT;
export let CAPTION_RIGHT = PROFILES.vertical.CAPTION_RIGHT;
export let RAIL_X = PROFILES.vertical.RAIL_X;
export let RAIL_Y = PROFILES.vertical.RAIL_Y;
export let HAS_RAIL = PROFILES.vertical.HAS_RAIL;

export function profileFor(name?: string | null): Profile {
  const key = (name || DEFAULT_PROFILE) as ProfileKey;
  if (key in PROFILES) return PROFILES[key];
  const byAspect = Object.values(PROFILES).find((p) => p.aspect === name);
  if (byAspect) return byAspect;
  throw new Error(`unknown layout profile ${String(name)}`);
}

export function applyProfile(p?: Partial<Profile> | ProfileKey | null): Profile {
  const next: Profile = typeof p === "string" ? profileFor(p) : { ...PROFILES.vertical, ...(p || {}) };
  aspect = next.aspect;
  W = next.W;
  H = next.H;
  FPS = next.FPS;
  SIDE = next.SIDE;
  SCENE_TOP = next.SCENE_TOP;
  SCENE_BOTTOM = next.SCENE_BOTTOM;
  CAPTION_BOTTOM = next.CAPTION_BOTTOM;
  CAPTION_LEFT = next.CAPTION_LEFT;
  CAPTION_RIGHT = next.CAPTION_RIGHT;
  RAIL_X = next.RAIL_X;
  RAIL_Y = next.RAIL_Y;
  HAS_RAIL = next.HAS_RAIL;
  return next;
}
