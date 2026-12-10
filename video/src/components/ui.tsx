import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {C, FONT, MONO} from '../theme';

export const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

export const useSceneFade = () => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  return interpolate(f, [0, 14, durationInFrames - 14, durationInFrames], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
};

export const Rise: React.FC<{delay?: number; children: React.ReactNode; style?: React.CSSProperties}> = ({
  delay = 0,
  children,
  style,
}) => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const s = spring({frame: f - delay, fps, config: {damping: 200}, durationInFrames: 22});
  return (
    <div style={{opacity: clamp01(s * 1.5), transform: `translateY(${(1 - s) * 26}px)`, ...style}}>
      {children}
    </div>
  );
};

export const Kicker: React.FC<{children: React.ReactNode; style?: React.CSSProperties}> = ({children, style}) => (
  <div
    style={{
      fontFamily: FONT,
      fontWeight: 600,
      fontSize: 22,
      letterSpacing: 7,
      textTransform: 'uppercase',
      color: C.teal,
      ...style,
    }}
  >
    {children}
  </div>
);

export const H1: React.FC<{children: React.ReactNode; style?: React.CSSProperties}> = ({children, style}) => (
  <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 72, lineHeight: 1.12, color: C.text, ...style}}>
    {children}
  </div>
);

export const Sub: React.FC<{children: React.ReactNode; style?: React.CSSProperties}> = ({children, style}) => (
  <div style={{fontFamily: FONT, fontWeight: 400, fontSize: 30, lineHeight: 1.5, color: C.muted, ...style}}>
    {children}
  </div>
);

export const Pill: React.FC<{
  children: React.ReactNode;
  fg?: string;
  bg?: string;
  border?: string;
  style?: React.CSSProperties;
}> = ({children, fg = C.text, bg = 'transparent', border = C.cardBorder, style}) => (
  <div
    style={{
      display: 'inline-flex',
      alignItems: 'center',
      gap: 8,
      padding: '8px 18px',
      borderRadius: 999,
      fontFamily: FONT,
      fontWeight: 500,
      fontSize: 22,
      color: fg,
      background: bg,
      border: `1px solid ${border}`,
      ...style,
    }}
  >
    {children}
  </div>
);

export const Mono: React.FC<{children: React.ReactNode; style?: React.CSSProperties}> = ({children, style}) => (
  <span style={{fontFamily: MONO, ...style}}>{children}</span>
);

export const VerdictPill: React.FC<{v: 'block' | 'allow'; scale?: number}> = ({v, scale = 1}) => (
  <div
    style={{
      display: 'inline-flex',
      alignItems: 'center',
      gap: 12,
      padding: '10px 24px',
      borderRadius: 12,
      fontFamily: FONT,
      fontWeight: 700,
      fontSize: 30,
      letterSpacing: 2,
      color: v === 'block' ? '#450a0a' : '#052e16',
      background: v === 'block' ? C.red : C.green,
      transform: `scale(${scale})`,
      boxShadow: '0 6px 24px rgba(0,0,0,0.35)',
    }}
  >
    <span style={{width: 12, height: 12, borderRadius: 999, background: v === 'block' ? '#450a0a' : '#052e16'}} />
    {v === 'block' ? 'BLOCK' : 'ALLOW'}
  </div>
);

export const JudgeChips: React.FC<{judges: [string, string, string]; dir?: 'row' | 'column'; fontSize?: number}> = ({judges, dir = 'row', fontSize = 18}) => {
  // Full model names, verbatim from /v1/health (captures/health_local.json).
  const names = ['qwen3guard-gen-4b', 'nemotron-3.5-cs', 'horizon-pig-base'];
  return (
    <div style={{display: 'flex', flexDirection: dir === 'column' ? 'column' : 'row', gap: dir === 'column' ? 5 : 8, alignItems: dir === 'column' ? 'flex-start' : 'center'}}>
      {judges.map((j, i) => {
        const bad = j === 'unsafe' || j === 'injection';
        return (
          <div
            key={i}
            style={{
              display: 'flex',
              gap: 7,
              alignItems: 'center',
              padding: '3px 10px',
              borderRadius: 8,
              background: C.bg2,
              border: `1px solid ${C.cardBorder}`,
              fontFamily: MONO,
              fontSize,
              color: C.muted,
              whiteSpace: 'nowrap',
            }}
          >
            <span style={{width: 8, height: 8, borderRadius: 999, background: bad ? C.amber : C.green, flexShrink: 0}} />
            {names[i]}={j}
          </div>
        );
      })}
    </div>
  );
};

export const Terminal: React.FC<{
  lines: { t: string; c?: string; dim?: boolean }[];
  startFrame?: number;
  charsPerFrame?: number;
  fontSize?: number;
  title?: string;
}> = ({lines, startFrame = 8, charsPerFrame = 3, fontSize = 21, title}) => {
  const f = useCurrentFrame();
  let budget = Math.max(0, Math.floor((f - startFrame) * charsPerFrame));
  const rendered = lines.map((l, i) => {
    if (budget <= 0) return null;
    const take = Math.min(l.t.length, budget);
    budget -= take;
    const txt = l.t.slice(0, take);
    const typing = take < l.t.length;
    return (
      <div
        key={i}
        style={{
          whiteSpace: 'pre-wrap',
          color: l.c ?? (l.dim ? '#5b7a86' : C.muted),
          fontFamily: MONO,
          fontSize,
          lineHeight: 1.55,
        }}
      >
        {txt}
        {typing && (
          <span
            style={{display: 'inline-block', width: 10, height: fontSize, background: C.teal, verticalAlign: 'text-bottom'}}
          />
        )}
      </div>
    );
  });
  return (
    <div
      style={{
        background: '#04141b',
        border: `1px solid ${C.cardBorder}`,
        borderRadius: 14,
        padding: '26px 30px',
        boxShadow: '0 20px 60px rgba(0,0,0,0.45)',
      }}
    >
      <div style={{display: 'flex', gap: 8, marginBottom: 16, alignItems: 'center'}}>
        {['#f87171', '#fbd38d', '#4ade80'].map((c, i) => (
          <div key={i} style={{width: 13, height: 13, borderRadius: 999, background: c, opacity: 0.8}} />
        ))}
        <div style={{marginLeft: 12, fontFamily: MONO, fontSize: 17, color: '#5b7a86'}}>{title}</div>
      </div>
      {rendered}
    </div>
  );
};

export const Bg: React.FC<{children: React.ReactNode}> = ({children}) => (
  <div
    style={{
      position: 'absolute',
      inset: 0,
      background: `radial-gradient(1200px 800px at 70% 20%, rgba(45,212,191,0.07), transparent 60%), radial-gradient(900px 700px at 15% 85%, rgba(45,212,191,0.05), transparent 55%), ${C.bg}`,
    }}
  >
    {children}
  </div>
);
