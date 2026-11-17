import { useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useCapabilities } from '@/app/CapabilityContext';
import { useLanguage } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';
import { useNavBadges } from '@/app/useNavBadges';
import { toolEntries } from '@/app/tabs';
import { Icon } from '@/components/Icon';
import { formatCount } from '@/services/format';
import type { NavEntry } from '@/app/navigation';

/** The Tools tab (spec 030, P14-FR-935; first built in spec 015).
 *
 *  One card of rows, one per tool in the phone's order (Attendance, Population,
 *  Zones, Car plates, Work stations), drawn from the console's `NAV` table
 *  through `toolEntries`, never retyped.
 *
 *  Each row says where its tool stands on the licence, in the same words as the
 *  console: a tool not in the plan carries a Pro tag, a paused one says
 *  Paused. Every row still opens its page - the route's `FeatureGate` is what
 *  explains a locked or paused tool, so the row never decides that itself.
 *
 *  Rules kept from the console and AGENTS.md:
 *  - An IT account never sees a never-bought tool (the row is left out), and
 *    never a buy prompt: the lock tag only appears for an admin.
 *  - An unknown licence (not loaded) draws no Pro or Paused tag, never "Free".
 *  - An open tool whose engine capability is not live says so on its row
 *    (demo data, or not running), exactly as `DataNotice` would word it, so a
 *    tool that is not measuring the real thing never reads as a working one.
 *  - A count badge shows only for a number above zero; nothing is drawn for
 *    zero or unknown, as in the console's sidebar. */

/** Tool id → the capability key that tool's own page checks. Kept here, not
 *  in `navigation.ts`, because it is a phone-only reading of a console table:
 *  the console asks each page for its own capability, one at a time. */
const CAPABILITY_KEY: Partial<Record<NavEntry['id'], string>> = {
  attendance: 'attendance',
  counting: 'count',
  intrusion: 'breaches',
  vehicles: 'vehicles',
};

/** The design's one-line description under each tool. */
const SUB_KEY = {
  attendance: 'v2.phone.attB',
  counting: 'v2.phone.popB',
  intrusion: 'v2.phone.zonesB',
  vehicles: 'v2.phone.platesB',
  stations: 'v2.phone.stationsB',
} as const;

export function Tools() {
  const navigate = useNavigate();
  const { t, language } = useLanguage();
  const { of } = useCapabilities();
  const account = useAccount();
  const { status } = useLicence();
  const badges = useNavBadges();
  const isAdmin = account.role === 'admin';
  const entries = toolEntries(account.role);

  return (
    <>
      <div>
        <h1 className="ph1">{t('nav.tab.tools')}</h1>
        <div className="plead">{t('v2.phone.toolsLead')}</div>
      </div>

      {entries.length > 0 && (
        <div className="pcard">
          {entries.map((entry) => {
            const state = entry.feature ? status(entry.feature) : 'included';
            const locked = state === 'not_in_plan';
            const paused = state === 'paused';
            // IT never sees a tool the site never bought.
            if (locked && !isAdmin) return null;

            const key = CAPABILITY_KEY[entry.id];
            const capability = key ? of(key) : null;
            const notLive = !locked && !paused && !!capability && capability.state !== 'live';
            const count = badges[entry.id];
            const showBadge = !locked && !paused && count !== undefined && count > 0;
            const subKey = (SUB_KEY as Record<string, string>)[entry.id];

            const tile = locked ? 'prow__ic prow__ic--pro'
              : paused ? 'prow__ic prow__ic--paused'
                : notLive ? 'prow__ic prow__ic--warn' : 'prow__ic';

            return (
              <button
                key={entry.id}
                type="button"
                className="prow"
                onClick={() => navigate(entry.path)}
              >
                <span className={tile} aria-hidden="true">
                  <Icon tool={entry.id} />
                </span>
                <span className="prow__main">
                  <span className="prow__title">{t(`nav.${entry.id}.label`)}</span>
                  <span className="prow__sub">
                    {paused ? t('v2.phone.pausedSub')
                      : t((subKey ?? `nav.${entry.id}.blurb`) as Parameters<typeof t>[0])}
                  </span>
                  {notLive && (
                    <span className="prow__note">
                      <span style={{ fontWeight: 600 }}>
                        {t(capability!.state === 'demo' ? 'state.demoData' : 'state.notAvailable')}
                      </span>
                      {': '}
                      {capability!.reason
                        ?? t('state.featureNotAvailable', { feature: capability!.name })}
                    </span>
                  )}
                </span>
                {showBadge && (
                  <span className="prow__badge">{formatCount(count, language)}</span>
                )}
                {locked && (
                  <span className="prow__pro">
                    <svg aria-hidden="true" width="12" height="12" viewBox="0 0 24 24" fill="none"
                      stroke="currentColor" strokeWidth="2.6" strokeLinecap="round">
                      <rect x="5" y="11" width="14" height="10" rx="2" />
                      <path d="M8 11V7a4 4 0 0 1 8 0v4" />
                    </svg>
                    {t('v2.licence.pro')}
                  </span>
                )}
                {paused && <span className="prow__paused">{t('v2.phone.paused')}</span>}
                {!locked && !paused && (
                  <span className="prow__chev"><Icon name="chevron" size={18} mirror /></span>
                )}
              </button>
            );
          })}
        </div>
      )}
    </>
  );
}
