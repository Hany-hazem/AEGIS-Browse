import React from 'react';
import {interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {C, FONT, FONT_AR, MONO} from '../theme';
import {Bg, H1, Kicker, Mono, Pill, Rise, clamp01} from '../components/ui';
import {VAULT} from '../realdata';

// The evidence vault, from the fresh live probe (captures/live_probes.json).
export const Vault: React.FC = () => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const lit = (at: number) =>
    interpolate(f, [durationInFrames * at, durationInFrames * at + 16], [0, 1], {
      extrapolateLeft: 'clamp', extrapolateRight: 'clamp',
    });
  // Reveal timings are narration-synced: each panel lights when the voice mentions it
  // (ratios computed from s12_vault text offsets / measured duration — see scripts).
  const sealIn = lit(0.23);
  const releaseIn = lit(0.558);
  const ledgerIn = lit(0.838);
  const footerIn = lit(0.899);

  return (
    <Bg>
      <div style={{position: 'absolute', inset: 0, padding: '84px 110px', display: 'flex', flexDirection: 'column'}}>
        <Rise>
          <Kicker>evidence vault · fresh live probe</Kicker>
        </Rise>
        <Rise delay={8}>
          <H1 style={{marginTop: 10, fontSize: 60}}>
            sealed by default. <span style={{color: C.teal}}>released by consent.</span>
          </H1>
        </Rise>

        <div style={{flex: 1, display: 'flex', gap: 30, marginTop: 34}}>
          {/* left: the sealed text */}
          <div
            style={{
              flex: 1, borderRadius: 18, padding: '28px 32px',
              background: C.card, border: `2px solid ${C.red}`,
              opacity: clamp01(sealIn * 1.5), transform: `translateY(${(1 - sealIn) * 26}px)`,
              display: 'flex', flexDirection: 'column', gap: 16,
            }}
          >
            <div style={{display: 'flex', alignItems: 'center', gap: 14}}>
              <div style={{width: 16, height: 16, borderRadius: 999, background: C.red, boxShadow: '0 0 14px rgba(248,113,113,0.8)'}} />
              <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 29, color: C.text}}>the exact page text, sealed</div>
            </div>
            <div
              style={{
                flex: 1, display: 'flex', alignItems: 'center',
                fontFamily: FONT_AR, direction: 'rtl', fontSize: 24, lineHeight: 1.6, color: C.muted,
                background: C.bg2, borderRadius: 12, padding: '18px 22px', border: `1px solid ${C.cardBorder}`,
              }}
            >
              <div style={{width: '100%'}}>{VAULT.evidence.snippet_ar}</div>
            </div>
            <div style={{fontFamily: MONO, fontSize: 18, color: '#5b7a86'}}>
              encrypted at rest · keyed to alert <span style={{color: C.muted}}>{VAULT.alert_id.slice(0, 8)}…</span> · never shown to the teen, never sent anywhere
            </div>
          </div>

          {/* right: the release, audited */}
          <div style={{flex: 1, display: 'flex', flexDirection: 'column', gap: 22}}>
            <div
              style={{
                borderRadius: 18, padding: '24px 30px', background: C.card, border: `2px solid ${C.green}`,
                opacity: clamp01(releaseIn * 1.5), transform: `translateY(${(1 - releaseIn) * 26}px)`,
              }}
            >
              <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 27, color: C.text}}>
                POST /v1/vault/release <span style={{color: C.green}}>→ {VAULT.release.status}</span>
              </div>
              <div style={{fontFamily: MONO, fontSize: 19, color: C.muted, marginTop: 10}}>{VAULT.release.body}</div>
              <div style={{fontFamily: FONT, fontSize: 20, color: C.muted, marginTop: 10}}>
                only the parent, in a real emergency — one release, one audit entry
              </div>
            </div>
            <div
              style={{
                borderRadius: 18, padding: '24px 30px', background: C.card, border: `1px solid ${C.cardBorder}`,
                opacity: clamp01(releaseIn * 1.5), transform: `translateY(${(1 - releaseIn) * 26}px)`,
              }}
            >
              <div style={{fontFamily: MONO, fontSize: 19, color: C.muted}}>
                {`GET /v1/alerts/${VAULT.alert_id}/evidence → ${VAULT.evidence.status}`}
              </div>
              <div style={{fontFamily: FONT, fontSize: 20, color: C.muted, marginTop: 8}}>
                the parent reads the sealed text — <Mono style={{fontSize: 18}}>{VAULT.evidence.url}</Mono>
              </div>
            </div>
            <div
              style={{
                borderRadius: 18, padding: '24px 30px', background: 'linear-gradient(180deg, rgba(74,222,128,0.08), rgba(14,47,60,1))',
                border: `2px solid ${C.green}`,
                opacity: clamp01(ledgerIn * 1.5), transform: `translateY(${(1 - ledgerIn) * 26}px)`,
              }}
            >
              <div style={{fontFamily: FONT, fontWeight: 600, fontSize: 25, color: C.green}}>
                and the teen sees the same entry in their ledger
              </div>
              <div style={{fontFamily: MONO, fontSize: 19, color: C.muted, marginTop: 10}}>
                ledger kinds: {VAULT.ledger_kinds.map((k) => `"${k}"`).join(', ')}
              </div>
            </div>
          </div>
        </div>

        <div style={{textAlign: 'center', paddingBottom: 6, opacity: clamp01(footerIn * 1.4)}}>
          <span style={{fontFamily: FONT, fontStyle: 'italic', fontSize: 27, color: C.tealLight}}>
            consent, not surveillance
          </span>
        </div>
      </div>
    </Bg>
  );
};
