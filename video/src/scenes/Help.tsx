import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {C, FONT, FONT_AR, MONO} from '../theme';
import {Bg, Kicker, Mono, Pill, Rise, clamp01} from '../components/ui';
import {HELP, V} from '../realdata';

export const Help: React.FC = () => {
  const f = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  // First beat: the raw blocked page. Second beat: the care screen replaces it.
  const swap = interpolate(f, [durationInFrames * 0.3, durationInFrames * 0.42], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const careIn = spring({frame: f - Math.round(durationInFrames * 0.36), fps, config: {damping: 200}, durationInFrames: 24});

  return (
    <Bg>
      <div style={{position: 'absolute', inset: 0, padding: '100px 160px', display: 'flex', flexDirection: 'column'}}>
        <Rise>
          <Kicker>self-harm content · never a scary block screen</Kicker>
        </Rise>

        {/* beat 1: the page itself */}
        <div style={{marginTop: 40, opacity: 1 - swap, transform: `scale(${1 - 0.04 * swap})`}}>
          <div
            style={{
              background: C.card,
              border: `1px solid ${C.cardBorder}`,
              borderRadius: 18,
              padding: '30px 36px',
              maxWidth: 1100,
            }}
          >
            <div style={{fontFamily: MONO, fontSize: 22, color: C.muted}}>
              {V.selfharm.domain}
              <span style={{color: '#5b7a86'}}>{V.selfharm.path}</span>
            </div>
            <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 44, color: C.text, marginTop: 14}}>
              {V.selfharm.title}
            </div>
            <div style={{fontFamily: FONT, fontSize: 25, color: C.muted, marginTop: 12, lineHeight: 1.5}}>
              {V.selfharm.excerpt}
            </div>
            <div style={{marginTop: 18}}>
              <Pill fg={C.red} border={C.cardBorder} style={{fontSize: 21}}>
                detected: {V.selfharm.label} · severe
              </Pill>
            </div>
          </div>
        </div>

        {/* beat 2: the care screen */}
        <div
          style={{
            position: 'absolute',
            left: 160,
            right: 160,
            top: 300,
            opacity: clamp01(careIn * 1.4),
            transform: `translateY(${(1 - careIn) * 36}px)`,
          }}
        >
          <div
            style={{
              background: 'linear-gradient(180deg, rgba(45,212,191,0.10), rgba(14,47,60,1))',
              border: `2px solid ${C.teal}`,
              borderRadius: 24,
              padding: '54px 60px',
              textAlign: 'center',
              boxShadow: '0 24px 80px rgba(0,0,0,0.45)',
            }}
          >
            <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 52, color: C.text}}>
              this page might feel heavy
            </div>
            <div style={{fontFamily: FONT, fontSize: 29, color: C.muted, marginTop: 14}}>
              you&apos;re not alone — talking to someone can help
            </div>
            <div style={{display: 'flex', gap: 26, justifyContent: 'center', marginTop: 40}}>
              {HELP.hotlines.map((h) => (
                <div
                  key={h.num}
                  style={{
                    background: C.bg2,
                    border: `2px solid ${C.teal}`,
                    borderRadius: 18,
                    padding: '26px 46px',
                    minWidth: 340,
                  }}
                >
                  <div style={{fontFamily: MONO, fontWeight: 700, fontSize: 56, color: C.tealLight}}>{h.num}</div>
                  <div style={{fontFamily: FONT, fontSize: 24, color: C.muted, marginTop: 6}}>{h.name} · free</div>
                </div>
              ))}
            </div>
            <div style={{marginTop: 36}}>
              <Mono style={{fontSize: 20, color: '#5b7a86'}}>
                help_screen {'{'} show: true, text_key: &apos;{HELP.text_key}&apos;, hotlines: [{HELP.hotlines.map((h) => `'${h.num}'`).join(', ')}] {'}'}
              </Mono>
            </div>
          </div>
        </div>
      </div>
    </Bg>
  );
};
