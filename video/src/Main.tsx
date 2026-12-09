import React from 'react';
import {AbsoluteFill, Audio, Sequence, interpolate, staticFile, useCurrentFrame} from 'remotion';
import {C, FONT, fontCss} from './theme';
import {NARRATION_WINDOWS, SCENES, TOTAL_FRAMES} from './timings';
import {Intro} from './scenes/Intro';
import {Tradeoff} from './scenes/Tradeoff';
import {How} from './scenes/How';
import {Examples} from './scenes/Examples';
import {Breakglass} from './scenes/Breakglass';
import {Help} from './scenes/Help';
import {Proof} from './scenes/Proof';
import {Dashboard} from './scenes/Dashboard';
import {Privacy} from './scenes/Privacy';
import {Outro} from './scenes/Outro';

const SCENE_MAP: Record<string, React.FC> = {
  intro: Intro,
  tradeoff: Tradeoff,
  how: How,
  examples: Examples,
  breakglass: Breakglass,
  help: Help,
  proof: Proof,
  dashboard: Dashboard,
  privacy: Privacy,
  outro: Outro,
};

export const Main: React.FC = () => {
  const frame = useCurrentFrame();
  // Duck the music bed under each narration window.
  const keys: number[] = [];
  const vals: number[] = [];
  for (const w of NARRATION_WINDOWS) {
    keys.push(w.from - 10, w.from, w.to, w.to + 10);
    vals.push(0.55, 0.17, 0.17, 0.55);
  }
  const musicVol =
    interpolate(frame, keys, vals, {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}) *
    // gentle fade-in at the start, fade-out under the outro's fade-to-black
    interpolate(frame, [0, 15, TOTAL_FRAMES - 50, TOTAL_FRAMES - 5], [0, 1, 1, 0], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    });
  return (
    <AbsoluteFill style={{background: C.bg, fontFamily: FONT}}>
      <style>{fontCss}</style>
      <Audio src={staticFile('music.wav')} volume={musicVol} />
      {SCENES.map((s) => (
        <Sequence key={s.id} from={s.from} durationInFrames={s.dur} name={s.id}>
          {React.createElement(SCENE_MAP[s.id])}
        </Sequence>
      ))}
      {SCENES.map((s) => (
        <Sequence key={`v-${s.id}`} from={s.voiceFrom} name={`voice-${s.id}`}>
          <Audio src={staticFile(`voice/${s.voice}.wav`)} />
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};
