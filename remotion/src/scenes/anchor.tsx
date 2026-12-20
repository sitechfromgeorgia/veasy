// The code-only anchor scene (brushes/anchor.json, tt_shorts/anchor.py): no story text of its own.
// The studio clip is drawn behind every scene that carries s.anchor by Anchor.tsx (AnchorBackdrop); this component
// only fills the scene host transparently, so captions and the DOM probe stay as they are.
import React from "react";
import type { Scene } from "../types";

export const Anchor: React.FC<{ s: Scene; inner?: number }> = () => (
  <div style={{ position: "absolute", inset: 0 }} />
);
