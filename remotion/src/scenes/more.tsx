// Scenes added on 2026-11-02: a drawing (from sitech-shorts), two sides, steps and three charts. Every motion is a
// function of the frame; colors come from the brand pack (brand.ts), the accent only for the dot ("now").
import React from "react";
import { Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { CANVAS, FONT, HAS_RAIL, INK, LINE, LINE_STRONG, MUTED, PANEL, RADIUS, RAIL_X, RED, SIDE, W } from "../brand";
import { marked } from "../marker";
import { ObjectArt, threadT } from "../thread";
import type { ArtNode, Scene } from "../types";
import { beat, Chip, Dot, fitSize, Frame, In, measure, stepped, useIn, useTheme } from "../ui";
import { boilPathD, boilPoint, boilTickFor, isCurvedStroke, taperedOutline } from "../ink";

// text that reaches the lower part stays left of the like/share rail (a card's content starts further right)
const low = (inner: number) => (HAS_RAIL && RAIL_X !== null ? Math.min(inner, RAIL_X - (W - inner) / 2) : inner);
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const easeOut = Easing.out(Easing.cubic);

type P = { s: Scene; inner?: number };

/** 1450 -> "1 450", 1.5 -> "1,5": Georgian groups thousands with a space and writes decimals with a comma. */
export const num = (v: number, decimals = 0) => {
  const [i, d] = Math.abs(v).toFixed(decimals).split(".");
  return (v < 0 ? "-" : "") + i.replace(/\B(?=(\d{3})+(?!\d))/g, " ") + (d ? "," + d : "");
};
const decimalsOf = (v: number) => (String(v).split(".")[1] ?? "").length;

/** Start frames spread over the first half of the scene, so the last item still has time to be read. */
const stagger = (n: number, duration: number, first = 6, most = 14) => {
  const step = Math.min(most, Math.max(4, (duration * 0.5 - first) / Math.max(1, n)));
  return Array.from({ length: n }, (_, i) => first + i * step);
};

/** The scene's own background, for fills that hide what is behind them. */
const useGround = () => (useTheme().v === "cards" ? PANEL : CANVAS);

// ---------------------------------------------------------------- draw

const CAMEL: Record<string, string> = {
  "stroke-width": "strokeWidth", "stroke-linecap": "strokeLinecap", "stroke-linejoin": "strokeLinejoin",
  "stroke-dasharray": "strokeDasharray", "fill-opacity": "fillOpacity", "stroke-opacity": "strokeOpacity",
  "font-size": "fontSize", "font-weight": "fontWeight", "text-anchor": "textAnchor",
};
const SHAPES = new Set(["path", "line", "polyline", "polygon", "rect", "circle", "ellipse"]);
// actAt: the frame (on c.frame's clock) the voice says the scene's key phrase; an act waits for it
export type ArtCtx = {
  frame: number; fps: number; k: number; colors: Record<string, string>; actAt?: number;
  boilTick?: number; boilSeed?: number;
};

const maxDelay = (ns: ArtNode[]): number => Math.max(0, ...ns.map((n) => Math.max(n.motion ? n.delay : 0, maxDelay(n.children))));

const ACTS = new Set(["t", "m", "g"]);
const ACT = 0.9; // seconds an act takes (the plain entrances take 0.5)
const WAIT = 1.5; // seconds an act waits for the voice beyond its own delay at most
const backOut = Easing.out(Easing.back(1.6)); // a needle swings a little past its mark and settles
const TAU = 2 * Math.PI;

/** An act (t turns in, m moves in, g grows) and a loop (swing, spin, bob, pulse) around the element, in the SVG's own
 *  units, so a pivot is a point of the drawing. Every value is a function of the frame. */
const moved = (n: ArtNode, el: React.ReactNode, key: number, c: ArtCtx, start: number): React.ReactNode => {
  const mv = n.move ?? {};
  const [ax, ay] = mv.at ?? [0, 0];
  const life = (c.frame - start) / c.fps; // seconds since it began to enter
  let out = el;
  if (n.motion && ACTS.has(n.motion)) {
    const lin = interpolate(c.frame - start, [0, ACT * c.fps], [0, 1], clamp);
    const fade = Math.min(1, lin * 4);
    let transform = "";
    if (n.motion === "t") transform = `rotate(${(mv.turn ?? -40) * (1 - backOut(lin))} ${ax} ${ay})`;
    if (n.motion === "m") {
      const e = 1 - easeOut(lin);
      transform = `translate(${(mv.from?.[0] ?? 0) * e} ${(mv.from?.[1] ?? 80) * e})`;
    }
    if (n.motion === "g") transform = `translate(${ax} ${ay}) scale(${Math.max(0.001, backOut(lin))}) translate(${-ax} ${-ay})`;
    out = <g key={key} transform={transform} opacity={fade}>{out}</g>;
  }
  const ramp = interpolate(life, [0, 1.2], [0, 1], clamp); // a loop grows in as the part arrives
  const loops: string[] = [];
  if (mv.swing) loops.push(`rotate(${mv.swing * Math.sin((TAU * life) / 2.4) * ramp} ${ax} ${ay})`);
  if (mv.spin) loops.push(`rotate(${mv.spin * Math.max(0, life)} ${ax} ${ay})`);
  if (mv.bob) loops.push(`translate(0 ${mv.bob * Math.sin((TAU * life) / 3) * ramp})`);
  if (mv.pulse) {
    const s = 1 + 0.1 * (0.5 - 0.5 * Math.cos((TAU * Math.max(0, life)) / 1.6)) * ramp;
    loops.push(`translate(${ax} ${ay}) scale(${s}) translate(${-ax} ${-ay})`);
  }
  return loops.length ? <g key={key} transform={loops.join(" ")}>{out}</g> : out;
};

/** One element of the drawing. r rises, p pops, s draws its stroke; a group that draws passes it to its shapes.
 *  The motion sits on a wrapper <g>, so the element's own transform attribute stays as the writer set it. An act
 *  (t, m, g) starts at its delay or, later, when the voice says the scene's key phrase (c.actAt). */
export const artNode = (n: ArtNode, key: number, c: ArtCtx, drawing: number | null): React.ReactNode => {
  const own = n.delay * c.k * c.fps;
  // an act waits for the key phrase, but at most WAIT: a part that acts is hidden until it starts
  const start = n.motion && ACTS.has(n.motion) && c.actAt !== undefined
    ? Math.min(Math.max(own, c.actAt), own + WAIT * c.fps) : own;
  if (n.motion && ACTS.has(n.motion)) {
    return moved(n, artNode({ ...n, motion: null, move: undefined }, key, c, drawing), key, c, start);
  }
  if (n.move) {
    return moved(n, artNode({ ...n, move: undefined }, key, c, drawing), key, c, start);
  }
  const t = n.motion ? interpolate(c.frame - own, [0, 0.5 * c.fps], [0, 1], { ...clamp, easing: easeOut }) : 1;
  const draws = n.motion === "s" ? t : drawing;

  let el: React.ReactNode;
  if (n.tag === "path" && isCurvedStroke(n.attrs)) {
    const sw = Number(n.attrs["stroke-width"] ?? 6) || 6;
    const strokeColor = c.colors[n.attrs.stroke] ?? n.attrs.stroke;
    const progress = draws !== null ? draws : 1;
    const outline = taperedOutline(n.attrs.d, sw, progress, c.boilTick, c.boilSeed ?? 0);
    if (outline === "") {
      el = <g key={key} />;
    } else if (outline) {
      const pathProps: Record<string, unknown> = {
        key,
        d: outline,
        fill: strokeColor,
        stroke: "none",
      };
      if (n.attrs.opacity !== undefined) pathProps.opacity = n.attrs.opacity;
      if (n.attrs["stroke-opacity"] !== undefined) {
        pathProps.fillOpacity = n.attrs["stroke-opacity"];
      } else if (n.attrs["fill-opacity"] !== undefined) {
        pathProps.fillOpacity = n.attrs["fill-opacity"];
      }
      if (n.attrs.transform !== undefined) pathProps.transform = n.attrs.transform;
      el = React.createElement("path", pathProps);
    }
  }

  if (!el) {
    const props: Record<string, unknown> = { key };
    for (const [a, v] of Object.entries(n.attrs)) {
      props[CAMEL[a] ?? a] = a === "fill" || a === "stroke" ? (c.colors[v] ?? v) : v;
    }
    if (c.boilTick !== undefined && n.tag !== "text") {
      const seed = c.boilSeed ?? 0;
      const tick = c.boilTick;
      if (n.tag === "path" && typeof props.d === "string") {
        props.d = boilPathD(props.d, tick, seed, 1.0);
      } else if (n.tag === "line") {
        const x1 = Number(props.x1), y1 = Number(props.y1);
        const x2 = Number(props.x2), y2 = Number(props.y2);
        if (Number.isFinite(x1) && Number.isFinite(y1)) {
          const [bx1, by1] = boilPoint(x1, y1, tick, seed, 1.0);
          props.x1 = bx1;
          props.y1 = by1;
        }
        if (Number.isFinite(x2) && Number.isFinite(y2)) {
          const [bx2, by2] = boilPoint(x2, y2, tick, seed, 1.0);
          props.x2 = bx2;
          props.y2 = by2;
        }
      } else if (n.tag === "circle") {
        const cx = Number(props.cx), cy = Number(props.cy);
        if (Number.isFinite(cx) && Number.isFinite(cy)) {
          const [bcx, bcy] = boilPoint(cx, cy, tick, seed, 0.65);
          props.cx = bcx;
          props.cy = bcy;
        }
      } else if ((n.tag === "polyline" || n.tag === "polygon") && typeof props.points === "string") {
        const nums = props.points.trim().split(/[\s,]+/).map(Number);
        if (nums.length >= 2 && nums.every(Number.isFinite)) {
          const boiled: number[] = [];
          for (let pi = 0; pi + 1 < nums.length; pi += 2) {
            const [bx, by] = boilPoint(nums[pi], nums[pi + 1], tick, seed, 1.0);
            boiled.push(bx, by);
          }
          props.points = boiled.join(" ");
        }
      }
    }
    if (draws !== null && SHAPES.has(n.tag)) {
      Object.assign(props, { pathLength: 1, strokeDasharray: 1, strokeDashoffset: 1 - draws });
    }
    if (n.tag === "text") {
      el = React.createElement("text", { ...props, fontFamily: FONT, stroke: "none" }, n.text);
    } else {
      el = React.createElement(n.tag, props, ...n.children.map((ch, i) => artNode(ch, i, c, draws)));
    }
  }
  if (n.motion === "r") {
    return <g key={key} style={{ opacity: t, transform: `translateY(${(1 - t) * 24}px)` }}>{el}</g>;
  }
  if (n.motion === "p") {
    return (
      <g key={key} style={{ opacity: Math.min(1, t * 1.4), transform: `scale(${0.6 + 0.4 * t})`, transformBox: "fill-box",
        transformOrigin: "center" }}>{el}</g>
    );
  }
  return el;
};

/** A line drawing of what the story is about (tt_shorts/art.py sanitizes the writer's SVG into s.art). */
export const Draw: React.FC<P> = ({ s, inner = W - 2 * SIDE }) => {
  const { props } = useTheme();
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const ground = useGround();
  const art = s.art ?? [];
  const last = maxDelay(art);
  const room = (s.duration / fps) * 0.55 - 0.5; // the drawing is complete by about half the scene
  const k = last > 0 ? Math.max(0.2, Math.min(1, room / last)) : 1;
  const colors = { ACCENT: RED, INK, MUTED, LINE: LINE_STRONG, CANVAS: ground, none: "none" };
  const boilTick = boilTickFor(props, s.from + frame);
  const height = Math.round((inner * 640) / 952);
  return (
    <Frame s={s}>
      {props.thread && s.thread ? (
        <ObjectArt th={props.thread} art={props.thread.art} t={threadT(s, frame)} drawn={frame} id="own" width={inner} height={height} />
      ) : (
        <svg width={inner} height={height} viewBox="0 0 952 640" fill="none" strokeLinecap="round" strokeLinejoin="round"
          style={{ overflow: "visible", flex: "none" }}>
          {art.map((n, i) => artNode(n, i, { frame, fps, k, colors, actAt: s.mark?.at, boilTick }, null))}
        </svg>
      )}
      {s.label && (
        <In delay={Math.round(last * k * fps) + 6}>
          <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: 52, lineHeight: 1.2, color: INK, marginTop: 24,
            maxWidth: low(inner) }}>{marked(s, "label", s.label, { px: 52 })}</div>
        </In>
      )}
    </Frame>
  );
};

