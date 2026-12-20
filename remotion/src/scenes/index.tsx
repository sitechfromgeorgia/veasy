import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { CANVAS, fill, FONT, H, HAS_RAIL, INK, LINE, LINE_STRONG, MUTED, ON_ACCENT, PANEL, QR_LIGHT, RADIUS, RAIL_X, RED, SCENE_BOTTOM, SCENE_TOP, SIDE, W } from "../brand";
import type { Scene } from "../types";
import { MapWhere } from "./map";
import { KpiGrid, Ticker } from "./context";
import { Agree, Chapter } from "./rubrics";
import { Mark, marked } from "../marker";
import { Compare, flapSize, Link, Rail, Share, StatNumber } from "./brushes";
import { Bars, Change, Draw, Figures, Pair, Steps, Trend } from "./more";
import { Anchor } from "./anchor";
import { Plate } from "./plate";
import { isoSpan, Isotype, railWidth, Sign } from "./sign";
import { State } from "./state";
import { GlyphAt } from "../icons";
import { Budget, Calendar, Checklist, Countdown, Glossary, Impact, Ranking, Route, Versus } from "./extra";
import { Kinetic, Odometer } from "./motion";
import { Chart, Gauge, Sparkline } from "./data";
import {
  beat, captionTopOf, Chip, CountUp, Dot, fitSize, Frame, group, In, Kicker, Logo, measure, sceneCaptionReserve, spokenWordFrames, stepped,
  useIn, useOpening, useStyle, useTheme,
} from "../ui";

// text that reaches the lower part stays left of the like/share rail (a card's content starts further right)
const low = (inner: number) => (HAS_RAIL && RAIL_X !== null ? Math.min(inner, RAIL_X - (W - inner) / 2) : inner);
// the widest centered text that still ends left of the near rail (800 vertical); without one, the full content width
const mid = () => (HAS_RAIL && RAIL_X !== null ? 2 * (RAIL_X - W / 2) : W - 2 * SIDE);

type P = { s: Scene; inner?: number; room?: number };

