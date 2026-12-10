import React from 'react';
import {AbsoluteFill, Audio, Sequence, interpolate, staticFile, useCurrentFrame} from 'remotion';
import {C, FONT, fontCss} from './theme';
import {NARRATION_WINDOWS, SCENES, TOTAL_FRAMES} from './timings';
import {Intro} from './scenes/Intro';
import {Tradeoff} from './scenes/Tradeoff';
import {How} from './scenes/How';
import {Arch} from './scenes/Arch';
import {Examples} from './scenes/Examples';
import {MoreVerdicts} from './scenes/MoreVerdicts';
import {Breakglass} from './scenes/Breakglass';
import {Vault} from './scenes/Vault';
import {Help} from './scenes/Help';
import {ExtScreens} from './scenes/ExtScreens';
import {Resilience} from './scenes/Resilience';
import {Proof} from './scenes/Proof';
import {Dashboard} from './scenes/Dashboard';
import {Settings} from './scenes/Settings';
import {Privacy} from './scenes/Privacy';
import {Recap} from './scenes/Recap';
import {Outro} from './scenes/Outro';
import {Captions} from './components/Captions';

const SCENE_MAP: Record<string, React.FC> = {
  intro: Intro,
  tradeoff: Tradeoff,
  how: How,
  arch: Arch,
  examples: Examples,
  moreverdicts: MoreVerdicts,
  breakglass: Breakglass,
  vault: Vault,
  help: Help,
  ext: ExtScreens,
  resilience: Resilience,
  proof: Proof,
  dashboard: Dashboard,
  settings: Settings,
  privacy: Privacy,
  recap: Recap,
  outro: Outro,
};

export const Main: React.FC = () => {
  const frame = useCurrentFrame();
  // Duck the music bed under each narration window. Keys must be strictly
  // increasing, so drop any point that collides with the previous one (happens
  // when two windows are closer than the duck margin — e.g. tight scene tails).
  const keys: number[] = [];
  const vals: number[] = [];
  const push = (k: number, v: number) => {
    if (keys.length === 0 || k > keys[keys.length - 1]) {
      keys.push(k);
      vals.push(v);
    }
  };
  for (const w of NARRATION_WINDOWS) {
    push(w.from - 10, 0.55);
    push(w.from, 0.17);
    push(w.to, 0.17);
    push(w.to + 10, 0.55);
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
      <Captions />
    </AbsoluteFill>
  );
};