// ---------------------------------------------------------------- pair

/** Two sides: two cards with a drawn divider between them (the optional word on it, else the dot). */
export const Pair: React.FC<P> = ({ s, inner = W - 2 * SIDE }) => {
  const items = (s.items ?? []).slice(0, 2).map((it) => (typeof it === "string" ? { title: it } : it));
  const width = low(inner);
  const size = fitSize(items.map((it) => it.title ?? ""), width - 96, 96, 48);
  const line = useIn(10, 22, 120);
  const card = (i: number) => {
    const it = items[i];
    if (!it) return null;
    return (
      <In delay={4 + i * 10} at={beat(s, `items.${i}`)}>
        <div style={{ width, boxSizing: "border-box", padding: "36px 48px 40px", background: PANEL, borderRadius: RADIUS,
          border: `2px solid ${i === 0 ? LINE_STRONG : LINE}` }}>
          <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: size, lineHeight: 1.16, color: INK, whiteSpace: "nowrap" }}>
            {marked(s, `items.${i}.title`, it.title, { px: size })}
          </div>
          {it.sub && <div style={{ fontFamily: FONT, fontWeight: 400, fontSize: 40, lineHeight: 1.3, color: MUTED, marginTop: 12 }}>{marked(s, `items.${i}.sub`, it.sub, { px: 40 })}</div>}
        </div>
      </In>
    );
  };
  return (
    <Frame s={s}>
      {card(0)}
      <div style={{ display: "flex", alignItems: "center", gap: 24, width, margin: "32px 0" }}>
        <div style={{ flex: 1, height: 4, background: INK, transform: `scaleX(${line})`, transformOrigin: "right" }} />
        {s.between ? <span style={{ opacity: line }}><Chip size={36}>{s.between}</Chip></span> : <Dot size={24} pulse />}
        <div style={{ flex: 1, height: 4, background: INK, transform: `scaleX(${line})`, transformOrigin: "left" }} />
      </div>
      {card(1)}
    </Frame>
  );
};

