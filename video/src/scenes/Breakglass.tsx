import React from 'react';
import {interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {C, FONT, MONO} from '../theme';
import {Bg, H1, Kicker, Mono, Pill, Rise, clamp01} from '../components/ui';
import {BREAKGLASS} from '../realdata';

const Step: React.FC<{i: number; title: string; sub: string; at: number; children?: React.ReactNode}> = ({
  i,
  title,
  sub,
  at,
  children,
}) => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const lit = interpolate(f, [durationInFrames * at, durationInFrames * at + 16], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  return (
    <div
      style={{
        width: 520,
        borderRadius: 16,
        padding: '22px 26px',
        background: C.card,
        border: `2px solid ${lit > 0.5 ? C.teal : C.cardBorder}`,
        boxShadow: lit > 0.5 ? '0 0 30px rgba(45,212,191,0.16)' : 'none',
        minHeight: 150,
      }}
    >
      <div style={{display: 'flex', alignItems: 'center', gap: 14}}>
        <div
          style={{
            width: 40,
            height: 40,
            borderRadius: 999,
            background: lit > 0.5 ? C.teal : C.bg2,
            color: lit > 0.5 ? '#04141b' : C.muted,
            fontFamily: FONT,
            fontWeight: 700,
            fontSize: 22,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          {i + 1}
        </div>
        <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 27, color: lit > 0.5 ? C.text : C.muted}}>{title}</div>
      </div>
      <div style={{fontFamily: FONT, fontSize: 21, color: C.muted, marginTop: 10, lineHeight: 1.4}}>{sub}</div>
      {children && <div style={{marginTop: 12}}>{children}</div>}
    </div>
  );
};

export const Breakglass: React.FC = () => {
  const {durationInFrames} = useVideoConfig();
  return (
    <Bg>
      <div style={{position: 'absolute', inset: 0, padding: '88px 120px', display: 'flex', flexDirection: 'column'}}>
        <Rise>
          <Kicker>severe pages · the parent decides</Kicker>
        </Rise>
        <Rise delay={8}>
          <H1 style={{marginTop: 10, fontSize: 62}}>
            break-glass: <span style={{color: C.teal}}>released, logged, audited</span>
          </H1>
        </Rise>

        <div style={{flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: 30}}>
          <div style={{display: 'flex', gap: 26, justifyContent: 'center'}}>
            <Step i={0} title="teen retries + card entry" sub="the scam page again, and card details typed into it" at={0.08} />
            <Step i={1} title="escalation fires" sub="repeat visit plus payment data crosses the line" at={0.24}>
              <Mono style={{fontSize: 19, color: C.tealLight}}>fired={String(BREAKGLASS.fired)}</Mono>
            </Step>
            <Step i={2} title="parent alert" sub="the parent's dashboard lights up with context" at={0.4} />
          </div>
          <div style={{display: 'flex', gap: 26, justifyContent: 'center'}}>
            <Step i={3} title="vault: text sealed" sub="the exact page text, encrypted at rest" at={0.56}>
              <div style={{display: 'flex', gap: 10}}>
                <Pill style={{fontSize: 19, padding: '4px 12px'}}>vault {BREAKGLASS.vault}</Pill>
                <Pill style={{fontSize: 19, padding: '4px 12px'}}>evidence {BREAKGLASS.evidence}</Pill>
              </div>
            </Step>
            <Step i={4} title="release = consent" sub="exact text released only to a logged, audited emergency" at={0.72} />
            <Step i={5} title="teen sees it too" sub="the very same entry appears in the shared ledger" at={0.86}>
              <Mono style={{fontSize: 19, color: C.tealLight}}>ledger {JSON.stringify(BREAKGLASS.ledger)}</Mono>
            </Step>
          </div>
        </div>

        <div style={{display: 'flex', gap: 16, justifyContent: 'center', paddingBottom: 10}}>
          <Rise delay={Math.round(0.9 * durationInFrames)}>
            <Pill fg={C.tealLight} border={C.cardBorder} style={{fontSize: 21}}>
              care screen: <Mono>{BREAKGLASS.care}</Mono> — no shame, no scary block
            </Pill>
          </Rise>
        </div>
      </div>
    </Bg>
  );
};
