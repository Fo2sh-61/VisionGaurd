/** Console v2 wording, one module per area so each screen owns its own file.
 *  Spread into `en.ts` and `ar.draft.ts`; the keys join `MessageKey` in
 *  `keys.ts`, so the compiler still refuses a missing English wording. */

import * as shell from './shell';
import * as home from './home';
import * as attendance from './attendance';
import * as people from './people';
import * as population from './population';
import * as plates from './plates';
import * as zones from './zones';
import * as stations from './stations';
import * as editor from './editor';
import * as cameras from './cameras';
import * as health from './health';
import * as scene from './scene';
import * as licence from './licence';
import * as menu from './menu';
import * as sent from './sent';
import * as phone from './phone';
import * as remote from './remote';
import * as nursery from './nursery';
import * as rooms from './rooms';
import * as pickup from './pickup';
import * as incidents from './incidents';
import * as insights from './insights';
import * as reports from './reports';
import * as search from './search';
import * as settings from './settings';
import * as setup from './setup';

export type V2Key =
  | shell.Key
  | home.Key
  | attendance.Key
  | people.Key
  | population.Key
  | plates.Key
  | zones.Key
  | stations.Key
  | editor.Key
  | cameras.Key
  | health.Key
  | scene.Key
  | licence.Key
  | menu.Key
  | sent.Key
  | phone.Key
  | remote.Key
  | nursery.Key
  | rooms.Key
  | pickup.Key
  | incidents.Key
  | insights.Key
  | reports.Key
  | search.Key
  | settings.Key
  | setup.Key;

export const v2En: Record<V2Key, string> = {
  ...shell.en,
  ...home.en,
  ...attendance.en,
  ...people.en,
  ...population.en,
  ...plates.en,
  ...zones.en,
  ...stations.en,
  ...editor.en,
  ...cameras.en,
  ...health.en,
  ...scene.en,
  ...licence.en,
  ...menu.en,
  ...sent.en,
  ...phone.en,
  ...remote.en,
  ...nursery.en,
  ...rooms.en,
  ...pickup.en,
  ...incidents.en,
  ...insights.en,
  ...reports.en,
  ...search.en,
  ...settings.en,
  ...setup.en,
};

export const v2Ar: Partial<Record<V2Key, string>> = {
  ...shell.ar,
  ...home.ar,
  ...attendance.ar,
  ...people.ar,
  ...population.ar,
  ...plates.ar,
  ...zones.ar,
  ...stations.ar,
  ...editor.ar,
  ...cameras.ar,
  ...health.ar,
  ...scene.ar,
  ...licence.ar,
  ...menu.ar,
  ...sent.ar,
  ...phone.ar,
  ...remote.ar,
  ...nursery.ar,
  ...rooms.ar,
  ...pickup.ar,
  ...incidents.ar,
  ...insights.ar,
  ...reports.ar,
  ...search.ar,
  ...settings.ar,
  ...setup.ar,
};