// ---------------------------------------------------------------- steps

/** 2-4 steps in order; each arrow draws itself just before its step rises in; the current step is filled. */
export const Steps: React.FC<P> = ({ s, inner = W - 2 * SIDE }) => {
  const items = (s.items ?? []).slice(0, 4).map((it) => (typeof it === "string" ? it : it.title ?? it.label ?? ""));
  const frame = useCurrentFrame();
  const ground = useGround();
  const width = low(inner);
  // each step comes in when it is said (tt_shorts/beats.py), else on the stagger
  const starts = stagger(items.length, s.duration, 6, 16).map((f, i) => beat(s, `items.${i}`) ?? f);
  const active = starts.reduce((a, st, i) => (frame >= st ? i : a), 0);
  const many = items.length > 3;
  const size = many ? 56 : 64;
  const gap = many ? 64 : 88; // the arrow's height
  const circle = many ? 88 : 96;
  return (
    <Frame s={s}>
      {items.map((t, i) => {
        const arrow = interpolate(frame - (starts[i] - 8), [0, 8], [0, 1], clamp);
        return (
          <React.Fragment key={i}>
            {i > 0 && (
              <svg width={circle} height={gap} style={{ display: "block", flex: "none" }}>
                <path d={`M${circle / 2} 6V${gap - 8}`} stroke={LINE_STRONG} strokeWidth={4} fill="none" strokeLinecap="round"
                  pathLength={1} strokeDasharray={1} strokeDashoffset={1 - arrow} />
                <path d={`M${circle / 2 - 12} ${gap - 20}L${circle / 2} ${gap - 6}L${circle / 2 + 12} ${gap - 20}`} stroke={INK} strokeWidth={4} fill="none"
                  strokeLinecap="round" strokeLinejoin="round" opacity={arrow > 0.9 ? 1 : 0} />
              </svg>
            )}
            <In delay={starts[i]} at={beat(s, `items.${i}`)}>
              <div style={{ display: "flex", alignItems: "center", gap: 32, width }}>
                <div style={{ width: circle, height: circle, borderRadius: circle / 2, flex: "none", display: "flex", alignItems: "center",
                  justifyContent: "center", boxSizing: "border-box", fontFamily: FONT, fontWeight: 700, fontSize: circle * 0.46,
                  background: i === active ? INK : ground, color: i === active ? ground : INK,
                  border: i === active ? "none" : `3px solid ${LINE_STRONG}` }}>{i + 1}</div>
                <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: size, lineHeight: 1.2, flex: 1,
                  color: i <= active ? INK : MUTED }}>{marked(s, `items.${i}`, t, { px: size })}</div>
                <span style={{ opacity: i === active ? 1 : 0, flex: "none" }}><Dot size={22} pulse /></span>
              </div>
            </In>
          </React.Fragment>
        );
      })}
    </Frame>
  );
};

