import React from 'react';
import {interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {C, FONT, MONO} from '../theme';
import {Bg, Kicker, Mono, Pill, Rise, clamp01} from '../components/ui';
import {HEALTH, MODELS} from '../realdata';

// System topology — what runs where, with the live /v1/health panel.
const Box: React.FC<{
  x: number; y: number; w: number; h: number; title: string; sub?: string; lines?: string[];
  at: number; color?: string; titleSize?: number; children?: React.ReactNode;
}> = ({x, y, w, h, title, sub, lines, at, color = C.teal, titleSize = 23, children}) => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const lit = interpolate(f, [durationInFrames * at, durationInFrames * at + 14], [0, 1], {
    extrapolateLeft: 'clamp', extrapolateRight: 'clamp',
  });
  return (
    <div
      style={{
        position: 'absolute', left: x, top: y, width: w, height: h,
        borderRadius: 16, padding: '16px 18px',
        background: C.card,
        border: `2px solid ${lit > 0.5 ? color : C.cardBorder}`,
        boxShadow: lit > 0.5 ? `0 0 30px ${color}2e` : 'none',
        opacity: clamp01(lit * 1.6),
      }}
    >
      <div style={{fontFamily: FONT, fontWeight: 600, fontSize: titleSize, color: lit > 0.5 ? C.text : C.muted}}>{title}</div>
      {sub && <div style={{fontFamily: FONT, fontSize: 16, color: C.muted, marginTop: 4}}>{sub}</div>}
      {lines?.map((l, i) => (
        <div key={i} style={{fontFamily: MONO, fontSize: 15, color: '#5b7a86', marginTop: 4}}>{l}</div>
      ))}
      {children}
    </div>
  );
};

export const Arch: React.FC = () => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  // pulse travelling extension -> api -> worker -> models
  const pulse = interpolate(f, [durationInFrames * 0.1, durationInFrames * 0.75], [0, 1], {
    extrapolateLeft: 'clamp', extrapolateRight: 'clamp',
  });
  const px = 150 + pulse * 1240;

  return (
    <Bg>
      <div style={{position: 'absolute', inset: 0, padding: '84px 110px', display: 'flex', flexDirection: 'column'}}>
        <Rise>
          <Kicker>architecture · live on this machine</Kicker>
        </Rise>
        <Rise delay={8}>
          <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 58, color: C.text, marginTop: 10}}>
            the whole system — <span style={{color: C.teal}}>on our own AI servers</span>
          </div>
        </Rise>

        <div style={{position: 'relative', flex: 1, marginTop: 26}}>
          {/* connector line behind the boxes */}
          <div style={{position: 'absolute', left: 150, top: 136, width: 1290, height: 3, background: C.cardBorder}} />
          <div
            style={{
              position: 'absolute', left: px - 8, top: 129, width: 16, height: 16, borderRadius: 999,
              background: C.tealLight, boxShadow: '0 0 22px rgba(94,234,212,0.9)', opacity: clamp01(pulse * 8),
            }}
          />

          <Box x={90} y={54} w={340} h={165} at={0.102} title="browser extension" sub="checks before paint · text only" lines={['MV3 · no URL, no query string stored']} />
          <Box x={470} y={54} w={300} h={165} at={0.28} color={C.tealLight} title="Agent API" sub="FastAPI · :8200" lines={['rate limits · queues · cache']} />
          <Box x={810} y={40} w={330} h={195} at={0.451} color={C.tealLight} title="worker" sub="our AI server · GPU box" lines={['warms every model before hello', 'circuit breaker: sick model ->', 'new checks fail closed']} />

          {/* the four models */}
          <Box x={1180} y={4} w={360} h={70} at={0.569} titleSize={20} title={MODELS.judge1} lines={[]} />
          <Box x={1180} y={84} w={360} h={70} at={0.576} titleSize={20} title={MODELS.judge2} lines={[]} />
          <Box x={1180} y={164} w={360} h={70} at={0.622} titleSize={20} title={`${MODELS.guard} · injection`} lines={[]} />
          <Box x={1180} y={248} w={360} h={86} at={0.715} color={C.green} titleSize={20} title={MODELS.system2} sub="System 2 · understands context" lines={[]} />

          {/* live health panel */}
          <div
            style={{
              position: 'absolute', left: 110, top: 300, width: 780,
              background: '#04141b', border: `1px solid ${C.cardBorder}`, borderRadius: 14,
              padding: '22px 26px', opacity: clamp01(interpolate(f, [durationInFrames * 0.762, durationInFrames * 0.79], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}) * 1.5),
              transform: `translateY(${(1 - clamp01(interpolate(f, [durationInFrames * 0.762, durationInFrames * 0.79], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}))) * 24}px)`,
            }}
          >
            <div style={{fontFamily: MONO, fontSize: 17, color: '#5b7a86', marginBottom: 10}}>GET /v1/health — captured live while recording</div>
            <div style={{fontFamily: MONO, fontSize: 18, lineHeight: 1.65}}>
              <span style={{color: C.muted}}>{'{ '}</span>
              <span style={{color: C.tealLight}}>"status"</span><span style={{color: C.muted}}>: </span><span style={{color: C.green}}>"ok"</span><span style={{color: C.muted}}>, </span>
              <span style={{color: C.tealLight}}>"worker"</span><span style={{color: C.muted}}>: </span><span style={{color: C.green}}>"online"</span><span style={{color: C.muted}}>{', '}</span>
              <span style={{color: C.tealLight}}>"models"</span><span style={{color: C.muted}}>{': {'}</span><br />
              {Object.entries(HEALTH.models).map(([k, v], i, arr) => (
                <React.Fragment key={k}>
                  <span style={{color: C.muted}}>{'  '}</span>
                  <span style={{color: C.tealLight}}>"{k}"</span><span style={{color: C.muted}}>: </span>
                  <span style={{color: C.green}}>"{v}"</span>
                  {i < arr.length - 1 && <span style={{color: C.muted}}>,</span>}
                  <br />
                </React.Fragment>
              ))}
              <span style={{color: C.muted}}>{'} }'}</span>
            </div>
          </div>

          {/* right-side facts */}
          <div style={{position: 'absolute', right: 60, top: 360, width: 560, display: 'flex', flexDirection: 'column', gap: 14, alignItems: 'flex-end'}}>
            <Rise delay={Math.round(durationInFrames * 0.833)}>
              <Pill fg={C.tealLight} style={{fontSize: 21}}>verdict cache: repeat pages answer in ~5 ms</Pill>
            </Rise>
            <Rise delay={Math.round(durationInFrames * 0.9)}>
              <Pill fg={C.green} style={{fontSize: 21}}>zero third-party services in the path</Pill>
            </Rise>
          </div>
        </div>
      </div>
    </Bg>
  );
};
