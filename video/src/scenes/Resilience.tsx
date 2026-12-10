import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {C, FONT} from '../theme';
import {Bg, clamp01, H1, Kicker, Rise, Terminal} from '../components/ui';
import {RESILIENCE} from '../realdata';

// The fail-closed proof — three real probes around a worker stop (captures/failclosed_run.txt).
const LINES = [
  { t: '$ # brand-new page: random domain, never seen, no cache, no rules match', dim: true },
  { t: RESILIENCE.up, c: '#4ade80' },
  { t: '', dim: true },
  { t: '$ # ... the AI server goes down (worker stopped)', dim: true },
  { t: RESILIENCE.down, c: '#f87171' },
  { t: RESILIENCE.down_help, c: '#f87171' },
  { t: '', dim: true },
  { t: '$ # ... the worker comes back', dim: true },
  { t: RESILIENCE.back, c: '#4ade80' },
];

export const Resilience: React.FC = () => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const stampIn = clamp01((f - durationInFrames * 0.435) / 14);
  return (
    <Bg>
      <div style={{position: 'absolute', inset: 0, padding: '76px 110px', display: 'flex', flexDirection: 'column'}}>
        <div style={{display: 'flex', alignItems: 'baseline', gap: 30}}>
          <Rise>
            <Kicker>resilience · tested live</Kicker>
          </Rise>
          <Rise delay={8}>
            <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 44, color: C.text}}>
              what happens when the safety system itself dies?
            </div>
          </Rise>
        </div>

        <div style={{flex: 1, marginTop: 30, position: 'relative'}}>
          <Terminal lines={LINES} startFrame={12}  charsPerFrame={0.84} fontSize={21.5}
            title="fc_probe.py — captured from the live API while recording" />
          <div
            style={{
              position: 'absolute', right: 40, bottom: 34,
              opacity: stampIn, transform: `scale(${0.8 + 0.2 * stampIn}) rotate(-4deg)`,
              background: C.red, color: '#450a0a',
              fontFamily: FONT, fontWeight: 700, fontSize: 38,
              padding: '14px 34px', borderRadius: 14,
              boxShadow: '0 12px 40px rgba(0,0,0,0.45)',
            }}
          >
            FAILS CLOSED — NOT OPEN
          </div>
        </div>

        <div style={{display: 'flex', gap: 16, marginTop: 26, justifyContent: 'center'}}>
          <Rise delay={Math.round(durationInFrames * 0.731)}>
            <div style={{fontFamily: FONT, fontSize: 23, color: C.muted, textAlign: 'center'}}>
              the page stays shut · an honest screen says the checker is unavailable · study sites keep working
            </div>
          </Rise>
        </div>
      </div>
    </Bg>
  );
};
