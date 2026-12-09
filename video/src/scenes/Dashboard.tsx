import React from 'react';
import {AbsoluteFill, OffthreadVideo, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {C} from '../theme';
import {Pill, Rise} from '../components/ui';

const SHOTS = [
  {src: 'clips/dash_home.mp4', cap: 'the parent dashboard — calm by design · real data from the demo run', secs: 3.8},
  {src: 'clips/dash_stats.mp4', cap: 'stats: aggregate counts per category — never raw pages', secs: 3.8},
  {src: 'clips/dash_ledger.mp4', cap: 'the shared ledger — the teen sees the same entries, word for word', secs: 3.8},
  {src: 'clips/dash_alerts.mp4', cap: 'alerts + break-glass evidence, sealed in the vault', secs: 6.0},
  {src: 'clips/dash_ar.mp4', cap: 'full RTL — the whole dashboard in Egyptian Arabic', secs: null}, // remainder
];

const Shot: React.FC<{src: string; cap: string}> = ({src, cap}) => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const scale = 1 + 0.045 * (f / Math.max(1, durationInFrames));
  const op = interpolate(f, [0, 10, durationInFrames - 10, durationInFrames], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  return (
    <AbsoluteFill style={{opacity: op, background: '#000'}}>
      <OffthreadVideo
        src={staticFile(src)}
        muted
        style={{width: '100%', height: '100%', objectFit: 'contain', transform: `scale(${scale})`}}
      />
      <div style={{position: 'absolute', left: 44, bottom: 38}}>
        <Rise delay={8}>
          <Pill fg={C.text} bg="rgba(4,20,27,0.88)" border={C.cardBorder} style={{fontSize: 23}}>
            {cap}
          </Pill>
        </Rise>
      </div>
    </AbsoluteFill>
  );
};

export const Dashboard: React.FC = () => {
  const {fps, durationInFrames} = useVideoConfig();
  const fixed = SHOTS.filter((s) => s.secs !== null).reduce((a, s) => a + (s.secs as number), 0);
  const lastSecs = Math.max(1, durationInFrames / fps - fixed);
  let t = 0;
  return (
    <AbsoluteFill style={{background: C.bg}}>
      {SHOTS.map((s, i) => {
        const secs = s.secs === null ? lastSecs : (s.secs as number);
        const from = Math.round(t * fps);
        const dur = i === SHOTS.length - 1 ? durationInFrames - from : Math.round(secs * fps);
        t += secs;
        return (
          <Sequence key={s.src} from={from} durationInFrames={dur}>
            <Shot src={s.src} cap={s.cap} />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};

import {Sequence} from 'remotion';