// ---------------------------------------------------------------- charts

const Unit: React.FC<{ text?: string }> = ({ text }) =>
  text ? (
    <In delay={2}>
      <div style={{ fontFamily: FONT, fontWeight: 600, fontSize: 36, lineHeight: 1.3, color: MUTED, marginBottom: 16 }}>{text}</div>
    </In>
  ) : null;

/** 2-5 values as bars from zero, growing one after another; the largest is ink with the dot, the rest muted. */
export const Bars: React.FC<P> = ({ s, inner = W - 2 * SIDE }) => {
  const items = (s.items ?? []).slice(0, 5).filter((it): it is { label: string; value: number } =>
    typeof it !== "string" && typeof it.value === "number");
  const frame = useCurrentFrame();
  const width = low(inner);
  if (!items.length) return null;
  const max = Math.max(...items.map((it) => it.value));
  const dec = Math.max(...items.map((it) => decimalsOf(it.value)));
  const fallback = stagger(items.length, s.duration, 6, 10);
  const starts = items.map((_, i) => i === 0 ? fallback[0] : (beat(s, `items.${i}`) ?? fallback[i]));
  const valueW = (Math.max(...items.map((it) => measure(num(it.value, dec), 700))) * 56) / 100 + 48;
  const barMax = width - valueW;
  const top = items.reduce((a, it, i) => (it.value > items[a].value ? i : a), 0);
  const tight = items.length > 4;
  return (
    <Frame s={s}>
      <Unit text={s.unit} />
      <div style={{ display: "flex", flexDirection: "column", gap: tight ? 20 : 32, width }}>
        {items.map((it, i) => {
          const op = interpolate(frame - Math.max(0, starts[i] - 4), [0, 10], [0, 1], clamp);
          const t = interpolate(frame - starts[i], [0, 16], [0, 1], { ...clamp, easing: easeOut });
          return (
            <div key={i} style={{ opacity: op }}>
              <div style={{ fontFamily: FONT, fontWeight: 600, fontSize: tight ? 34 : 38, lineHeight: 1.3, color: INK,
                whiteSpace: "nowrap", overflow: "hidden" }}>{it.label}</div>
              <div style={{ display: "flex", alignItems: "center", gap: 32, marginTop: 8 }}>
                <div style={{ position: "relative", width: Math.max(8, (barMax * it.value * t) / max), height: tight ? 40 : 48,
                  background: i === top ? INK : MUTED, borderRadius: 4, flex: "none" }}>
                  {i === top && t > 0.98 && <span style={{ position: "absolute", right: -12, top: tight ? 8 : 12 }}><Dot size={24} /></span>}
                </div>
                <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: 56, lineHeight: 1, color: INK, whiteSpace: "nowrap" }}>
                  {num(it.value * t, dec)}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </Frame>
  );
};

/** 3-8 values over time: the line draws itself left to right, points appear as it passes, the dot sits on "now". */
export const Trend: React.FC<P> = ({ s, inner = W - 2 * SIDE }) => {
  const items = (s.items ?? []).slice(0, 8).filter((it): it is { label: string; value: number } =>
    typeof it !== "string" && typeof it.value === "number");
  const frame = useCurrentFrame();
  const ground = useGround();
  const { fps } = useVideoConfig();
  const width = low(inner);
  if (items.length < 2) return null;
  const height = inner < W - 2 * SIDE - 40 ? 400 : 480;
  const padT = 96, padB = 72, padX = 28;
  const vals = items.map((it) => it.value);
  const lo = Math.min(...vals), hi = Math.max(...vals);
  const last = items.length - 1;
  const x = (i: number) => padX + (i * (width - 2 * padX)) / last;
  const y = (v: number) => padT + (1 - (v - lo) / (hi - lo || 1)) * (height - padT - padB);
  const d = items.map((it, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(it.value).toFixed(1)}`).join(" ");
  const span = Math.min(1.4 * fps, s.duration * 0.45);
  const run = stepped(s, frame, interpolate(frame, [8, 8 + span], [0, 1], { ...clamp, easing: Easing.inOut(Easing.cubic) }));
  const reached = (i: number) => run >= i / last - 1e-6;
  const dec = Math.max(...vals.map(decimalsOf));
  const showAll = items.length <= 5;
  return (
    <Frame s={s}>
      <Unit text={s.unit} />
      <svg width={width} height={height} style={{ overflow: "visible", flex: "none" }}>
        {[0, 0.5, 1].map((f) => {
          const yy = padT + f * (height - padT - padB);
          return <line key={f} x1={0} x2={width} y1={yy} y2={yy} stroke={LINE} strokeWidth={2} />;
        })}
        <path d={d} fill="none" stroke={INK} strokeWidth={8} strokeLinecap="round" strokeLinejoin="round"
          pathLength={1} strokeDasharray={1} strokeDashoffset={1 - run} />
        {items.map((it, i) => (i < last && reached(i)
          ? <circle key={i} cx={x(i)} cy={y(it.value)} r={10} fill={ground} stroke={INK} strokeWidth={5} /> : null))}
        {run > 0.98 && <circle cx={x(last)} cy={y(items[last].value)} r={18} fill={RED} />}
        {[0, last].map((i) => (reached(i) ? (
          <text key={`v${i}`} x={x(i)} y={y(items[i].value) - 32} textAnchor={i === 0 ? "start" : "end"} fontFamily={FONT}
            fontWeight={700} fontSize={52} fill={i === last ? INK : MUTED}>{num(items[i].value, dec)}</text>
        ) : null))}
        {items.map((it, i) => ((showAll || i === 0 || i === last) ? (
          <text key={`l${i}`} x={x(i)} y={height - 16} fontFamily={FONT} fontWeight={600} fontSize={32} fill={MUTED}
            textAnchor={i === 0 ? "start" : i === last ? "end" : "middle"}>{it.label}</text>
        ) : null))}
      </svg>
      {s.label && (
        <In delay={Math.round(8 + span)} at={beat(s, "label")}>
          <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: 52, lineHeight: 1.2, color: INK, marginTop: 24, maxWidth: width }}>
            {marked(s, "label", s.label, { px: 52 })}
          </div>
        </In>
      )}
    </Frame>
  );
};

/** One value then and now: the old one muted, an arrow draws, the new one rolls up from the old to its value. */
export const Change: React.FC<P> = ({ s, inner = W - 2 * SIDE }) => {
  const frame = useCurrentFrame();
  const width = low(inner);
  const b = s.before, a = s.after;
  if (!b || !a) return null;
  const dec = Math.max(decimalsOf(b.value), decimalsOf(a.value));
  const size = fitSize([num(a.value, dec), num(b.value, dec)], width - (s.unit ? measure(s.unit, 600) * 0.52 + 96 : 96), 280, 96);
  const arrow = interpolate(frame, [10, 22], [0, 1], clamp);
  const roll = stepped(s, frame, interpolate(frame, [20, 46], [0, 1], { ...clamp, easing: easeOut }));
  const label = (text: string, color: string) => (
    <div style={{ fontFamily: FONT, fontWeight: 600, fontSize: 40, lineHeight: 1.3, color }}>{text}</div>
  );
  const unit = (color: string, sz: number) => s.unit
    ? <span style={{ fontFamily: FONT, fontWeight: 600, fontSize: sz, color }}>{s.unit}</span> : null;
  return (
    <Frame s={s}>
      <In delay={4}>
        {label(b.label, MUTED)}
        <div style={{ display: "flex", alignItems: "baseline", gap: 16 }}>
          <span style={{ fontFamily: FONT, fontWeight: 700, fontSize: Math.round(size * 0.6), lineHeight: 1.05, color: MUTED }}>
            {num(b.value, dec)}
          </span>
          {unit(MUTED, 40)}
        </div>
      </In>
      <svg width={80} height={96} style={{ display: "block", flex: "none", margin: "12px 0" }}>
        <path d="M40 6V82" stroke={INK} strokeWidth={6} fill="none" strokeLinecap="round" pathLength={1} strokeDasharray={1}
          strokeDashoffset={1 - arrow} />
        <path d="M22 64L40 84L58 64" stroke={INK} strokeWidth={6} fill="none" strokeLinecap="round" strokeLinejoin="round"
          opacity={arrow > 0.95 ? 1 : 0} />
      </svg>
      <In delay={14}>
        {label(a.label, INK)}
        <div style={{ display: "flex", alignItems: "baseline", gap: 16 }}>
          <span style={{ fontFamily: FONT, fontWeight: 700, fontSize: size, lineHeight: 1.05, color: INK }}>
            {num(b.value + (a.value - b.value) * roll, dec)}
          </span>
          {unit(INK, 52)}
          <span style={{ opacity: roll > 0.98 ? 1 : 0 }}><Dot size={28} pulse /></span>
        </div>
      </In>
      {s.label && (
        <In delay={30}>
          <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: 48, lineHeight: 1.2, color: INK, marginTop: 32, maxWidth: width }}>
            {marked(s, "label", s.label, { px: 48 })}
          </div>
        </In>
      )}
    </Frame>
  );
};

// ---------------------------------------------------------------- figures

/** 2-4 number tiles: each a label, its number counted up, and its own unit (tiles may differ in unit, bars may not).
 *  Two tiles stack; three or four make a grid of two columns (a third tile spans both). Ink and muted only. */
export const Figures: React.FC<P> = ({ s, inner = W - 2 * SIDE }) => {
  const items = (s.items ?? []).slice(0, 4).filter((it): it is { label: string; value: number; unit?: string } =>
    typeof it !== "string" && typeof it.value === "number");
  const frame = useCurrentFrame();
  const width = low(inner);
  if (items.length < 2) return null;
  const grid = items.length > 2;
  const gap = 24;
  const tileW = grid ? (width - gap) / 2 : width;
  const decs = items.map((it) => decimalsOf(it.value));
  const size = fitSize(items.map((it, i) => num(it.value, decs[i])), tileW - 64, grid ? 84 : 112, 40);
  const starts = stagger(items.length, s.duration, 6, 12);
  const span = (i: number) => grid && items.length === 3 && i === 2;
  return (
    <Frame s={s}>
      <div style={{ display: "grid", gridTemplateColumns: grid ? "1fr 1fr" : "1fr", gap, width, marginTop: 12 }}>
        {items.map((it, i) => {
          const t = interpolate(frame - starts[i], [0, 24], [0, 1], { ...clamp, easing: easeOut });
          return (
            <div key={i} style={{ gridColumn: span(i) ? "1 / span 2" : undefined, opacity: Math.min(1, t * 3),
              border: `2px solid ${LINE_STRONG}`, borderRadius: RADIUS, padding: "24px 32px 28px", overflow: "hidden" }}>
              <div style={{ fontFamily: FONT, fontWeight: 600, fontSize: 32, lineHeight: 1.3, color: MUTED,
                whiteSpace: "nowrap", overflow: "hidden" }}>{it.label}</div>
              <div style={{ fontFamily: FONT, fontWeight: 700, fontSize: size, lineHeight: 1.1, color: INK,
                whiteSpace: "nowrap", marginTop: 8 }}>{num(it.value * t, decs[i])}</div>
              <div style={{ fontFamily: FONT, fontWeight: 600, fontSize: 32, lineHeight: 1.3, color: MUTED,
                whiteSpace: "nowrap", minHeight: 42 }}>{it.unit ?? ""}</div>
            </div>
          );
        })}
      </div>
    </Frame>
  );
};