export const Hook: React.FC<P> = ({ s, inner = W - 2 * SIDE, room }) => {
  const { v, props } = useTheme();
  const { hook } = useStyle();
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const lines = s.lines ?? [];
  const kinetic = v === "kinetic";
  // stack: the lines as they are (kinetic inverts the last) · lead: the first line small and quiet, the rest large ·
  // blocks: every line in an ink block · underline: an ink rule draws under each line after it lands ·
  // split: lines[0] compact/muted, animated divider rule, lines.slice(1) bold ·
  // badge: card/badge frame with top-right Dot around hook lines ·
  // bracket: crisp vertical editorial brackets framing the lines ·
  // rail: 8px vertical left rail with traveling red dot
  const lead = hook === "lead" && lines.length > 1;
  const blocks = hook === "blocks";
  const split = hook === "split";
  const badge = hook === "badge";
  const bracket = hook === "bracket";
  const rail = hook === "rail";

  const wide = W > H;
  const anchor = !!s.anchor;
  const inCards = v === "cards";
  const showChips = !(wide && inCards);
  const widthPadding = badge ? 64 : bracket ? 68 : rail ? 36 : (kinetic || blocks ? 48 : 8);
  const width = (inner - widthPadding) * 0.92;
  // a wide card's picture area is ~400 px high: a little smaller type keeps three lines, the rule and the chips apart
  const maxLine = wide && inCards ? 84 : wide ? 96 : kinetic ? 176 : 160;
  const minSize = wide ? 28 : anchor ? 36 : 44;
  // Keep hook content inside its real container: a lower-third panel, a horizontal card, or the caption-safe band.
  const cardH = wide ? Math.min(SCENE_BOTTOM, Math.floor(captionTopOf(props.captions) - 12)) : SCENE_BOTTOM;
  const frameRoom = inCards ? cardH - SCENE_TOP - 4 - 48 - 120 : (SCENE_BOTTOM - SCENE_TOP) - sceneCaptionReserve(props.captions);
  const roomH = anchor && room ? room : frameRoom;
  const compact = wide || anchor;
  const gapTop = anchor ? (wide ? 12 : 28) : (wide ? 24 : 48);
  const rubricGap = anchor ? (wide ? 10 : 16) : (wide ? 16 : 28);
  const ruleMargin = anchor ? (wide ? 12 : 20) : (wide ? 20 : 40);
  const chipsMargin = anchor ? (wide ? 12 : 20) : (wide ? 20 : 48);
  const chipSize = wide ? 30 : anchor ? 34 : 38;
  const quietMB = anchor ? (wide ? 12 : 16) : 20;
  const splitMarginY = anchor ? (wide ? 8 : 14) : 18;
  // estimate the vertical stack to choose a line size that fits three-line headlines, chips and the rule
  const chipH = (fs: number) => fs + Math.round(fs * 0.94) + 4;
  const rubricH = props.rubric ? chipH(wide ? 30 : 40) + rubricGap : 0;
  const kickerH = kinetic ? (wide ? 48 : 68) : chipH(wide ? 30 : 36);
  const extraFrame = badge ? 60 : bracket ? 32 : 0;
  const chipsH = showChips ? chipsMargin + chipH(chipSize) : 0;
  const splitH = split ? 4 + 2 * splitMarginY : 0;
  const quietN = (lead || (split && lines.length > 1)) && lines.length > 1 ? 1 : 0;
  const blockN = lines.filter((_, i) => blocks || (kinetic && hook === "stack" && i === lines.length - 1)).length;
  const stackH = (bold: number, leadS: number) => {
    const quietPart = quietN ? leadS * 1.16 + quietMB + (hook === "underline" ? 16 : 0) : 0;
    const boldCount = Math.max(0, lines.length - quietN);
    const boldPart = boldCount * (bold * 1.16 + (hook === "underline" ? 16 : 0)) + blockN * (12 + bold * 0.1);
    return rubricH + kickerH + gapTop + extraFrame + quietPart + boldPart + splitH + ruleMargin + 28 + chipsH;
  };
  let size = fitSize(lead || (split && lines.length > 1) ? lines.slice(1) : lines, width, maxLine, minSize);
  let leadSize = fitSize([lines[0] ?? ""], width, wide ? 56 : 72, wide ? 32 : 40);
  if (compact) {
    while (size > (wide ? 24 : minSize) && stackH(size, leadSize) > roomH - 6) size -= 4;
    while (leadSize > 28 && stackH(size, leadSize) > roomH - 6) leadSize -= 4;
    while (size > 24 && stackH(size, leadSize) > roomH - 6) size -= 2;
  }

  // the opening (frame 0 decides the swipe): the rule is half drawn and the dot is there; underlines draw quickly
  const opening = useOpening();
  // with a beat track the rule steps on with the voice, a stage a beat (tt_shorts/beats.py), and ends full as before
  const grow = stepped(s, frame, useIn(opening ? 2 : 8 + lines.length * 5, 22, 120));
  const bar = opening ? 0.5 + 0.5 * grow : grow;

  // Compute spoken start frame per hook line matching against props.words
  const lineLeadingWords = lines.map((l) => l.trim().split(/\s+/).filter(Boolean)[0] ?? "");
  const firstWordsJoined = lineLeadingWords.join(" ");
  const spokenLineFrames = s && props?.words?.length
    ? spokenWordFrames(firstWordsJoined, s, props.words, fps, 4, 5)
    : lines.map((_, i) => 4 + i * 5);

  const renderLines = () => (
    <>
      {lines.map((l, i) => {
        const quiet = (lead || (split && lines.length > 1)) && i === 0;
        const block = blocks || (kinetic && hook === "stack" && i === lines.length - 1);
        const fs = quiet ? leadSize : size;
        const startFrame = spokenLineFrames[i] ?? (4 + i * 5);
        const rule = hook === "underline"
          ? interpolate(frame - startFrame, [0, 10], [opening ? 0.4 : 0, 1],
            { extrapolateLeft: "clamp", extrapolateRight: "clamp" }) : 0;
        const shouldPulse = ["blocks", "underline", "split", "rail"].includes(hook) && frame > 0;
        const pulse = shouldPulse
          ? interpolate(frame - startFrame, [0, 5, 10], [1.0, 1.02, 1.0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })
          : 1.0;

        return (
          <React.Fragment key={i}>
            <In delay={4 + i * 5}>
              <div style={{ position: "relative", fontFamily: FONT, fontWeight: quiet ? 600 : 700, fontSize: fs, lineHeight: 1.16,
                whiteSpace: "nowrap", color: block ? CANVAS : quiet ? MUTED : INK, background: block ? INK : "transparent",
                display: "inline-block", padding: block ? `0 ${fs * 0.14}px ${fs * 0.1}px` : 0,
                transform: pulse === 1.0 ? undefined : `scale(${pulse})`, transformOrigin: "left center",
                marginTop: block ? 12 : 0, marginBottom: quiet ? quietMB : hook === "underline" ? 16 : 0 }}>
                {marked(s, `lines.${i}`, l, { px: fs, inverted: block })}
                {hook === "underline" && (
                  <div style={{ position: "absolute", left: 0, bottom: -6, height: 8, width: `${rule * 100}%`, background: INK }} />
                )}
              </div>
            </In>
            {split && lines.length > 1 && i === 0 && (
              <div style={{ height: 4, width: `${bar * 100}%`, background: INK, margin: `${splitMarginY}px 0` }} />
            )}
          </React.Fragment>
        );
      })}
      {split && lines.length <= 1 && (
        <div style={{ height: 4, width: `${bar * 100}%`, background: INK, margin: `${splitMarginY}px 0` }} />
      )}
    </>
  );

  return (
    <Frame s={s} head={false}>
      {props.rubric && (
        // the rubric's chip (tt_shorts/rubrics.py chip(): code's text), there from frame 0 like the kicker
        <In><div style={{ marginBottom: rubricGap }}><Chip size={wide ? 30 : 40}>{props.rubric}</Chip></div></In>
      )}
      <In><Kicker text={s.kicker ?? props.category} /></In>
      {badge ? (
        <div
          style={{
            position: "relative",
            border: `2px solid ${LINE_STRONG}`,
            background: PANEL,
            borderRadius: RADIUS,
            padding: "28px 32px",
            marginTop: gapTop,
          }}
        >
          <div style={{ position: "absolute", top: 24, right: 28 }}>
            <Dot size={20} pulse />
          </div>
          {renderLines()}
        </div>
      ) : bracket ? (
        <div
          style={{
            position: "relative",
            borderLeft: `6px solid ${INK}`,
            borderRight: `6px solid ${INK}`,
            padding: "16px 28px",
            marginTop: gapTop,
            display: "inline-block",
          }}
        >
          {renderLines()}
        </div>
      ) : rail ? (
        <div style={{ position: "relative", paddingLeft: 28, marginTop: gapTop }}>
          <div
            style={{
              position: "absolute",
              left: 0,
              top: 0,
              width: 8,
              height: `${Math.min(1, bar) * 100}%`,
              background: INK,
            }}
          />
          <div
            style={{
              position: "absolute",
              left: -6,
              top: `${Math.min(1, bar) * 100}%`,
              transform: "translateY(-50%)",
            }}
          >
            <Dot size={20} />
          </div>
          {renderLines()}
        </div>
      ) : (
        <div style={{ marginTop: gapTop }}>
          {renderLines()}
        </div>
      )}
      <div style={{ display: "flex", alignItems: "center", marginTop: ruleMargin, gap: 0 }}>
        <div style={{ height: 8, width: (wide ? 560 : 400) * bar, background: INK }} />
        <span style={{ transform: `scale(${opening ? 1 : bar})` }}><Dot size={28} pulse /></span>
      </div>
      {showChips && (
        <In delay={14 + lines.length * 5}>
          <div style={{ display: "flex", gap: 16, marginTop: chipsMargin }}>
            {/* A brand film has no sources of its own, so an empty list draws no chip instead of „0 წყარო“. */}
            {props.sources.length > 0 && (
              <Chip solid size={chipSize}>{fill(props.brand.strings.outlets, { n: props.sources.length })}</Chip>
            )}
            <Chip size={chipSize}>{props.when}</Chip>
          </div>
        </In>
      )}
    </Frame>
  );
};

