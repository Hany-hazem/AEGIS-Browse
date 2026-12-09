import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {C, FONT} from '../theme';
import {Bg, Kicker, Pill, Rise, Terminal, clamp01} from '../components/ui';
import {DEMO_LINES, FAKE_SUMMARY} from '../realdata';

export const Proof: React.FC = () => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  // The "7/7 passed" stamp lands after typing finishes.
  const stampIn = clamp01((f - durationInFrames * 0.78) / 14);
  return (
    <Bg>
      <div style={{position: 'absolute', inset: 0, padding: '76px 110px', display: 'flex', flexDirection: 'column'}}>
        <div style={{display: 'flex', alignItems: 'baseline', gap: 30}}>
          <Rise>
            <Kicker>not a mock-up</Kicker>
          </Rise>
          <Rise delay={8}>
            <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 44, color: C.text}}>
              the demo suite, running against the live API
            </div>
          </Rise>
        </div>

        <div style={{flex: 1, marginTop: 30, position: 'relative'}}>
          <Terminal
            lines={DEMO_LINES}
            startFrame={12}
            charsPerFrame={4.6}
            fontSize={21.5}
            title="$ python -m mocks.demo — captured from a real run"
          />
          <div
            style={{
              position: 'absolute',
              right: 40,
              bottom: 34,
              opacity: stampIn,
              transform: `scale(${0.8 + 0.2 * stampIn}) rotate(-4deg)`,
              background: C.green,
              color: '#052e16',
              fontFamily: FONT,
              fontWeight: 700,
              fontSize: 40,
              padding: '14px 34px',
              borderRadius: 14,
              boxShadow: '0 12px 40px rgba(0,0,0,0.45)',
            }}
          >
            7/7 PASSED
          </div>
        </div>

        <div style={{display: 'flex', gap: 16, marginTop: 26, justifyContent: 'center'}}>
          {FAKE_SUMMARY.map((s, i) => (
            <Rise key={i} delay={Math.round(durationInFrames * 0.8) + i * 8}>
              <Pill fg={C.tealLight} border={C.cardBorder} style={{fontSize: 21}}>
                {s}
              </Pill>
            </Rise>
          ))}
        </div>
      </div>
    </Bg>
  );
};
