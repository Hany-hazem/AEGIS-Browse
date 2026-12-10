import React from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {FONT} from '../theme';
import {CAPTIONS} from '../captions';

// Burned-in narration subtitles. Cues are whisper-aligned to the voice track
// (scripts/make_captions.py -> src/captions.ts), so text appears exactly when
// spoken. Hard cuts between cues: standard subtitle practice, no fade lag.
// The opaque bar intentionally layers over scenes' faint footer meta lines
// while a cue is on screen (they reappear between cues).
export const Captions: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const t = frame / fps;
  const cue = CAPTIONS.find((c) => t >= c.start && t < c.end);
  if (!cue) return null;
  return (
    <AbsoluteFill style={{justifyContent: 'flex-end', alignItems: 'center', pointerEvents: 'none'}}>
      <div
        style={{
          marginBottom: 20,
          maxWidth: 1600,
          background: 'rgba(3,15,21,0.86)',
          border: '1px solid rgba(94,234,212,0.22)',
          borderRadius: 12,
          padding: '12px 26px',
          fontFamily: FONT,
          fontSize: 29,
          fontWeight: 500,
          color: '#eaf6f6',
          lineHeight: 1.3,
          textAlign: 'center',
          textShadow: '0 2px 6px rgba(0,0,0,0.6)',
        }}
      >
        {cue.text}
      </div>
    </AbsoluteFill>
  );
};