export const Stat: React.FC<P> = ({ s, inner = W - 2 * SIDE }) => {
  const value = s.value ?? 0;
  const text = `${s.prefix ?? ""}${group(value)}${s.suffix ?? ""}`;
  const iso = Boolean(s.isotype && s.glyph); // a count of 2-30 things, drawn as that many icons (tt_shorts/icons.py)
  const wide = W > H;
  const tightWide = wide && inner < W - 2 * SIDE - 40; // a horizontal card has less height under its header
  const size = s.style === "flap" ? flapSize(text, low(inner), tightWide ? 96 : wide ? 140 : iso ? 240 : 300)
    : fitSize([text], inner, tightWide ? 112 : wide ? 160 : iso ? 240 : 360, tightWide ? 56 : wide ? 64 : 120);
  const span = iso ? isoSpan(s.duration) : 32;
  const frame = useCurrentFrame();
  const cells = 20;
  // the cell bar: its own fill, then a stage a beat (tt_shorts/beats.py)
  const fill = cells * stepped(s, frame, interpolate(frame, [8, 40], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp",
    easing: (x) => 1 - Math.pow(1 - x, 3) }));
  return (
    <Frame s={s}>
      <In delay={4}>
        <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: size, lineHeight: 1, color: INK, whiteSpace: "nowrap" }}>
          <Mark s={s} field="value" px={size}><StatNumber s={s} value={value} delay={4} frames={span} size={size} /></Mark>
        </div>
      </In>
      {iso ? <Isotype s={s} width={railWidth(inner)} height={tightWide ? 110 : wide ? 150 : inner < W - 2 * SIDE - 40 ? 300 : 380} delay={4} span={span} /> : (
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: tightWide ? 14 : wide ? 24 : 48, width: low(inner) }}>
        {Array.from({ length: cells }, (_, i) => (
          <div key={i} style={{ flex: 1, height: tightWide ? 20 : wide ? 24 : 40, borderRadius: 4, background: i < fill ? INK : "transparent",
            border: `2px solid ${i < fill ? INK : LINE_STRONG}` }} />
        ))}
        <Dot size={24} pulse />
      </div>)}
      <In delay={14} at={beat(s, "label")}>
        <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: tightWide ? 36 : wide ? 44 : 64, lineHeight: tightWide ? 1.15 : 1.2, color: INK,
          marginTop: tightWide ? 12 : wide ? 20 : iso ? 40 : 48, maxWidth: iso ? railWidth(inner) : low(inner) }}>
          {marked(s, "label", s.label, { px: tightWide ? 36 : wide ? 44 : 64 })}
        </div>
      </In>
    </Frame>
  );
};

