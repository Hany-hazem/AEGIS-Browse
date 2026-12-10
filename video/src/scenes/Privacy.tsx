import React from 'react';
import {interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {C, FONT} from '../theme';
import {Bg, H1, Kicker, Rise, Sub, clamp01} from '../components/ui';

const NoCard: React.FC<{title: string; sub: string; at: number}> = ({title, sub, at}) => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const lit = interpolate(f, [durationInFrames * at, durationInFrames * at + 16], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  return (
    <div
      style={{
        width: 480,
        borderRadius: 18,
        padding: '30px 34px',
        background: C.card,
        border: `2px solid ${lit > 0.5 ? C.red : C.cardBorder}`,
        minHeight: 190,
      }}
    >
      <div style={{display: 'flex', alignItems: 'center', gap: 16}}>
        <div
          style={{
            width: 46,
            height: 46,
            borderRadius: 999,
            border: `3px solid ${lit > 0.5 ? C.red : C.muted}`,
            position: 'relative',
            flexShrink: 0,
          }}
        >
          <div
            style={{
              position: 'absolute',
              left: 6,
              right: 6,
              top: 18,
              height: 4,
              background: lit > 0.5 ? C.red : C.muted,
              transform: 'rotate(-45deg)',
              borderRadius: 2,
            }}
          />
        </div>
        <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 31, color: lit > 0.5 ? C.text : C.muted}}>
          {title}
        </div>
      </div>
      <div style={{fontFamily: FONT, fontSize: 22, color: C.muted, marginTop: 14, lineHeight: 1.45}}>{sub}</div>
    </div>
  );
};

export const Privacy: React.FC = () => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const keepIn = interpolate(f, [durationInFrames * 0.458, durationInFrames * 0.55], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  return (
    <Bg>
      <div style={{position: 'absolute', inset: 0, padding: '92px 120px', display: 'flex', flexDirection: 'column'}}>
        <Rise>
          <Kicker>privacy is the architecture</Kicker>
        </Rise>
        <Rise delay={8}>
          <H1 style={{marginTop: 12, fontSize: 64}}>what never leaves the device</H1>
        </Rise>

        {/* cards + keep panel are centered in the space below the header (no dead band at the bottom) */}
        <div style={{flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center'}}>
        <div style={{display: 'flex', gap: 28, justifyContent: 'center'}}>
          <NoCard title="no browsing history" sub="no URLs, no timeline of where the teen went" at={0.18} />
          <NoCard title="no raw pages or query strings" sub="only the title and visible text are classified" at={0.299} />
          <NoCard title="no chat logs" sub="conversations stay on the device" at={0.379} />
        </div>

        <div
          style={{
            marginTop: 46,
            opacity: clamp01(keepIn * 1.4),
            transform: `translateY(${(1 - keepIn) * 30}px)`,
            background: 'linear-gradient(180deg, rgba(74,222,128,0.09), rgba(14,47,60,1))',
            border: `2px solid ${C.green}`,
            borderRadius: 20,
            padding: '34px 44px',
            maxWidth: 1420,
            alignSelf: 'center',
          }}
        >
          <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 33, color: C.green}}>
            what the server keeps instead
          </div>
          <Sub style={{marginTop: 12, fontSize: 25}}>
            aggregate labels and counts per day — categories, severities, escalation flags. Plus the ledger entries both
            sides wrote, and break-glass releases: the one logged exception, consented and audited.
          </Sub>
        </div>
        </div>

        <div style={{marginTop: 'auto', textAlign: 'center', paddingBottom: 14}}>
          <Rise delay={Math.round(durationInFrames * 0.8)}>
            <Sub style={{fontSize: 22, color: '#5b7a86'}}>
              see contracts/ and the README — the data contract is the product
            </Sub>
          </Rise>
        </div>
      </div>
    </Bg>
  );
};
