import React from 'react';
import {AbsoluteFill, OffthreadVideo, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {C, FONT, MONO} from '../theme';
import {Bg, Kicker, Pill, Rise} from '../components/ui';
import {POLICY, SETTINGS} from '../realdata';

// Parents control the machine: real settings UI (recorded) + the real policy config.
export const Settings: React.FC = () => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const scale = 1 + 0.03 * (f / Math.max(1, durationInFrames));
  const cardsIn = (at: number) =>
    Math.min(1, Math.max(0, (f - durationInFrames * at) / 18));

  return (
    <Bg>
      <div style={{position: 'absolute', inset: 0, padding: '76px 100px', display: 'flex', flexDirection: 'column'}}>
        <Rise>
          <Kicker>parent controls · real UI + real config</Kicker>
        </Rise>
        <Rise delay={8}>
          <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 52, color: C.text, marginTop: 10}}>
            in control — <span style={{color: C.teal}}>without hovering</span>
          </div>
        </Rise>

        <div style={{flex: 1, display: 'flex', gap: 34, marginTop: 28}}>
          {/* left: the real settings screen */}
          <div style={{flex: 1.05, borderRadius: 16, overflow: 'hidden', border: `1px solid ${C.cardBorder}`, background: '#000', position: 'relative'}}>
            <OffthreadVideo
              src={staticFile('clips/dash_settings_ar.mp4')}
              muted
              style={{width: '100%', height: '100%', objectFit: 'cover', objectPosition: 'top', transform: `scale(${scale})`}}
            />
            <div style={{position: 'absolute', left: 24, bottom: 20}}>
              <Pill fg={C.text} bg="rgba(4,20,27,0.88)" border={C.cardBorder} style={{fontSize: 19}}>
                the settings screen — live, in the device&apos;s own language
              </Pill>
            </div>
          </div>

          {/* right: the policy, verbatim */}
          <div style={{flex: 1, display: 'flex', flexDirection: 'column', gap: 18}}>
            <div
              style={{
                background: C.card, border: `1px solid ${C.cardBorder}`, borderRadius: 16, padding: '20px 26px',
                opacity: cardsIn(0.138) * 1.5 > 1 ? 1 : cardsIn(0.138) * 1.5, transform: `translateY(${(1 - cardsIn(0.138)) * 22}px)`,
              }}
            >
              <div style={{fontFamily: FONT, fontSize: 21, color: C.muted, marginBottom: 10}}>age bands — each with written rules</div>
              <div style={{display: 'flex', gap: 12}}>
                {POLICY.bands.map((b) => (
                  <div
                    key={b}
                    style={{
                      fontFamily: MONO, fontSize: 22, padding: '8px 20px', borderRadius: 10,
                      border: `2px solid ${b === '13-15' ? C.teal : C.cardBorder}`,
                      color: b === '13-15' ? C.tealLight : C.muted,
                      background: b === '13-15' ? 'rgba(45,212,191,0.08)' : 'transparent',
                    }}
                  >
                    {b}
                  </div>
                ))}
              </div>
              <div style={{fontFamily: FONT, fontSize: 19, color: C.muted, marginTop: 12, lineHeight: 1.4}}>
                <span style={{color: C.tealLight}}>13-15 →</span> “{POLICY.age_13_15_rule}”
                <div style={{fontFamily: MONO, fontSize: 15, color: '#5b7a86', marginTop: 4}}>agent/aegis/config/age_rules.yaml</div>
              </div>
            </div>

            <div
              style={{
                background: C.card, border: `1px solid ${C.cardBorder}`, borderRadius: 16, padding: '20px 26px',
                opacity: cardsIn(0.386) * 1.5 > 1 ? 1 : cardsIn(0.386) * 1.5, transform: `translateY(${(1 - cardsIn(0.386)) * 22}px)`,
              }}
            >
              <div style={{fontFamily: FONT, fontSize: 21, color: C.muted}}>the values layer</div>
              <div style={{fontFamily: FONT, fontSize: 22, color: C.text, marginTop: 8}}>{POLICY.values_strictness_note}</div>
              <div style={{fontFamily: MONO, fontSize: 15, color: '#5b7a86', marginTop: 4}}>agent/aegis/config/values.yaml</div>
            </div>

            <div
              style={{
                background: '#04141b', border: `1px solid ${C.cardBorder}`, borderRadius: 16, padding: '20px 26px',
                opacity: cardsIn(0.505) * 1.5 > 1 ? 1 : cardsIn(0.505) * 1.5, transform: `translateY(${(1 - cardsIn(0.505)) * 22}px)`,
              }}
            >
              <div style={{fontFamily: MONO, fontSize: 17, color: '#5b7a86', marginBottom: 8}}>GET /v1/settings — live, this device</div>
              <div style={{fontFamily: MONO, fontSize: 18, lineHeight: 1.7, color: C.muted}}>
                <span style={{color: C.tealLight}}>"age_band"</span>: "<span style={{color: C.green}}>{SETTINGS.age_band}</span>",{' '}
                <span style={{color: C.tealLight}}>"language"</span>: "<span style={{color: C.green}}>{SETTINGS.language}</span>",{' '}
                <span style={{color: C.tealLight}}>"values_strictness"</span>: "<span style={{color: C.green}}>{SETTINGS.values_strictness}</span>",{' '}
                <span style={{color: C.tealLight}}>"digest_periods"</span>: ["{SETTINGS.digest_periods.map((d) => <span key={d} style={{color: C.green}}>"{d}"</span>)}"]
              </div>
            </div>
          </div>
        </div>
      </div>
    </Bg>
  );
};
