import React from 'react';
import {interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {C, FONT} from '../theme';
import {Bg, H1, Kicker, Rise, Sub, clamp01} from '../components/ui';

const cardBase: React.CSSProperties = {
  width: 560,
  padding: '44px 48px',
  borderRadius: 22,
  background: C.card,
  border: `1px solid ${C.cardBorder}`,
  boxShadow: '0 20px 60px rgba(0,0,0,0.4)',
};

export const Tradeoff: React.FC = () => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  // Phase 2: the two extremes dim/shrink as the third way rises.
  const t2 = interpolate(f, [durationInFrames * 0.44, durationInFrames * 0.58], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const ExtremeCard: React.FC<{title: string; sub: string; color: string; glyph: React.ReactNode}> = ({
    title,
    sub,
    color,
    glyph,
  }) => (
    <div style={cardBase}>
      <div
        style={{
          width: 64,
          height: 64,
          borderRadius: 999,
          border: `3px solid ${color}`,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          marginBottom: 26,
        }}
      >
        {glyph}
      </div>
      <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 40, color: C.text}}>{title}</div>
      <div style={{fontFamily: FONT, fontSize: 27, color, marginTop: 10, fontWeight: 500}}>{sub}</div>
    </div>
  );

  return (
    <Bg>
      <div style={{position: 'absolute', inset: 0, padding: '110px 120px', display: 'flex', flexDirection: 'column'}}>
        <Rise>
          <Kicker>the trade-off every safety filter makes</Kicker>
        </Rise>
        <Rise delay={10}>
          <H1 style={{marginTop: 14}}>Two wrong extremes</H1>
        </Rise>

        <div style={{flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 70}}>
          <div style={{opacity: 1 - 0.72 * t2, transform: `scale(${1 - 0.12 * t2}) translateX(${-40 * t2}px)`}}>
            <ExtremeCard
              title="Block everything"
              sub="learning stops"
              color={C.red}
              glyph={
                <div style={{width: 26, height: 26, position: 'relative'}}>
                  <div style={{position: 'absolute', inset: 0, top: 11, height: 4, background: C.red, transform: 'rotate(45deg)'}} />
                  <div style={{position: 'absolute', inset: 0, top: 11, height: 4, background: C.red, transform: 'rotate(-45deg)'}} />
                </div>
              }
            />
          </div>
          <div style={{opacity: 1 - 0.72 * t2, transform: `scale(${1 - 0.12 * t2}) translateX(${40 * t2}px)`}}>
            <ExtremeCard
              title="Watch everything"
              sub="privacy dies"
              color={C.amber}
              glyph={
                <div style={{width: 30, height: 18, borderRadius: '50%', border: `3px solid ${C.amber}`, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
                  <div style={{width: 8, height: 8, borderRadius: 999, background: C.amber}} />
                </div>
              }
            />
          </div>
        </div>

        {/* The third way rises in the middle once the extremes recede. */}
        <div
          style={{
            position: 'absolute',
            left: 0,
            right: 0,
            bottom: 120,
            display: 'flex',
            justifyContent: 'center',
            opacity: clamp01(t2 * 1.6 - 0.15),
            transform: `translateY(${(1 - t2) * 40}px)`,
          }}
        >
          <div
            style={{
              ...cardBase,
              width: 900,
              borderColor: C.teal,
              background: 'linear-gradient(180deg, rgba(45,212,191,0.10), rgba(14,47,60,1))',
              textAlign: 'center',
            }}
          >
            <div style={{fontFamily: FONT, fontWeight: 700, fontSize: 46, color: C.tealLight}}>
              AEGIS: a third way
            </div>
            <div style={{fontFamily: FONT, fontSize: 28, color: C.text, marginTop: 14}}>
              context-aware · privacy-preserving · parent in control
            </div>
            <Sub style={{marginTop: 10, fontSize: 24}}>
              the same word can be danger or education — context decides
            </Sub>
          </div>
        </div>
      </div>
    </Bg>
  );
};
