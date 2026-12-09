import React from 'react';
import {staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {C, FONT} from '../theme';
import {Bg, Pill, Rise, Sub} from '../components/ui';

export const Intro: React.FC = () => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const pulse = 1 + 0.03 * Math.sin((f / fps) * 2.2);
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
          gap: 26,
        }}
      >
        <img
          src={staticFile('aegis.svg')}
          style={{
            width: 150,
            height: 150,
            transform: `scale(${pulse})`,
            filter: 'drop-shadow(0 0 40px rgba(45,212,191,0.35))',
          }}
        />
        <Rise delay={Math.round(0.3 * fps)}>
          <div style={{fontFamily: FONT, fontWeight: 700, fontSize: 104, letterSpacing: 2, color: C.text}}>
            AEGIS<span style={{color: C.teal}}>-</span>Browse
          </div>
        </Rise>
        <Rise delay={Math.round(0.9 * fps)}>
          <Sub style={{textAlign: 'center', fontSize: 34}}>A safety browser for Egyptian children &amp; teens</Sub>
        </Rise>
        <Rise delay={Math.round(1.5 * fps)}>
          <div style={{fontFamily: FONT, fontStyle: 'italic', fontWeight: 500, fontSize: 30, color: C.tealLight}}>
            protects without spying
          </div>
        </Rise>
        <Rise
          delay={Math.round(2.2 * fps)}
          style={{position: 'absolute', bottom: 70, display: 'flex', gap: 16}}
        >
          <Pill>AOU Egypt AI Hackathon 2026 · Track 2</Pill>
          <Pill>UN SDG 3 · 4 · 16.2</Pill>
          <Pill>Firefox · runs on a home AI PC</Pill>
        </Rise>
      </div>
    </Bg>
  );
};
