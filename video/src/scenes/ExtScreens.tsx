import React from 'react';
import {AbsoluteFill, OffthreadVideo, Sequence, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {C} from '../theme';
import {Pill, Rise} from '../components/ui';

// The teen-facing side: the extension's real screens, recorded standalone from the repo's own UI.
// Shot boundaries are narration-synced to s15_ext mentions (ratios -> seconds at 24.11s scene).
const SHOTS = [
  {src: 'clips/ext_blocked_scam.mp4', cap: 'a scam page → a calm care screen, not a scary error', secs: 7.19},
  {src: 'clips/ext_values.mp4', cap: 'a values-blocked page → something better: the Egyptian Knowledge Bank, free', secs: 5.4},
  {src: 'clips/ext_help.mp4', cap: 'self-harm content → real helplines, one tap, free and confidential', secs: 5.43},
  {src: 'clips/ext_cantcheck.mp4', cap: 'checker down → an honest "can\'t check right now" screen', secs: 3.23},
  {src: 'clips/ext_ratelimit.mp4', cap: 'too many new pages → a gentle pause that retries itself', secs: null}, // remainder
];

const Shot: React.FC<{src: string; cap: string}> = ({src, cap}) => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const scale = 1 + 0.03 * (f / Math.max(1, durationInFrames));
  const op = interpolate(f, [0, 10, durationInFrames - 10, durationInFrames], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp', extrapolateRight: 'clamp',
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

export const ExtScreens: React.FC = () => {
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