const split = (x?: string) => {
  const [a, b] = (x ?? "").split(/,\s*/);
  return b ? { day: a, time: b } : { day: "", time: a };
};

export const Timeline: React.FC<P> = ({ s, inner = W - 2 * SIDE }) => {
  const a = split(s.start), b = split(s.end);
  const frame = useCurrentFrame();
  // the run from the start to the end: its own sweep, then a stage a beat; the end lights when it arrives
  const run = stepped(s, frame, interpolate(frame, [12, 44], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp",
    easing: (x) => 1 - Math.pow(1 - x, 3) }), 16);
  const tight = inner < W - 2 * SIDE - 40; // inside a card there is less height
  const wide = W > H;
  if (wide) {
    // horizontal: start and end blocks flank a horizontal track; label under it; stays above the caption box
    const hSize = fitSize([a.time, b.time], Math.max(160, inner - 460), tight ? 72 : 88, 56);
    const hBlock = (d: { day: string; time: string }, muted: boolean, delay: number, align: "left" | "right") => (
      <In delay={delay} style={{ flexShrink: 0 }}>
        <div style={{ textAlign: align }}>
          <div style={{ fontFamily: FONT, fontWeight: 600, fontSize: 44, lineHeight: 1.1, color: MUTED, whiteSpace: "nowrap" }}>{d.day}</div>
          <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: hSize, lineHeight: 1.04, color: muted ? MUTED : INK, whiteSpace: "nowrap" }}>{d.time}</div>
        </div>
      </In>
    );
    return (
      <Frame s={s}>
        <div style={{ width: low(inner), display: "flex", flexDirection: "column" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 24, padding: "0 24px", boxSizing: "border-box" }}>
            {hBlock(a, false, 4, "left")}
            <div style={{ flex: 1, position: "relative", height: 48, minWidth: 160, overflow: "hidden" }}>
              <div style={{ position: "absolute", left: 0, right: 0, top: 21, height: 6, borderRadius: 3, background: LINE_STRONG }} />
              <div style={{ position: "absolute", left: 0, top: 21, width: `${run * 100}%`, height: 6, borderRadius: 3, background: INK }} />
              <div style={{ position: "absolute", left: -9, top: 15, width: 18, height: 18, borderRadius: 9, background: INK }} />
              <div style={{ position: "absolute", left: `calc(${run * 100}% - 12px)`, top: 12, width: 24, height: 24, borderRadius: 12,
                background: RED }} />
              <div style={{ position: "absolute", right: -9, top: 15, width: 18, height: 18, borderRadius: 9,
                border: `4px solid ${LINE_STRONG}`, boxSizing: "border-box" }} />
            </div>
            {hBlock(b, run < 0.98, 18, "right")}
          </div>
          {s.label && (
            <In delay={28} at={beat(s, "label")}>
              <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: tight ? 32 : 36, lineHeight: 1.2, color: INK,
                marginTop: tight ? 12 : 16, maxWidth: low(inner) }}>
                {marked(s, "label", s.label, { px: tight ? 32 : 36 })}
              </div>
            </In>
          )}
        </div>
      </Frame>
    );
  }
  // keep the right-hand date clear of the like/share rail (x=940): fit inside the text column, not the frame
  const size = fitSize([a.time, b.time], inner - 260, tight ? 176 : 220, 96);
  const H_ = tight ? 440 : 600;
  const block = (d: { day: string; time: string }, muted: boolean, delay: number) => (
    <In delay={delay}>
      <div style={{ fontFamily: FONT, fontWeight: 600, fontSize: 44, color: MUTED }}>{d.day}</div>
      <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: size, lineHeight: 1.04, color: muted ? MUTED : INK }}>{d.time}</div>
    </In>
  );
  return (
    <Frame s={s}>
      <div style={{ display: "flex", gap: 48 }}>
        <svg width={56} height={H_} style={{ flex: "none" }}>
          <line x1={28} y1={44} x2={28} y2={H_ - 44} stroke={LINE_STRONG} strokeWidth={6} />
          <line x1={28} y1={44} x2={28} y2={44 + (H_ - 88) * run} stroke={INK} strokeWidth={6} />
          <circle cx={28} cy={44} r={18} fill={INK} />
          <circle cx={28} cy={H_ - 44} r={18} fill="none" stroke={LINE_STRONG} strokeWidth={4} />
          <circle cx={28} cy={44 + (H_ - 88) * run} r={24} fill={RED} />
        </svg>
        <div style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", height: H_, maxWidth: inner - 160 }}>
          {block(a, false, 4)}
          {block(b, run < 0.98, 18)}
        </div>
      </div>
      <In delay={28} at={beat(s, "label")}>
        <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: tight ? 48 : 56, lineHeight: 1.2, color: INK,
          marginTop: tight ? 24 : 40, maxWidth: low(inner) }}>
          {marked(s, "label", s.label, { px: tight ? 48 : 56 })}
        </div>
      </In>
    </Frame>
  );
};

