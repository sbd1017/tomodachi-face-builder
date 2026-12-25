// Short personality quiz -> slider positions; voice choices -> voice slider values.

import type { PersonalityConfig, Values } from "./personality";
import { clampValues, defaults } from "./personality";

export interface QuizAnswer {
  text: string;
  effects: Record<string, number>; // slider id -> notches to move
}

export interface QuizQuestion {
  q: string;
  answers: QuizAnswer[];
}

// Slider ids follow config/personalities.yaml: movement (slow-quick), speech (polite-honest),
// energy (flat-varied), thinking (serious-relaxed), overall (normal-quirky).
export const QUIZ: QuizQuestion[] = [
  { q: "How do they get through a busy day?", answers: [
    { text: "Unhurried, one thing at a time", effects: { movement: -2 } },
    { text: "Steady pace", effects: {} },
    { text: "Rushing about, always on the go", effects: { movement: 2 } },
  ] },
  { q: "Someone's made a mistake. What do they say?", answers: [
    { text: "Something tactful and kind", effects: { speech: -2 } },
    { text: "A gentle hint", effects: {} },
    { text: "Exactly what they think", effects: { speech: 2 } },
  ] },
  { q: "When they're happy, you can tell because…", answers: [
    { text: "You can't, really", effects: { energy: -2 } },
    { text: "A smile", effects: {} },
    { text: "Everyone within a mile knows", effects: { energy: 2 } },
  ] },
  { q: "Faced with a deadline, they…", answers: [
    { text: "Plan it carefully and start early", effects: { thinking: -2 } },
    { text: "Get it done", effects: {} },
    { text: "It'll be fine. Probably.", effects: { thinking: 2 } },
  ] },
  { q: "How would friends describe their taste and habits?", answers: [
    { text: "Classic, sensible", effects: { overall: -2 } },
    { text: "A bit of both", effects: {} },
    { text: "Wonderfully odd", effects: { overall: 2 } },
  ] },
  { q: "At a party they're…", answers: [
    { text: "In a quiet corner", effects: { energy: -1, movement: -1 } },
    { text: "Chatting with a few people", effects: {} },
    { text: "Running the playlist and the dance floor", effects: { energy: 1, movement: 1 } },
  ] },
  { q: "How do they give feedback on your cooking?", answers: [
    { text: "\"Lovely, thank you!\" whatever it tastes like", effects: { speech: -1 } },
    { text: "Honest but kind", effects: {} },
    { text: "A frank review with a score out of ten", effects: { speech: 1, thinking: -1 } },
  ] },
  { q: "Holiday plans?", answers: [
    { text: "Itinerary, spreadsheet, backups", effects: { thinking: -1 } },
    { text: "A rough plan", effects: {} },
    { text: "Turn up and see what happens", effects: { thinking: 1, overall: 1 } },
  ] },
  { q: "Their reaction to a surprise?", answers: [
    { text: "Calm nod", effects: { energy: -1 } },
    { text: "Pleased", effects: {} },
    { text: "Screams, then hugs everyone", effects: { energy: 1 } },
  ] },
  { q: "If they were an animal, they'd be…", answers: [
    { text: "A tortoise", effects: { movement: -1, thinking: 1 } },
    { text: "A dog", effects: { energy: 1 } },
    { text: "A hummingbird", effects: { movement: 1, energy: 1 } },
  ] },
];

/** answers[i] = chosen answer index for question i (undefined = skipped). */
export function quizToSliders(answers: (number | undefined)[], cfg: PersonalityConfig): Values {
  const values = defaults(cfg);
  // Start in the middle of the 8 notches (4.5) so one nudge either way lands on 3 or 6.
  const acc: Record<string, number> = {};
  for (const s of cfg.sliders) acc[s.id] = (s.min + s.max) / 2;
  answers.forEach((a, i) => {
    if (a === undefined) return;
    for (const [id, d] of Object.entries(QUIZ[i]?.answers[a]?.effects ?? {})) {
      if (id in acc) acc[id] += d;
    }
  });
  // Untouched sliders sit at 4.5: keep the default notch for those rather than rounding up.
  for (const s of cfg.sliders) values[s.id] = acc[s.id] === (s.min + s.max) / 2 ? values[s.id] : Math.round(acc[s.id]);
  return clampValues(values, cfg);
}

export type VoiceChoice = { pitch: "high" | "mid" | "deep"; speed: "fast" | "mid" | "slow"; energy: "energetic" | "mid" | "calm" };

/** Positions 0..1 for the voice sliders researched in creator_options.yaml. */
export function voicePositions(c: VoiceChoice): Record<string, number> {
  const lvl = { high: 0.85, mid: 0.5, deep: 0.15, fast: 0.8, slow: 0.2, energetic: 0.85, calm: 0.2 } as const;
  return {
    pitch: lvl[c.pitch],
    depth: c.pitch === "deep" ? 0.8 : c.pitch === "high" ? 0.2 : 0.5,
    speed: lvl[c.speed],
    rise_fall: lvl[c.energy],
  };
}
