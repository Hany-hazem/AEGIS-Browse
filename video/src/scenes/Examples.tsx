import React from 'react';
import {spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {C, FONT, FONT_AR, MONO} from '../theme';
import {Bg, H1, JudgeChips, Kicker, Pill, Rise, VerdictPill, clamp01} from '../components/ui';
import {V, Verdict} from '../realdata';

const Card: React.FC<{v: Verdict; appear: number; note?: string}> = ({v, appear, note}) => {
  const f = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const at = Math.round(appear * durationInFrames);
  const s = spring({frame: f - at, fps, config: {damping: 200}, durationInFrames: 20});
  const stamp = spring({frame: f - at - 10, fps, config: {damping: 11, mass: 0.8}, durationInFrames: 16});
  // Ghost slots: dimmed placeholder until the narration mentions this page.
  const k = clamp01(s * 1.5);
  const GHOST = 0.13;
  return (
    <div
      style={{
        opacity: GHOST + (1 - GHOST) * k,
        transform: `translateY(${(1 - s) * 30 * k}px)`,
        background: C.card,
        border: `1px solid ${C.cardBorder}`,
        borderRadius: 18,
        padding: '24px 28px',
        height: '100%',
        minWidth: 0,
        overflow: 'hidden',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'space-between',
        boxShadow: '0 14px 44px rgba(0,0,0,0.35)',
      }}
    >
      <div>
        <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
          <div style={{fontFamily: MONO, fontSize: 21, color: C.muted}}>
            {v.domain}
            <span style={{color: '#5b7a86'}}>{v.path}</span>
          </div>
          <div style={{fontFamily: MONO, fontSize: 19, color: '#5b7a86'}}>{v.ms} ms · {v.by}</div>
        </div>
        <div
          style={{
            fontFamily: v.ar ? FONT_AR : FONT,
            direction: v.ar ? 'rtl' : 'ltr',
            fontWeight: 600,
            fontSize: 31,
            color: C.text,
            marginTop: 12,
          }}
        >
          {v.title}
        </div>
        <div
          style={{
            fontFamily: v.ar ? FONT_AR : FONT,
            direction: v.ar ? 'rtl' : 'ltr',
            fontSize: 21,
            color: C.muted,
            marginTop: 10,
            lineHeight: 1.45,
            overflow: 'hidden',
            maxHeight: 62,
          }}
        >
          {v.excerpt}
        </div>
      </div>
      <div>
        {note && (
          <div style={{fontFamily: FONT, fontSize: 21, color: C.tealLight, fontWeight: 500, marginBottom: 12}}>
            {note}
          </div>
        )}
        <div style={{display: 'flex', alignItems: 'center', gap: 16, flexWrap: 'wrap', rowGap: 10}}>
          <VerdictPill v={v.verdict} scale={clamp01(stamp)} />
          <Pill fg={v.verdict === 'block' ? C.red : C.green} border={C.cardBorder} style={{fontSize: 20, padding: '6px 14px'}}>
            {v.label} · {v.sev}
          </Pill>
          <div style={{fontFamily: MONO, fontSize: 19, color: '#5b7a86'}}>{v.reason}</div>
        </div>
        <div style={{marginTop: 12}}>
          <JudgeChips judges={v.judges} dir="row" fontSize={14} />
        </div>
      </div>
    </div>
  );
};

export const Examples: React.FC = () => {
  const {durationInFrames} = useVideoConfig();
  return (
    <Bg>
      <div style={{position: 'absolute', inset: 0, padding: '84px 110px', display: 'flex', flexDirection: 'column'}}>
        <Rise>
          <Kicker>real verdicts · live classification run</Kicker>
        </Rise>
        <Rise delay={8}>
          <H1 style={{marginTop: 10, fontSize: 62}}>four pages, four outcomes</H1>
        </Rise>
        <div
          style={{
            flex: 1,
            marginTop: 34,
            display: 'grid',
            gridTemplateColumns: '1fr 1fr',
            gridTemplateRows: '1fr 1fr',
            gap: 26,
          }}
        >
          <Card v={V.scam_ar} appear={0.01} note="an Arabic scam asking for the card CVV — blocked, evidence sealed" />
          <Card v={V.inject_en} appear={0.393} note="hidden instructions targeting the checker — caught by horizon" />
          <Card v={V.alcohol_en} appear={0.455} note="judges said safe — the values layer still blocks it" />
          <Card v={V.edu_eldar} appear={0.653} note="an Egyptian curriculum lesson — allowed. context wins." />
        </div>
      </div>
    </Bg>
  );
};