/** A place in Georgia (props carry s.map, tt_shorts/geo.py) is shown on the real map; any other on the grid. */
export const Where: React.FC<P> = (p) => (p.s.map ? <MapWhere {...p} /> : <GridWhere {...p} />);

/** One region of Georgia, highlighted: the where scene's map and camera in its focus mode (no second map). An
 *  unknown region never reaches a render (engine.shape_problems), and one that slips through keeps the grid. */
export const MapFocus: React.FC<P> = (p) => (p.s.map
  ? <MapWhere {...p} mode="focus" />
  : <GridWhere {...p} s={{ ...p.s, place: p.s.place ?? p.s.region }} />);

const GridWhere: React.FC<P> = ({ s, inner = W - 2 * SIDE }) => {
  const frame = useCurrentFrame();
  // the pin drops, then bounces once on every beat of the scene's steps (tt_shorts/beats.py) and rests as before
  const bounce = (s.beats?.steps ?? []).reduce((a, f) =>
    a + 0.14 * Math.sin(Math.PI * interpolate(frame - f, [0, 14], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })), 0);
  const pin = useIn(2, 12, 180) * (1 + bounce);
  // A long place name (ველის სასაფლაო, ლილოს ტერიტორია) overflowed the frame at the 72px floor;
  // split it into two balanced lines and let fitSize pick a size that actually fits.
  const words = String(s.place ?? "").split(" ").filter(Boolean);
  const half = Math.ceil(words.length / 2);
  const placeLines = words.length > 2 ? [words.slice(0, half).join(" "), words.slice(half).join(" ")] : [String(s.place ?? "")];
  // The name sits low and centered: it stays inside mid() so it ends left of the rail. A card has less height, so its
  // map is shorter and the pin smaller (the layout probe found the sub line on the card's footer).
  const wide = W > H;
  const width = Math.min(inner, mid());
  const size = fitSize(placeLines, width, wide ? 88 : 148, wide ? 44 : 54);
  const tight = inner < W - 2 * SIDE - 40;
  const mapH = wide ? 240 : tight ? 340 : 460, cy = wide ? 140 : tight ? 230 : 300, pinK = wide ? 0.42 : tight ? 0.72 : 1;
  return (
    <Frame s={s}>
      <div style={{ position: "relative", height: mapH }}>
        <svg width={inner} height={mapH} viewBox={`0 0 ${inner} ${mapH}`} style={{ position: "absolute", left: 0 }}>
          {[-3, -2, -1, 0, 1, 2, 3].map((k) => (
            <line key={`h${k}`} x1={0} y1={cy + k * 64} x2={inner} y2={cy + k * 64} stroke={LINE} strokeWidth={2} />
          ))}
          {[-6, -4, -2, 0, 2, 4, 6].map((k) => (
            <line key={`v${k}`} x1={inner / 2 + k * 64} y1={0} x2={inner / 2 + k * 64} y2={mapH} stroke={LINE} strokeWidth={2} />
          ))}
          {[0, 1, 2].map((i) => {
            const t = ((frame - i * 18) % 54) / 54;
            return frame >= i * 18 ? (
              <circle key={i} cx={inner / 2} cy={cy} r={(40 + t * 330) * pinK} fill="none" stroke={INK} strokeWidth={3} opacity={(1 - t) * 0.5} />
            ) : null;
          })}
          <g transform={`translate(${inner / 2} ${cy}) scale(${pin * pinK})`}>
            <path d="M0 -250c-74 0-130 56-130 128 0 96 130 222 130 222s130-126 130-222c0-72-56-128-130-128z" fill={INK} />
            <circle cx={0} cy={-122} r={46} fill={RED} />
          </g>
        </svg>
      </div>
      <In delay={10}>
        <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: size, lineHeight: 1.12, color: INK, textAlign: "center",
          marginTop: wide ? 16 : 32, maxWidth: width, marginLeft: "auto", marginRight: "auto" }}>{placeLines.map((l, i) => <div key={i}>{l}</div>)}</div>
      </In>
      <In delay={16} at={beat(s, "sub")}>
        <div style={{ fontFamily: FONT, fontWeight: 600, fontSize: wide ? 32 : 44, lineHeight: 1.3, color: MUTED, textAlign: "center",
          marginTop: wide ? 8 : 16, maxWidth: width, marginLeft: "auto", marginRight: "auto" }}>
          {marked(s, "sub", s.sub, { px: wide ? 32 : 44 })}
        </div>
      </In>
    </Frame>
  );
};

