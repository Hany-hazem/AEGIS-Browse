import React from 'react';
import {interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {C, FONT, MONO} from '../theme';
import {Bg, Kicker, Mono, Rise, Sub, clamp01} from '../components/ui';
import {MODELS} from '../realdata';

type NodeDef = {x: number; w: number; title: string; sub: string; at: number; color: string};

export const How: React.FC = () => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const T = durationInFrames;
  const frac = (x: number) => interpolate(f, [T * x, T * x + 18], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});

  // Pipeline geometry (1920 wide, content area 120..1800)
  const nodes: NodeDef[] = [
    {x: 120, w: 250, title: 'page load', sub: 'title + text only', at: 0.02, color: C.muted},
    {x: 450, w: 280, title: 'Sentinel rules', sub: 'instant, deterministic', at: 0.16, color: C.teal},
    {x: 810, w: 300, title: 'two safety judges', sub: 'parallel, fast', at: 0.34, color: C.teal},
    {x: 1190, w: 320, title: 'System 2 LLM', sub: 'understands context', at: 0.54, color: C.tealLight},
    {x: 1590, w: 210, title: 'verdict', sub: 'before paint', at: 0.74, color: C.green},
  ];

  // A single pulse travelling the pipeline.
  const pulseX = interpolate(f, [T * 0.1, T * 0.86], [120, 1800], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});

  return (
    <Bg>
      <div style={{position: 'absolute', inset: 0, padding: '100px 120px'}}>
        <Rise>
          <Kicker>how a page gets checked</Kicker>
        </Rise>
        <Rise delay={10}>
          <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 64, color: C.text, marginTop: 12}}>
            every unknown page is checked <span style={{color: C.teal}}>before it opens</span>
          </div>
        </Rise>

        {/* pipeline */}
        <div style={{position: 'absolute', left: 0, top: 380, width: 1920, height: 300}}>
          {/* connector line */}
          <div style={{position: 'absolute', left: 120, right: 120, top: 96, height: 3, background: C.cardBorder}} />
          {/* travelling pulse */}
          <div
            style={{
              position: 'absolute',
              left: pulseX - 9,
              top: 88,
              width: 18,
              height: 18,
              borderRadius: 999,
              background: C.tealLight,
              boxShadow: '0 0 24px rgba(94,234,212,0.9)',
              opacity: frac(0.08),
            }}
          />
          {nodes.map((n, i) => {
            const lit = frac(n.at);
            return (
              <div key={i} style={{position: 'absolute', left: n.x, top: 0, width: n.w}}>
                <div
                  style={{
                    borderRadius: 16,
                    padding: '22px 20px',
                    background: C.card,
                    border: `2px solid ${lit > 0.5 ? n.color : C.cardBorder}`,
                    boxShadow: lit > 0.5 ? `0 0 34px ${n.color}33` : 'none',
                    minHeight: 150,
                  }}
                >
                  <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 27, color: lit > 0.5 ? C.text : C.muted}}>
                    {n.title}
                  </div>
                  <div style={{fontFamily: FONT, fontSize: 20, color: C.muted, marginTop: 8}}>{n.sub}</div>
                </div>
                {/* judge node gets its two sub-models listed */}
                {i === 2 && (
                  <div style={{marginTop: 14, display: 'flex', flexDirection: 'column', gap: 8}}>
                    <div style={{fontFamily: MONO, fontSize: 19, color: C.muted, opacity: frac(0.38)}}>
                      {MODELS.judge1}
                    </div>
                    <div style={{fontFamily: MONO, fontSize: 19, color: C.muted, opacity: frac(0.42)}}>
                      {MODELS.judge2}
                    </div>
                  </div>
                )}
                {i === 3 && (
                  <div style={{marginTop: 14, fontFamily: MONO, fontSize: 19, color: C.tealLight, opacity: frac(0.58)}}>
                    {MODELS.system2}
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* footer facts */}
        <div style={{position: 'absolute', left: 120, right: 120, bottom: 90, display: 'flex', gap: 18, alignItems: 'center'}}>
          <Rise delay={Math.round(2.0 * 30)}>
            <Sub style={{fontSize: 26}}>
              All of it running on <span style={{color: C.tealLight, fontWeight: 600}}>the family&apos;s own AI PC</span> —
              no cloud required, no browsing data leaves home.
            </Sub>
          </Rise>
        </div>
        <div style={{position: 'absolute', right: 120, bottom: 90}}>
          <Mono style={{fontSize: 18, color: '#5b7a86', opacity: frac(0.8)}}>
            injection guard: {MODELS.guard}
          </Mono>
        </div>
      </div>
    </Bg>
  );
};
