import React from 'react';
import {interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {C, FONT} from '../theme';
import {Bg, Pill, Rise} from '../components/ui';

export const Outro: React.FC = () => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  // Fade to black at the very end.
  const fadeOut = interpolate(f, [durationInFrames - 34, durationInFrames - 4], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  return (
    <Bg>
      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          gap: 24,
        }}
      >
        <img
          src={staticFile('aegis.svg')}
          style={{width: 130, height: 130, filter: 'drop-shadow(0 0 36px rgba(45,212,191,0.35))'}}
        />
        <Rise delay={8}>
          <div style={{fontFamily: FONT, fontWeight: 700, fontSize: 88, color: C.text}}>
            AEGIS<span style={{color: C.teal}}>-</span>Browse
          </div>
        </Rise>
        <Rise delay={Math.round(0.5 * 30)}>
          <div style={{fontFamily: FONT, fontStyle: 'italic', fontWeight: 500, fontSize: 34, color: C.tealLight}}>
            protects without spying.
          </div>
        </Rise>
        <Rise delay={Math.round(1.1 * 30)} style={{display: 'flex', gap: 16, marginTop: 26}}>
          <Pill>aegis-dashboard-p8x5.onrender.com</Pill>
          <Pill>AOU Egypt AI Hackathon 2026 · Track 2</Pill>
          <Pill>UN SDG 3 · 4 · 16.2</Pill>
        </Rise>
        <Rise delay={Math.round(1.7 * 30)} style={{position: 'absolute', bottom: 64}}>
          <div style={{fontFamily: FONT, fontSize: 23, color: '#5b7a86'}}>
            Hany Hazem Elbegarmy · Maram Alayoubi · Mohamed Walid — PolyForm Noncommercial 1.0.0
          </div>
        </Rise>
      </div>
      <div style={{position: 'absolute', inset: 0, background: '#000', opacity: fadeOut, pointerEvents: 'none'}} />
    </Bg>
  );
};
