import React, { useMemo } from "react";
import { AbsoluteFill, Html5Audio, interpolate, Sequence, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import {
  alpha, applyBrand, CANVAS, CAPTION_BOTTOM, fill, FONT, GRID, H, HAS_RAIL, INK, LINE, LINE_STRONG, MUTED, PANEL, RADIUS, RAIL_X,
  SCENE_BOTTOM, SCENE_TOP, SIDE, TICKER, W,
} from "./brand";
import { applyProfile } from "./profile";
import { Captions } from "./Captions";
import { useFontsLoaded } from "./fonts";
import { LoopBack, loopSpeed, musicLevel, OutroChip, SwipeSlot } from "./outro";
import { FrozenParallax, OneTakeBand, Parallax, Thread } from "./onetake";
import { motifCell, motifMark } from "./motif";
import { AnchorBackdrop } from "./Anchor";
import { SCENES } from "./scenes";
import type { Scene, ShortProps, Transition } from "./types";
import { Probe } from "./Probe";
import { sweepOf, ThreadLayer } from "./thread";
import { VignetteLayer } from "./vignette";
import { captionTopOf, Chip, Dot, flowOf, Logo, measure, Theme, useStyle, useTheme } from "./ui";
import { directionalBlur } from "./motion_blur";

const EXIT = 7; // frames a scene takes to leave
const CARD_PAD = 48;

/** The canvas and its texture, drifting slowly: this video's motif (grid, diagonal, dots, rules, plain or the story's
 *  own icon tiled), always in the pack's faint grid color. */
export const Background: React.FC = () => {
  const { motif } = useStyle();
  const { props } = useTheme();
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const tile = motif === "icons" ? props.motifIcon : null;
  const cell = motifCell(motif, !!tile);
  const pan = interpolate(frame, [0, durationInFrames], [0, cell]);
  const mark = motifMark(motif, cell, tile);
  return (
    <AbsoluteFill style={{ background: CANVAS }}>
      <svg width={W} height={H + cell} style={{ position: "absolute", top: -cell + pan }}>
        <defs>
          <pattern id="g" width={cell} height={cell} patternUnits="userSpaceOnUse">{mark}</pattern>
        </defs>
        <rect width={W} height={H + cell} fill="url(#g)" />
      </svg>
      <AbsoluteFill style={{ background: `radial-gradient(ellipse at 50% 36%, ${alpha(CANVAS, 0)} 45%, ${alpha(CANVAS, 0.9)} 100%)` }} />
    </AbsoluteFill>
  );
};

/** Brand, date, weekday, time and category; the rule fills as the video plays, the red dot is "now". */
const Header: React.FC = () => {
  const { props } = useTheme();
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const wide = W > H;
  const ruleY = SCENE_TOP - 44; // 204 vertical, 116 horizontal: just under the header block
  const top = wide ? 48 : 80;
  const logoSize = wide ? 64 : 88;
  const dateSize = wide ? 32 : 40;
  const metaSize = wide ? 26 : 30;
  const x = (W - 2 * SIDE) * (frame / Math.max(1, durationInFrames - 1));
  const logoW = props.brand.logo === "svg" ? (wide ? 260 : 360) : logoSize + 24 + measure(props.brand.wordmark.text, 700) * (logoSize / 200);
  const maxMetaW = Math.max(240, W - 2 * SIDE - logoW - 24);
  const fullMeta = `${props.date.weekday} · ${props.date.time} · ${props.category}`;
  const compactMeta = `${props.date.time} · ${props.category}`;
  const metaLine = measure(fullMeta, 400) * (metaSize / 100) <= maxMetaW ? fullMeta : compactMeta;
  return (
    <>
      <div style={{ position: "absolute", left: SIDE, right: SIDE, top, display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 24 }}>
        <div data-probe="header" style={{ height: logoSize, display: "flex", alignItems: "center", flexShrink: 0 }}>
          <Logo place="header" size={logoSize} />
        </div>
        <div data-probe="header" style={{ flex: "1 1 auto", minWidth: 0, maxWidth: maxMetaW, textAlign: "right", fontFamily: FONT }}>
          <div style={{ fontWeight: 700, fontSize: dateSize, lineHeight: 1.2, color: INK, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{props.date.date}</div>
          <div style={{ fontWeight: 400, fontSize: metaSize, lineHeight: 1.4, color: MUTED, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{metaLine}</div>
        </div>
      </div>
      {props.chapters && props.chapters.length > 1 ? <ChapterBar chapters={props.chapters} /> : (
        <>
          <div style={{ position: "absolute", left: SIDE, right: SIDE, top: ruleY, height: 4, background: LINE }} />
          <div style={{ position: "absolute", left: SIDE, top: ruleY, height: 4, width: x, background: INK }} />
          <div style={{ position: "absolute", left: SIDE + x - 10, top: ruleY - 8 }}><Dot size={20} /></div>
        </>
      )}
    </>
  );
};

const two = (n: number) => String(n).padStart(2, "0");

/** The chapters (tt_shorts/chapters.py), where the progress rule was: "01 / 03" and one segment a chapter, as long
 *  as the chapter; past ones full ink, the current one filling, the accent dot at its head ("now"). */
const ChapterBar: React.FC<{ chapters: { from: number; to: number }[] }> = ({ chapters }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const wide = W > H;
  const ruleY = SCENE_TOP - 44;
  const k = chapters.reduce((a, c, i) => (frame >= c.from ? i : a), 0);
  const gap = 12, label = wide ? 112 : 132;
  const left = SIDE + label, width = W - SIDE - left - gap * (chapters.length - 1);
  const total = Math.max(1, chapters[chapters.length - 1].to - chapters[0].from);
  let x = left, head = left;
  const segs = chapters.map((c, i) => {
    const w = (width * (c.to - c.from)) / total;
    const done = interpolate(frame, [c.from, Math.min(c.to, durationInFrames) - 1], [0, 1],
      { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
    const seg = { x, w, done };
    if (i === k) head = x + w * done;
    x += w + gap;
    return seg;
  });
  // the number changes with a short lift as a chapter begins
  const lift = interpolate(frame - chapters[k].from, [0, 8], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <>
      <div data-probe="header" style={{ position: "absolute", left: SIDE, top: ruleY - 16, height: wide ? 28 : 36, display: "flex", alignItems: "center",
        fontFamily: FONT, fontWeight: 700, fontSize: wide ? 24 : 30, lineHeight: 1, whiteSpace: "nowrap" }}>
        <span style={{ color: INK, display: "inline-block", transform: `translateY(${lift * 8}px)`, opacity: 1 - lift * 0.6 }}>{two(k + 1)}</span>
        <span style={{ color: MUTED }}>{` / ${two(chapters.length)}`}</span>
      </div>
      {segs.map((sg, i) => (
        <React.Fragment key={i}>
          <div style={{ position: "absolute", left: sg.x, top: ruleY, height: 4, width: sg.w, background: LINE, borderRadius: 2 }} />
          <div style={{ position: "absolute", left: sg.x, top: ruleY, height: 4, width: sg.w * sg.done, background: INK, borderRadius: 2 }} />
        </React.Fragment>
      ))}
      <div style={{ position: "absolute", left: head - 10, top: ruleY - 8 }}><Dot size={20} /></div>
    </>
  );
};

/** The cut between scenes, drawn over the new scene: "line" sweeps an ink line with the dot across, "panel" wipes an
 *  ink panel through (kinetic's own), "shutter" sweeps horizontal ink slats, "blind" rotates vertical slats.
 *  The other transitions move the scene itself (sceneMotion). */
const Cut: React.FC = () => {
  const frame = useCurrentFrame();
  const { props } = useTheme();
  const tr = props.transition ?? "line";
  const n = enterFrames(props);
  if (tr === "meter") return frame > n + METER_STAGGER ? null : <Meter t={frame} n={n} fall />;
  if (tr === "shutter") {
    if (frame > n + 6) return null;
    const band = SCENE_BOTTOM - SCENE_TOP;
    const slats = 6;
    const h = band / slats;
    const [fx] = flowOf(props.style, [1, 0]);
    return (
      <div style={{ position: "absolute", left: 0, top: SCENE_TOP, width: W, height: band, overflow: "hidden", pointerEvents: "none" }}>
        {Array.from({ length: slats }).map((_, i) => {
          const delay = (i * 4) / slats;
          const p = interpolate(frame - delay, [0, n], [1, 0], {
            extrapolateLeft: "clamp", extrapolateRight: "clamp",
            easing: (x) => 1 - Math.pow(1 - x, 3),
          });
          const x = fx < 0 ? (1 - p) * -W : (1 - p) * W;
          return (
            <div key={i} style={{
              position: "absolute", left: x, top: i * h, width: W, height: h + 1,
              background: INK,
            }} />
          );
        })}
      </div>
    );
  }
  if (tr === "blind") {
    if (frame > n + 6) return null;
    const band = SCENE_BOTTOM - SCENE_TOP;
    const count = 8;
    const gap = 8;
    const w = (W - 2 * SIDE - gap * (count - 1)) / count;
    const [fx] = flowOf(props.style, [1, 0]);
    return (
      <div style={{ position: "absolute", left: 0, top: SCENE_TOP, width: W, height: band, overflow: "hidden", pointerEvents: "none" }}>
        {Array.from({ length: count }).map((_, i) => {
          const order = fx < 0 ? count - 1 - i : i;
          const delay = (order * 5) / count;
          const p = interpolate(frame - delay, [0, n], [1, 0], {
            extrapolateLeft: "clamp", extrapolateRight: "clamp",
            easing: (x) => 1 - Math.pow(1 - x, 3),
          });
          return (
            <div key={i} style={{
              position: "absolute", left: SIDE + i * (w + gap), top: 0, width: w * p, height: band,
              background: INK, transformOrigin: fx < 0 ? "right center" : "left center",
            }} />
          );
        })}
      </div>
    );
  }
  if (frame > n || (tr !== "line" && tr !== "panel")) return null;
  const [fx, fy] = flowOf(props.style, [1, 0]); // the sweep moves along the director's current (today: to the right)
  const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
  const p = interpolate(frame, [0, n], [0, 1], { ...clamp, easing: (x) => 1 - Math.pow(1 - x, 3) });
  const band = SCENE_BOTTOM - SCENE_TOP;
  if (fy !== 0) { // the current is up: the panel and the line rise through the scene band
    const y = (band * (1 - 2 * p)) * -fy;
    if (tr === "panel") {
      return (
        <div style={{ position: "absolute", left: 0, top: SCENE_TOP, width: W, height: band, overflow: "hidden" }}>
          <div style={{ position: "absolute", left: 0, top: y, width: W, height: band, background: INK }} />
        </div>
      );
    }
    const top = interpolate(p, [0, 1], fy < 0 ? [SCENE_BOTTOM, SCENE_TOP - 24] : [SCENE_TOP - 24, SCENE_BOTTOM]);
    return (
      <div style={{ position: "absolute", left: SIDE, right: SIDE, top,
        display: "flex", alignItems: "center" }}>
        <div style={{ flex: 1, height: 4, background: INK }} /><Dot size={20} />
      </div>
    );
  }
  const x = interpolate(p, [0, 1], [-W, W]) * fx;
  if (tr === "panel") {
    return <div style={{ position: "absolute", left: x, top: SCENE_TOP, width: W, height: SCENE_BOTTOM - SCENE_TOP, background: INK }} />;
  }
  return ( // the dot leads the line
    <div style={{ position: "absolute", left: x, top: SCENE_TOP - 24, width: W, display: "flex", alignItems: "center",
      flexDirection: fx < 0 ? "row-reverse" : "row" }}>
      <div style={{ flex: 1, height: 4, background: INK }} /><Dot size={20} />
    </div>
  );
};

const METER_BARS = 14;
const METER_STAGGER = 6; // frames between the first bar's move and the last's
// each bar's peak, a share of the scene band: an equaliser's uneven row (fixed, so every render draws the same)
const METER_PEAKS = [0.72, 0.94, 0.81, 1, 0.66, 0.9, 0.78, 0.97, 0.7, 0.88, 1, 0.75, 0.92, 0.8];

/** The meter wipe (transition "meter"): equaliser bars in ink rise from the bottom of the scene band over the old
 *  scene's last frames, then fall away from the new one, each bar a little after its neighbour. `t` counts frames
 *  into the rise (the old scene's exit) or the fall (the new scene's entrance); `n` is how long each takes. */
const Meter: React.FC<{ t: number; n: number; fall?: boolean; stagger?: number }> = ({ t, n, fall = false, stagger = METER_STAGGER }) => {
  const [fx] = flowOf(useTheme().props.style, [1, 0]); // the bars ripple along the current (today: left to right)
  const band = SCENE_BOTTOM - SCENE_TOP;
  const gap = 12;
  const w = (W - 2 * SIDE - gap * (METER_BARS - 1)) / METER_BARS;
  return (
    <div style={{ position: "absolute", left: 0, top: SCENE_TOP, width: W, height: band, overflow: "hidden", pointerEvents: "none" }}>
      {METER_PEAKS.map((peak, i) => {
        const order = fx < 0 ? METER_BARS - 1 - i : i;
        const delay = (order * stagger) / (METER_BARS - 1);
        const p = interpolate(t - delay, [0, n], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp",
          easing: (x) => (fall ? x * x : 1 - Math.pow(1 - x, 3)) });
        const h = band * peak * (fall ? 1 - p : p);
        return <div key={i} style={{ position: "absolute", left: SIDE + i * (w + gap), bottom: 0, width: w, height: h,
          background: INK, borderRadius: "6px 6px 0 0" }} />;
      })}
    </div>
  );
};

/** The meter's rise, over the outgoing scene's exit (after its settled frame: the probe and the stills never see
 *  it); its fall is the next scene's Cut. */
const MeterRise: React.FC<{ duration: number }> = ({ duration }) => {
  const frame = useCurrentFrame();
  const from = duration - EXIT;
  return frame < from ? null : <Meter t={frame - from} n={EXIT - 3} stagger={3} />;
};

const ENTER = 10; // frames a scene takes to come in (a director's motion.enter_frames replaces it)
const enterFrames = (p: ShortProps) => p.style?.motion?.enter_frames ?? ENTER;
// the cuts that move the scene itself (sceneMotion); a scene shorter than the move degrades to a cut
const MOVES: Transition[] = ["maskwipe", "gridsplit", "scalethrough"];
const CLAMP = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

const CARRY_EXEMPT = new Set<Transition>(["slide", "push", "fade", "one-take", "cut", "object", "scalethrough"]);

/** How the scene itself enters and leaves for a transition (frame is the scene's own, left is the slot's x).
 *  wipe: revealed left to right · slide: a short slide and fade · push: the old scene leaves left, the new one
 *  comes from the right · dot: an iris opens from the header's progress dot · cut, line, panel: the scene fades out.
 *  maskwipe: a soft-edged horizontal mask sweeps the new scene in · scalethrough: the old scene scales up and fades
 *  through · gridsplit: the old scene breaks into four panels that slide apart (SceneSlot draws them). */
const sceneMotion = (tr: Transition, frame: number, s: Scene, first: boolean, last: boolean, total: number, left: number,
  p: ShortProps, fps: number, cards = false) => {
  const ease = (t: number) => 1 - Math.pow(1 - t, 3);
  const n = enterFrames(p);
  const plain = MOVES.indexOf(tr) >= 0 && s.duration < n; // too short for the move: a cut
  const dm = p.style?.motion;
  const rawSpring = dm ? spring({ frame, fps, config: { damping: dm.damping, stiffness: dm.stiffness, mass: 0.8 } }) : 0;
  const enterVal = first || plain ? 1
    : dm ? (frame >= n ? 1 : Math.min(1.06, rawSpring))
    : ease(interpolate(frame, [0, n], [0, 1], CLAMP));
  const enter = Math.max(0, Math.min(1, enterVal));
  const outRaw = interpolate(frame, [s.duration - EXIT, s.duration], [0, 1], CLAMP);
  const out = last || tr === "cut" || tr === "one-take" || plain ? 1 : 1 - outRaw * outRaw;
  const style: React.CSSProperties = {};
  let dx = 0, dy = (1 - out) * -48;
  if (p.style?.flow) {
    const [ex, ey] = p.style.flow;
    dx = (1 - out) * 56 * ex;
    dy = (1 - out) * 48 * ey;
  }
  let opacity = out, scale = 1;
  // a director's current moves every directional cut one way; without one, today's: wipe to the right, slide and
  // push to the left
  const [wx, wy] = flowOf(p.style, [1, 0]);
  const [mx, my] = flowOf(p.style, [-1, 0]);
  if (tr === "wipe" && enter < 1) {
    const k = `${(1 - enter) * 100}%`;
    style.clipPath = wy !== 0 ? `inset(${k} 0 0 0)` : wx < 0 ? `inset(0 0 0 ${k})` : `inset(0 ${k} 0 0)`;
  }
  if (tr === "split" && enter < 1) {
    const k = `${(1 - enter) * 50}%`;
    style.clipPath = `inset(0 ${k} 0 ${k})`;
  }
  if (tr === "corner" && enter < 1) {
    const k = enter * 200;
    style.clipPath = wx < 0
      ? `polygon(100% 0, ${100 - k}% 0, 100% ${k}%)`
      : `polygon(0 0, ${k}% 0, 0 ${k}%)`;
  }
  if (tr === "iris" && enter < 1) {
    const cx = (W - 2 * left) / 2;
    const cy = (SCENE_BOTTOM - SCENE_TOP) / 2;
    style.clipPath = `circle(${enter * 1200}px at ${cx}px ${cy}px)`;
  }
  if (tr === "fade") {
    opacity = Math.min(enter, out);
    dx = 0;
    dy = 0;
  }
  if (tr === "object") { // the object's body carries the cut (thread.tsx): the old scene goes behind it, the new one comes
    const sweep = sweepOf(frame, s, last);
    const [ox] = flowOf(p.style, [1, 0]);
    if (sweep !== null) {
      const k = Math.abs(sweep - 0.5) * 200; // how much of the band the scene shows on its side of the object
      if (sweep < 0.5) style.clipPath = ox >= 0 ? `inset(0 0 0 ${100 - k}%)` : `inset(0 ${100 - k}% 0 0)`;
      else if (!first) style.clipPath = ox >= 0 ? `inset(0 ${100 - k}% 0 0)` : `inset(0 0 0 ${100 - k}%)`;
    }
    opacity = 1;
    dx = 0;
    dy = 0;
  }
  const along = (d: number) => -(1 - enterVal) * d + (1 - out) * d; // comes in from behind, leaves ahead
  if (tr === "slide") { dx = along(160) * mx; dy = along(160) * my; opacity = Math.min(enter, out); }
  if (tr === "push") { dx = along(W) * mx; dy = along(SCENE_BOTTOM - SCENE_TOP) * my; opacity = 1; }
  if (tr === "dot" && enter < 1) {
    const x = SIDE + (W - 2 * SIDE) * ((s.from + frame) / Math.max(1, total - 1)) - left; // the progress dot
    // the progress dot sits 2 px into the header rule (SCENE_TOP - 44), i.e. -42 px from the scene host's top
    style.clipPath = `circle(${enter * 1600}px at ${x}px -42px)`;
  }
  if (tr === "maskwipe" && enter < 1) {
    // a soft edge (a 10% band) sweeps the new scene in along the current; the last 10% is clean canvas
    const edge = Math.round(enter * 1000) / 10;
    const solid = Math.max(0, edge - 10);
    const mask = `linear-gradient(${wx < 0 ? 270 : 90}deg, #000 0%, #000 ${solid}%, transparent ${edge}%)`;
    style.maskImage = mask;
    style.WebkitMaskImage = mask;
  }
  if (tr === "scalethrough") {
    scale = (0.94 + 0.06 * enterVal) * (1 + 0.16 * (1 - out)); // in from just under size, out growing past the frame
    opacity = Math.min(enter, out);
    dx = 0;
    dy = 0;
  }
  if (!first && !plain && !CARRY_EXEMPT.has(tr) && enter < 1) {
    if (p.style?.flow) {
      dx += -(1 - enter) * 32 * p.style.flow[0];
      dy += -(1 - enter) * 28 * p.style.flow[1];
    } else if (!cards) {
      dy += (1 - enter) * 28;
    }
  }
  const allowBreath = !!p.program && p.program !== "news";
  if (allowBreath && !first && !plain && tr !== "one-take" && tr !== "scalethrough" && enter < 1) {
    scale = 1 + 0.03 * Math.sin(Math.PI * enter);
  }
  return { style, dx, dy, opacity, enter, out, scale };
};

/** A scene on the one-take path is seen through the camera (onetake.tsx); every other cut draws it where it is. */
const SceneSlot: React.FC<{ i: number }> = ({ i }) => {
  const { props } = useTheme();
  return props.transition === "one-take" && props.camera ? <OneTakeBand i={i}><SceneBody i={i} /></OneTakeBand> : <SceneBody i={i} />;
};

const SceneBody: React.FC<{ i: number }> = ({ i }) => {
  const { v, props } = useTheme();
  const s = props.scenes[i];
  const frame = useCurrentFrame();
  const { durationInFrames, fps } = useVideoConfig();
  const Comp = SCENES[s.type];
  const first = i === 0, last = i === props.scenes.length - 1;
  const tr = props.transition ?? "line";
  const isCards = v === "cards" && s.type !== "end";
  const anchorHook = !!s.anchor && s.type === "hook";
  const left = isCards ? SIDE - 16 : SIDE;
  // horizontal cards end above the caption box too (page captions reach into the last 54 px of the scene band)
  const cardBottom = W > H ? Math.min(SCENE_BOTTOM, Math.floor(captionTopOf(props.captions) - 12)) : SCENE_BOTTOM;
  const cardInnerH = cardBottom - SCENE_TOP - 4 - CARD_PAD - 120;
  const flatRoom = (SCENE_BOTTOM - SCENE_TOP) * 0.6 - 36;
  const panelRoom = isCards ? Math.max(120, Math.round(cardInnerH * 0.6 - 36)) : flatRoom;
  // flat horizontal anchor panels stop above the caption box, like the cards
  const anchorBottom = W > H && !isCards ? Math.max(0, Math.ceil(SCENE_BOTTOM - captionTopOf(props.captions) + 8)) : 0;
  const mv = (f: number) => sceneMotion(tr, f, s, first, last, durationInFrames, left, props, fps, isCards);
  const m = mv(frame);
  const plain = MOVES.indexOf(tr) >= 0 && s.duration < enterFrames(props);
  let blur: { sx: number; sy: number } | null = null;
  if (!plain && (tr === "slide" || tr === "push" || tr === "scalethrough")) {
    const fPrev = frame > 0 ? frame - 1 : 0;
    const fNext = frame > 0 ? frame : Math.min(Math.max(0, s.duration - 1), 1);
    if (fNext > fPrev) {
      const a = mv(fPrev);
      const b = mv(fNext);
      blur = directionalBlur(b.dx - a.dx, b.dy - a.dy, b.scale - a.scale);
    }
  }
  const fid = `mb-scene-${i}`;
  const svgDef = blur !== null ? (
    <svg width={0} height={0} aria-hidden="true" style={{ position: "absolute", pointerEvents: "none" }}>
      <defs>
        <filter id={fid} x="-15%" y="-15%" width="130%" height="130%">
          <feGaussianBlur in="SourceGraphic" stdDeviation={`${blur.sx} ${blur.sy}`} />
        </filter>
      </defs>
    </svg>
  ) : null;
  const filter = blur !== null ? `url(#${fid})` : undefined;

  if (isCards) {
    const own = tr === "line" || tr === "cut" || tr === "panel" || tr === "meter" || tr === "fade" || tr === "shutter" || tr === "blind" || tr === "match" || tr === "gridsplit"; // the card's own entrance: it rises and settles
    const enter = own && !first ? interpolate(frame, [0, enterFrames(props)], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp",
      easing: (t) => 1 - Math.pow(1 - t, 3) }) : 1; // the first card is there at frame 0 (outro.tsx: the opening)
    const shown = Math.min(enter, m.opacity);
    const card = (
      <div data-probe="card" style={{ position: "absolute", left, right: SIDE - 16, top: SCENE_TOP, bottom: H - cardBottom, background: PANEL,
        border: `2px solid ${LINE}`, borderRadius: RADIUS, opacity: shown, filter, ...m.style,
        transform: `translate(${m.dx}px, ${(1 - enter) * 120 + m.dy * (40 / 48)}px) scale(${(own ? 0.96 + 0.04 * Math.min(enter, m.out) : 1) * m.scale})` }}>
        <div data-probe="scene" style={{ position: "absolute", left: CARD_PAD, right: CARD_PAD, top: CARD_PAD, bottom: 120 }}>
          {s.anchor && <AnchorBackdrop s={s} />}
          {Comp ? (anchorHook ? (
            <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: "60%", background: PANEL,
              border: `2px solid ${LINE_STRONG}`, borderRadius: RADIUS, padding: "22px 26px", boxSizing: "border-box" }}>
              <div style={{ position: "absolute", left: 26, right: 26, top: 18, bottom: 14 }}>
                <Comp s={s} inner={Math.min(W - 2 * (SIDE - 16) - 2 * CARD_PAD, 760)} room={panelRoom} />
              </div>
            </div>
          ) : <Comp s={s} inner={W - 2 * (SIDE - 16) - 2 * CARD_PAD} />) : null}
        </div>
        {/* the page count ends left of the like/share rail (the layout probe found it under the buttons) */}
        <div style={{ position: "absolute", left: CARD_PAD, right: CARD_PAD, bottom: W > H ? 48 : 40, borderTop: `2px solid ${LINE}`, paddingTop: W > H ? 14 : 20,
          paddingRight: HAS_RAIL && RAIL_X !== null ? Math.max(0, W - left - CARD_PAD - RAIL_X) : 0,
          display: "flex", justifyContent: "space-between", fontFamily: FONT, fontSize: 30, color: MUTED }}>
          <span>{fill(props.brand.strings.card_meta, { n: props.sources.length, time: props.date.time })}</span>
          <span>{i + 1} / {props.scenes.filter((x) => x.type !== "end").length}</span>
        </div>
      </div>
    );
    return blur !== null ? <>{svgDef}{card}</> : card;
  }
  if (tr === "gridsplit" && !last && s.duration >= enterFrames(props) && frame >= s.duration - EXIT) {
    // the outgoing frame breaks into four panels that slide apart over the background, revealing what is next
    const k = interpolate(frame, [s.duration - EXIT, s.duration], [0, 1], { ...CLAMP, easing: (x) => x * x });
    const width = W - 2 * SIDE, height = SCENE_BOTTOM - SCENE_TOP, hw = width / 2, hh = height / 2;
    return (
      <div style={{ position: "absolute", inset: 0, pointerEvents: "none" }}>
        {[0, 1].map((qy) => [0, 1].map((qx) => (
          <div key={`${qx}${qy}`} style={{ position: "absolute", left: SIDE + qx * hw, top: SCENE_TOP + qy * hh,
            width: hw, height: hh, overflow: "hidden",
            transform: `translate(${(qx ? 1 : -1) * 72 * k}px, ${(qy ? 1 : -1) * 72 * k}px)` }}>
            <div style={{ position: "absolute", left: -qx * hw, top: -qy * hh, width, height }}>
              {s.anchor && <AnchorBackdrop s={s} />}
              {Comp ? <Comp s={s} /> : null}
            </div>
          </div>
        )))}
      </div>
    );
  }
  const body = (
    <div data-probe="scene" style={{ position: "absolute", left: SIDE, right: SIDE, top: SCENE_TOP, height: SCENE_BOTTOM - SCENE_TOP, opacity: m.opacity,
      transform: `translate(${m.dx}px, ${m.dy}px) scale(${m.scale})`, transformOrigin: "center center", filter, ...m.style }}>
      {s.anchor && <AnchorBackdrop s={s} />}
      {Comp ? (anchorHook ? (
        <div style={{ position: "absolute", left: 0, right: 0, bottom: anchorBottom, height: "60%", background: PANEL,
          border: `2px solid ${LINE_STRONG}`, borderRadius: RADIUS, padding: "22px 26px", boxSizing: "border-box" }}>
          <div style={{ position: "absolute", left: 26, right: 26, top: 18, bottom: 14 }}>
            <Comp s={s} inner={Math.min(W - 2 * SIDE, 760)} room={panelRoom} />
          </div>
        </div>
      ) : <Comp s={s} />) : null}
    </div>
  );
  return blur !== null ? <>{svgDef}{body}</> : body;
};

/** The band the platforms cover with their own UI: no story text there, only motion that fills it. */
const Ticker: React.FC = () => {
  const { v, props } = useTheme();
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const rows = [[props.category, props.date.date, ...props.sources, props.brand.label].join("  ·  ")];
  const base = v === "kinetic" ? 4 : 2.2;
  if (W > H) return null; // horizontal (16:9) has no platform-UI band; the footer carries the chrome
  return (
    <div data-probe="ticker" style={{ position: "absolute", left: 0, right: 0, top: CAPTION_BOTTOM + 28, height: 180, overflow: "hidden" }}>
      {props.previewNote && (
        <div style={{ position: "absolute", right: SIDE, top: 0, zIndex: 1 }}><Chip size={26}>{props.previewNote}</Chip></div>
      )}
      {rows.map((r, i) => {
        const unit = (measure(`${r}  ·  `, 700) * 128) / 100;
        const speed = loopSpeed(props, base, unit, durationInFrames); // a loop's ticker ends where it began
        const x = i === 0 ? -((frame * speed) % unit) : -unit + ((frame * speed) % unit);
        return (
          <div key={i} style={{ position: "absolute", top: 44, left: x, whiteSpace: "pre", fontFamily: FONT, fontWeight: 700,
            fontSize: 128, lineHeight: 1, color: TICKER }}>{[r, r, r, r].join("  ·  ")}</div>
        );
      })}
    </div>
  );
};

/** Source and link: always on screen (the brand's rule: the source and the time are always visible). */
const Footer: React.FC = () => {
  const { props } = useTheme();
  // one line always: a long link (a slug) gets smaller, never wraps into the frame's edge
  const right = (measure(props.brand.footer.text, 400) + measure(props.brand.footer.strong ?? "", 700)) * 0.28 + 32;
  const urlSize = Math.max(22, Math.min(36, Math.floor((100 * (W - 2 * SIDE - right)) / Math.max(1, measure(props.url, 700)))));
  return (
    <div data-probe="footer" style={{ position: "absolute", left: SIDE, right: SIDE, top: H - 152, borderTop: `2px solid ${LINE}`, paddingTop: 16, fontFamily: FONT }}>
      <div style={{ fontWeight: 400, fontSize: 28, lineHeight: 1.4, color: MUTED, whiteSpace: "nowrap", overflow: "hidden" }}>{props.sourcesLine}</div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
        <span style={{ fontWeight: 700, fontSize: urlSize, lineHeight: 1.4, color: INK, whiteSpace: "nowrap" }}>{props.url}</span>
        {/* the pack's line, quieter than the story's link (tbilisi.today: "SiTech-ის პროექტი · sitech.ge") */}
        <span style={{ fontSize: 28, lineHeight: 1.4, color: MUTED, whiteSpace: "nowrap" }}>
          {props.brand.footer.text}
          {props.brand.footer.strong && <span style={{ fontWeight: 700, color: INK }}>{props.brand.footer.strong}</span>}
        </span>
      </div>
    </div>
  );
};

export const NewsShort: React.FC<ShortProps> = (props) => {
  applyProfile(props.profile); // before anything below reads layout (vertical when absent)
  applyBrand(props.brand); // before anything below reads a color
  const theme = useMemo(() => ({ v: props.variant, props }), [props]);
  const { durationInFrames, fps } = useVideoConfig();
  const fonts = useFontsLoaded();
  const oneTake = props.transition === "one-take" && !!props.camera;
  if (!fonts) return null; // nothing is measured with a fallback font (fonts.ts); the render waits for it
  return (
    <Theme.Provider value={theme}>
      <AbsoluteFill data-probe-root style={{ overflow: "hidden", fontFamily: FONT }}>
        <Background />
        {props.transition === "one-take" && props.camera && <Parallax />}
        <Ticker />
        <Header />
        {props.scenes.map((s, i) => (
          // one-take: the old scene stays alive for the camera's window after its own end (no fade), the thread runs over it
          <Sequence key={i} from={s.from} durationInFrames={s.duration + (oneTake && i < props.scenes.length - 1 ? props.camera!.cut : 0)} layout="none">
            <SwipeSlot i={i}><SceneSlot i={i} /></SwipeSlot>
            {i > 0 && <Cut />}
            {oneTake && i > 0 && <Thread i={i} />}
            {props.transition === "meter" && i < props.scenes.length - 1 && <MeterRise duration={s.duration} />}
          </Sequence>
        ))}
        <ThreadLayer />
        <VignetteLayer />
        <OutroChip />
        <LoopBack background={<><Background />{oneTake && <FrozenParallax />}</>} hook={<SwipeSlot i={0}><SceneSlot i={0} /></SwipeSlot>} />
        <Captions cap={props.captions} />
        <Footer />
        {props.probe && <Probe />}
        {/* Studio preview only: the final mix is ffmpeg's (voice levelled alone, music at one constant level) */}
        {props.voice && <Html5Audio src={staticFile(props.voice)} volume={props.voiceVolume}
          trimBefore={props.voiceTrim ? Math.round(props.voiceTrim * fps) : undefined} />}
        {props.music && (
          <Html5Audio src={staticFile(props.music)} loop
            volume={(f) => props.musicVolume * musicLevel(props, f, durationInFrames)} />
        )}
      </AbsoluteFill>
    </Theme.Provider>
  );
};
