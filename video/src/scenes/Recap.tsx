import React from 'react';
import {spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {C, FONT, MONO} from '../theme';
import {Bg, H1, Kicker, Rise, clamp01} from '../components/ui';

// Stat reveals are anchored to WHISPER word timings of s17_recap (scripts/make_captions
// model, public/voice/s17_recap.wav), 0.4s lead so each card is fully lit as its words
// start: 24/24 at "Twenty-four..." (2.52s), 835ms at "full pipeline" (7.14s), 7/7 at
// "The demo suite," (8.82s), 4 at "Four models," (17.04s), 0 at "zero trackers" (19.28s).
// "closed" is never spoken - it lands last (0.94) so the grid fills strictly one by one
// in reading order. Cards are invisible until their moment: no ghost/preview state.
const APPEAR = [0.116, 0.331, 0.409, 0.792, 0.897, 0.94];
const STATS: { big: string; sub: string; src: string; color: string }[] = [
  { big: '24/24', sub: 'fixture pages, correct verdicts', src: 'fake_browser.txt — zero cached', color: C.tealLight },
  { big: '835 ms', sub: 'mean check, end to end', src: 'live stack, real GPU box', color: C.teal },
  { big: '7/7', sub: 'demo-suite checks passing', src: 'demo_run.txt — incl. ar-EG digest', color: C.green },
  { big: '4', sub: 'models on our own servers', src: '2 judges + injection guard + System 2', color: C.tealLight },
  { big: '0', sub: 'third-party trackers', src: 'fonts bundled, no CDN, no analytics', color: C.green },
  { big: 'closed', sub: 'when the checker is down', src: 'failclosed_run.txt — fail-closed proof', color: C.red },
];

const Stat: React.FC<{s: (typeof STATS)[number]; appear: number}> = ({s, appear}) => {
  const f = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const at = Math.round(appear * durationInFrames);
  const spr = spring({frame: f - at, fps, config: {damping: 200}, durationInFrames: 20});
  const k = clamp01(spr * 1.5);
  return (
    <div
      style={{
        opacity: k, transform: `translateY(${(1 - spr) * 26}px)`,
        background: C.card, border: `1px solid ${C.cardBorder}`, borderRadius: 16,
        padding: '26px 30px', minWidth: 0,
        display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: 14,
      }}
    >
      <div style={{fontFamily: FONT, fontWeight: 700, fontSize: 62, color: s.color, lineHeight: 1}}>{s.big}</div>
      <div>
        <div style={{fontFamily: FONT, fontSize: 23, color: C.text, fontWeight: 500}}>{s.sub}</div>
        <div style={{fontFamily: MONO, fontSize: 17, color: '#5b7a86', marginTop: 6}}>{s.src}</div>
      </div>
    </div>
  );
};

export const Recap: React.FC = () => {
  const {durationInFrames} = useVideoConfig();
  return (
    <Bg>
      <div style={{position: 'absolute', inset: 0, padding: '84px 110px', display: 'flex', flexDirection: 'column'}}>
        <Rise>
          <Kicker>recap · the numbers are the point</Kicker>
        </Rise>
        <Rise delay={8}>
          <H1 style={{marginTop: 10, fontSize: 60}}>everything you just saw is real</H1>
        </Rise>
        <div style={{flex: 1, marginTop: 36, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
          <div style={{display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gridTemplateRows: '210px 210px', gap: 22, width: '100%'}}>
            {STATS.map((s, i) => (
              <Stat key={i} s={s} appear={APPEAR[i]} />
            ))}
          </div>
        </div>
        <div style={{textAlign: 'center', paddingBottom: 8}}>
          <span style={{fontFamily: MONO, fontSize: 19, color: '#5b7a86'}}>
            every number above is quoted from a capture in video/captures/ — rerun the scripts, get the same proof
          </span>
        </div>
      </div>
    </Bg>
  );
};
