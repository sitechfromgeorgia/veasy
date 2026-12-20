// The Bob studio anchor (tt_shorts/anchor.py): a local, wordless clip drawn behind the scene's own DOM content
// while that scene carries `s.anchor` (the hook's intro and the code-only anchor scene's sign-off). The clip is
// only a local file under the public dir; every visible word stays DOM text measured by the probe.
//
// Full-bleed across the scene band (or the card's picture area), under the canvas scrim and edge fade from
// media.tsx, so scene text keeps its contrast and the probe's over-a-picture ground bound passes. Colors are read
// inside the component (brand.ts live bindings). The illustrative label (N13) uses the pack's quiet media label
// and only shows when the clip says it is illustrative and carries a label.
import React from "react";
import { Loop, OffthreadVideo, staticFile } from "remotion";
import { alpha, CANVAS, FONT, LINE_STRONG, MUTED, PANEL, RADIUS, SIDE, W } from "./brand";
import type { Scene } from "./types";
import { useTheme } from "./ui";

const ABOVE_BAND = 36; // just under the header's progress rule (SCENE_TOP - 44 + 8), as in media.tsx (vertical: 212)
const CARD_PAD = 48; // NewsShort.tsx: the card's inner padding
const CARD_FOOT = 120; // NewsShort.tsx: the card's footer band
const SCRIM = 0.72; // the canvas over the clip: ink text keeps a contrast of about 7:1 (media.tsx)
const LABEL_PAD = 16;

/** The studio clip behind the scene's text (hook intro, anchor sign-off), full-bleed on the scene band (or card). */
export const AnchorBackdrop: React.FC<{ s: Scene }> = ({ s }) => {
  const { v } = useTheme();
  const a = s.anchor;
  if (!a) return null;
  const cards = v === "cards";
  const base = cards ? PANEL : CANVAS;
  // editorial and kinetic: the frame's full width, from under the header rule to the bottom of the scene band;
  // cards: the card's own picture area, clipped to its top corners (media.tsx)
  const box: React.CSSProperties = cards
    ? { left: -CARD_PAD, right: -CARD_PAD, top: -CARD_PAD, bottom: -(CARD_FOOT - 40 - 64), borderRadius: `${RADIUS}px ${RADIUS}px 0 0` }
    : { left: -SIDE, width: W, top: -ABOVE_BAND, bottom: 0 };
  const fade = cards
    ? `linear-gradient(to bottom, ${alpha(base, 0)} 70%, ${alpha(base, 1)} 100%)`
    : `linear-gradient(to bottom, ${alpha(base, 1)} 0px, ${alpha(base, 0)} 72px, ${alpha(base, 0)} calc(100% - 200px), ${alpha(base, 1)} 100%)`;
  // the 0.72 scrim keeps text contrast over any frame; lift the baked clip back so the studio reads through it
  const picture: React.CSSProperties = { position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover",
    filter: "brightness(1.28) saturate(1.05)" };
  const clip = <OffthreadVideo src={staticFile(a.src)} muted style={picture} />;
  const play = a.frames > 0 && a.frames < s.duration
    ? <Loop durationInFrames={Math.max(1, a.frames)}>{clip}</Loop>
    : clip;
  const label = a.illustrative && a.label ? a.label : null;
  const labelTop = s.type === "hook"; // the hook's lower-third panel covers the bottom of the clip
  return (
    <div style={{ position: "absolute", overflow: "hidden", ...box }}>
      {play}
      <div style={{ position: "absolute", inset: 0, background: alpha(base, SCRIM) }} />
      <div style={{ position: "absolute", inset: 0, background: fade }} />
      {label && (
        <div style={{ position: "absolute", left: SIDE + LABEL_PAD, top: labelTop ? (cards ? CARD_PAD + LABEL_PAD : ABOVE_BAND + LABEL_PAD) : undefined,
          bottom: labelTop ? undefined : LABEL_PAD, display: "flex", alignItems: "center", fontFamily: FONT, fontSize: 24,
          lineHeight: 1.2, color: MUTED, whiteSpace: "nowrap" }}>
          <span style={{ border: `2px solid ${LINE_STRONG}`, borderRadius: 999, padding: "6px 16px 8px", fontWeight: 600 }}>
            {label}
          </span>
        </div>
      )}
    </div>
  );
};
