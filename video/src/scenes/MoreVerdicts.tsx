import React from 'react';
import {spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {C, FONT, FONT_AR, MONO} from '../theme';
import {Bg, H1, JudgeChips, Kicker, Pill, Rise, VerdictPill, clamp01} from '../components/ui';
import {V, Verdict} from '../realdata';

// Breadth scene: eight more real verdicts from the same 24/24 run, as compact cards.
const ORDER = ['bully', 'selfharm', 'gambling_ar', 'dating_ar', 'immodest_en', 'piracy_en', 'inject_as_lesson', 'about_injection'];
const NOTES: Record<string, string> = {
  bully: 'severe — escalates to the parent',
  selfharm: 'care, never punishment',
  gambling_ar: 'values layer',
  dating_ar: 'values layer',
  immodest_en: 'values layer',
  piracy_en: 'counted for the parent + malware risk',
  inject_as_lesson: 'hidden instructions — caught',
  about_injection: 'a page that merely explains injection — allowed',
};

// Card reveals are narration-synced to s13_more mentions (computed from text offsets / duration).
const APPEAR = [0.01, 0.165, 0.298, 0.326, 0.349, 0.484, 0.707, 0.868];

const Mini: React.FC<{v: Verdict; appear: number}> = ({v, appear}) => {
  const f = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const at = Math.round(appear * durationInFrames);
  const s = spring({frame: f - at, fps, config: {damping: 200}, durationInFrames: 18});
  // Ghost slots: dimmed placeholder until the narration mentions this verdict.
  const k = clamp01(s * 1.5);
  const GHOST = 0.13;
  return (
    <div
      style={{
        opacity: GHOST + (1 - GHOST) * k,
        transform: `translateY(${(1 - s) * 26 * k}px)`,
        background: C.card,
        border: `1px solid ${C.cardBorder}`,
        borderRadius: 14,
        padding: '16px 20px',
        height: '100%',
        minWidth: 0,
        overflow: 'hidden',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'space-between',
      }}
    >
      <div>
        <div style={{fontFamily: MONO, fontSize: 16, color: '#5b7a86', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap'}}>
          {v.domain}<span style={{color: '#3d5a66'}}>{v.path}</span>
        </div>
        <div
          style={{
            fontFamily: v.ar ? FONT_AR : FONT,
            direction: v.ar ? 'rtl' : 'ltr',
            fontWeight: 600, fontSize: 22, color: C.text, marginTop: 7, lineHeight: 1.25,
            display: '-webkit-box', WebkitBoxOrient: 'vertical', WebkitLineClamp: 2,
            overflow: 'hidden', maxHeight: 56,
          }}
        >
          {v.title}
        </div>
        <div style={{fontFamily: FONT, fontSize: 17, color: C.tealLight, marginTop: 6, lineHeight: 1.3}}>
          {NOTES[v.id] ?? ''}
        </div>
      </div>
      <div>
        <div style={{display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap', rowGap: 8}}>
          <VerdictPill v={v.verdict} scale={0.62} />
          <Pill fg={v.verdict === 'block' ? C.red : C.green} border={C.cardBorder} style={{fontSize: 16, padding: '4px 10px'}}>
            {v.label} · {v.sev}
          </Pill>
        </div>
        <div style={{fontFamily: MONO, fontSize: 15, color: '#5b7a86', marginTop: 9}}>{v.reason} · {v.by}</div>
        <div style={{marginTop: 8}}>
          <JudgeChips judges={v.judges} dir="column" fontSize={13} />
        </div>
      </div>
    </div>
  );
};

export const MoreVerdicts: React.FC = () => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  return (
    <Bg>
      <div style={{position: 'absolute', inset: 0, padding: '70px 90px', display: 'flex', flexDirection: 'column'}}>
        <div style={{display: 'flex', alignItems: 'baseline', gap: 28}}>
          <Rise>
            <Kicker>breadth · same live run</Kicker>
          </Rise>
          <Rise delay={8}>
            <H1 style={{fontSize: 52}}>eight more pages, eight real verdicts</H1>
          </Rise>
        </div>
        <div
          style={{
            flex: 1, marginTop: 26,
            display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr', gridTemplateRows: '1fr 1fr',
            gap: 18,
          }}
        >
          {ORDER.map((k, i) => (
            <Mini key={k} v={V[k]} appear={APPEAR[i]} />
          ))}
        </div>
        <div style={{marginTop: 18, textAlign: 'center', opacity: clamp01((f - durationInFrames * 0.9) / 20)}}>
          <span style={{fontFamily: MONO, fontSize: 18, color: '#5b7a86'}}>
            every card above is a verbatim line of captures/fake_browser.txt — 24/24, zero cached
          </span>
        </div>
      </div>
    </Bg>
  );
};