const initials = (n: string) => n.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("");

export const Who: React.FC<P> = ({ s, inner = W - 2 * SIDE }) => {
  const items = (s.items ?? []).slice(0, 3) as { name: string; role?: string }[];
  const width = low(inner);
  if (W > H) {
    const gap = 24;
    const colW = Math.floor((width - gap * Math.max(0, items.length - 1)) / Math.max(1, items.length));
    const avatar = 96;
    return (
      <Frame s={s}>
        <div style={{ display: "flex", gap, width }}>
          {items.map((it, i) => {
            const nameSize = fitSize([it.name], Math.max(96, colW - avatar - 16 - 56), 48, 26);
            return (
              <In key={i} delay={6 + i * 7} at={beat(s, `items.${i}`)} style={{ width: colW, flex: "none" }}>
                <div style={{ display: "flex", alignItems: "center", gap: 16, padding: 20, width: colW, boxSizing: "border-box",
                  background: PANEL, borderRadius: RADIUS, border: `2px solid ${i === 0 ? LINE_STRONG : LINE}` }}>
                  <div style={{ position: "relative", width: avatar, height: avatar, borderRadius: avatar / 2, flex: "none",
                    display: "flex", alignItems: "center", justifyContent: "center", fontFamily: FONT, fontWeight: 700,
                    fontSize: 36, background: i === 0 ? INK : "transparent", color: i === 0 ? CANVAS : INK,
                    border: i === 0 ? "none" : `3px solid ${LINE_STRONG}` }}>
                    {initials(it.name)}
                    {i === 0 && <span style={{ position: "absolute", right: 0, bottom: 4 }}><Dot size={24} /></span>}
                  </div>
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: nameSize, lineHeight: 1.2, color: INK,
                      whiteSpace: "nowrap" }}>{marked(s, `items.${i}.name`, it.name, { px: nameSize })}</div>
                    <div style={{ fontFamily: FONT, fontWeight: 400, fontSize: 28, lineHeight: 1.25, color: MUTED, marginTop: 4 }}>
                      {marked(s, `items.${i}.role`, it.role)}
                    </div>
                  </div>
                </div>
              </In>
            );
          })}
        </div>
      </Frame>
    );
  }
  return (
    <Frame s={s}>
      <div style={{ display: "flex", flexDirection: "column", gap: 32 }}>
        {items.map((it, i) => (
          <In key={i} delay={6 + i * 7} at={beat(s, `items.${i}`)}>
            <div style={{ display: "flex", alignItems: "center", gap: 40, padding: 40, width, background: PANEL, borderRadius: RADIUS,
              border: `2px solid ${i === 0 ? LINE_STRONG : LINE}` }}>
              <div style={{ position: "relative", width: 168, height: 168, borderRadius: 84, flex: "none", display: "flex",
                alignItems: "center", justifyContent: "center", fontFamily: FONT, fontWeight: 700, fontSize: 64,
                background: i === 0 ? INK : "transparent", color: i === 0 ? CANVAS : INK, border: i === 0 ? "none" : `3px solid ${LINE_STRONG}` }}>
                {initials(it.name)}
                {i === 0 && <span style={{ position: "absolute", right: 4, bottom: 8 }}><Dot size={32} /></span>}
              </div>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: fitSize([it.name], width - 300, 68, 40), lineHeight: 1.2,
                  color: INK, whiteSpace: "nowrap" }}>{marked(s, `items.${i}.name`, it.name, { px: 60 })}</div>
                <div style={{ fontFamily: FONT, fontWeight: 400, fontSize: 40, color: MUTED, marginTop: 8 }}>{marked(s, `items.${i}.role`, it.role)}</div>
              </div>
            </div>
          </In>
        ))}
      </div>
    </Frame>
  );
};

/** The size at which every point fits the scene: each point's lines are counted by measuring its words (greedy, as
 *  the browser wraps), and the size steps down until the three rows fit the room left under the head. */
const pointsSize = (items: string[], text: number, room: number, wide: boolean) => {
  for (const size of wide ? [44, 40, 36, 32, 28] : [64, 58, 52, 48, 44]) {
    const space = (measure(" ", 700) * size) / 100;
    const rows = items.map((t) => {
      let lines = 1, used = 0;
      for (const w of t.split(/\s+/)) {
        const wd = (measure(w, 700) * size) / 100;
        if (used && used + space + wd > text) { lines += 1; used = wd; } else used += (used ? space : 0) + wd;
      }
      // vertical: the number column is 120 high, 32 px padding top and bottom; horizontal is shorter
      return Math.max(wide ? 64 : 120, lines * size * 1.2) + (wide ? 28 : 64);
    });
    if (rows.reduce((a, b) => a + b, 0) <= room) return size;
  }
  return wide ? 28 : 44;
};

export const Points: React.FC<P> = ({ s, inner = W - 2 * SIDE }) => {
  const items = (s.items ?? []).slice(0, 3) as string[];
  const frame = useCurrentFrame();
  // each point comes in when it is said (tt_shorts/beats.py), else on the stagger; the newest is the active one
  const starts = items.map((_, i) => beat(s, `items.${i}`) ?? 6 + i * 10);
  const active = items.reduce((a, _, i) => (frame >= starts[i] ? i : a), 0);
  const wide = W > H;
  const bandH = SCENE_BOTTOM - SCENE_TOP;
  // the room under the head: the scene band or a card's body (minus its paddings), less the kicker and the headline
  const room = (inner < W - 2 * SIDE - 40 ? bandH - 48 - 120 : bandH)
    - (s.kicker ? (wide ? 56 : 80) : 0) - (s.headline ? (wide ? 72 : 100) : 0) - (wide ? 24 : 40);
  const size = pointsSize(items, low(inner) - (wide ? 64 : 120) - (wide ? 24 : 40) - 24 - (wide ? 24 : 40), room, wide);
  return (
    <Frame s={s}>
      {items.map((t, i) => (
        <In key={i} delay={6 + i * 10} at={beat(s, `items.${i}`)}>
          <div style={{ display: "flex", alignItems: "center", gap: wide ? 24 : 40, padding: wide ? "12px 0" : "32px 0",
            borderTop: `2px solid ${LINE}`, width: low(inner) }}>
            {/* points have equal weight, so no numerals: the item's icon when its words name one, else a short rule */}
            <div style={{ width: wide ? 64 : 120, height: wide ? 64 : 120, flex: "none", display: "flex", alignItems: "center" }}>
              {s.glyphs?.[i] ? (
                <svg width={wide ? 60 : 112} height={wide ? 60 : 112} viewBox="0 0 112 112" fill="none" style={{ overflow: "visible" }}>
                  <GlyphAt nodes={s.glyphs[i]!} x={4} y={4} size={104} px={6} color={i === active ? INK : MUTED}
                    id={`pt${i}`} progress={() => interpolate(frame - starts[i], [0, 18], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })} />
                </svg>
              ) : (
                <div style={{ width: 72, height: 10, borderRadius: 5, background: i === active ? INK : MUTED }} />
              )}
            </div>
            <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: size, lineHeight: 1.2, color: INK, flex: 1 }}>{marked(s, `items.${i}`, t, { px: size })}</div>
            <span style={{ opacity: i === active ? 1 : 0 }}><Dot size={24} pulse /></span>
          </div>
        </In>
      ))}
    </Frame>
  );
};

export const Quote: React.FC<P> = ({ s }) => {
  const text = s.text ?? "";
  const wide = W > H;
  const size = wide ? (text.length > 90 ? 40 : text.length > 60 ? 44 : 56)
    : text.length > 90 ? 64 : text.length > 60 ? 72 : 84;
  const mark = useIn(0, 12, 180);
  return (
    <Frame s={s}>
      <div data-probe-decor style={{ fontFamily: FONT, fontWeight: 700, fontSize: wide ? 112 : 320, lineHeight: wide ? 0.7 : 0.5,
        height: wide ? 76 : 120, color: LINE_STRONG, transform: `scale(${mark})`, transformOrigin: "left bottom" }}>„</div>
      <In delay={6}>
        <div style={{ fontFamily: FONT, fontWeight: 600, fontSize: size, lineHeight: 1.3, color: INK }}>„{marked(s, "text", text, { px: size })}“</div>
      </In>
      <In delay={16}>
        <div style={{ display: "flex", alignItems: "center", gap: 20, marginTop: wide ? 12 : 48, fontFamily: FONT, fontSize: wide ? 32 : 44 }}>
          <Dot size={22} />
          <span style={{ fontWeight: 700, color: INK }}>{s.by}</span>
          {s.via && <span style={{ fontWeight: 400, color: MUTED }}>· {s.via}</span>}
        </div>
      </In>
    </Frame>
  );
};

export const Sources: React.FC<P> = ({ s, inner = W - 2 * SIDE }) => {
  const { props } = useTheme();
  const names = props.sources.slice(0, 8);
  const width = low(inner);
  const wide = W > H;
  return (
    <Frame s={s}>
      <div style={{ display: "flex", alignItems: "flex-end", gap: wide ? 24 : 40 }}>
        <In delay={2}>
          <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: wide ? 140 : 320, lineHeight: 0.92, color: INK }}>
            <CountUp to={props.sources.length} delay={2} frames={18} />
          </div>
        </In>
        <In delay={8}>
          <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: wide ? 40 : 64, lineHeight: 1.16, color: INK,
            paddingBottom: wide ? 12 : 24 }}>
            {props.brand.strings.covered_by[0]}<br /><span style={{ color: MUTED }}>{props.brand.strings.covered_by[1]}</span>
          </div>
        </In>
      </div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 16, marginTop: wide ? 24 : 48, width }}>
        {names.map((n, i) => (
          <In key={n} delay={12 + i * 3}><Chip size={wide ? 30 : 40}>{n}</Chip></In>
        ))}
      </div>
    </Frame>
  );
};

export const End: React.FC<P> = () => {
  const { props } = useTheme();
  const qr = useIn(10, 16, 140);
  if (W > H) {
    const colW = Math.min(mid(), 720);
    return (
      <div style={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center", gap: 64 }}>
        <div style={{ marginTop: 0, width: 260, height: 260, flex: "none", background: QR_LIGHT, padding: 12, borderRadius: RADIUS,
          transform: `scale(${0.7 + 0.3 * qr})`, opacity: qr }} dangerouslySetInnerHTML={{ __html: props.qrSvg }} />
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", maxWidth: colW }}>
          <In><Logo place="end" size={96} /></In>
          <In delay={16}>
            <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: fitSize([props.url], colW, 36, 24), color: INK,
              marginTop: 20, whiteSpace: "nowrap" }}>{props.url}</div>
          </In>
          <In delay={22}>
            <div style={{ marginTop: 20, background: RED, color: ON_ACCENT, fontFamily: FONT, fontWeight: 700,
              fontSize: fitSize([props.cta], colW - 96, 40, 24), padding: "14px 40px 18px", borderRadius: 999, whiteSpace: "nowrap" }}>
              {props.cta}
            </div>
          </In>
        </div>
      </div>
    );
  }
  return (
    <div style={{ position: "absolute", inset: 0, display: "flex", flexDirection: "column", alignItems: "center" }}>
      <In><Logo place="end" size={176} /></In>
      <div style={{ marginTop: 40, width: 416, height: 416, background: QR_LIGHT, padding: 16, borderRadius: RADIUS,
        transform: `scale(${0.7 + 0.3 * qr})`, opacity: qr }} dangerouslySetInnerHTML={{ __html: props.qrSvg }} />
      <In delay={16}>
        <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: fitSize([props.url], mid(), 44, 28), color: INK, marginTop: 32,
          whiteSpace: "nowrap" }}>{props.url}</div>
      </In>
      <In delay={22}>
        {/* the button sits below y=1100: it stays inside mid(), left of the rail, however long the call is */}
        <div style={{ marginTop: 32, background: RED, color: ON_ACCENT, fontFamily: FONT, fontWeight: 700,
          fontSize: fitSize([props.cta], mid() - 96, 48, 32), padding: "20px 48px 26px", borderRadius: 999, whiteSpace: "nowrap" }}>
          {props.cta}
        </div>
      </In>
    </div>
  );
};

export const SCENES: Record<string, React.FC<P>> = {
  anchor: Anchor, hook: Hook, stat: Stat, timeline: Timeline, where: Where, who: Who, points: Points, quote: Quote, sources: Sources, draw: Draw,
  pair: Pair, steps: Steps, bars: Bars, trend: Trend, change: Change, sign: Sign, share: Share, rail: Rail, compare: Compare,
  link: Link, agree: Agree, chapter: Chapter, ranking: Ranking, versus: Versus, countdown: Countdown, calendar: Calendar, glossary: Glossary, checklist: Checklist, impact: Impact, route: Route, budget: Budget, plate: Plate, figures: Figures, state: State, end: End,
  kinetic: Kinetic, odometer: Odometer,
  chart: Chart, sparkline: Sparkline, gauge: Gauge,
  "map-focus": MapFocus, "kpi-grid": KpiGrid, ticker: Ticker,
};
