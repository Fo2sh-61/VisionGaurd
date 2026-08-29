/** Every string the console can say, as a key.
 *
 *  Two vocabularies live here and they are not the same thing:
 *
 *  - `UiKey` is wording the console owns outright. Change it freely; nothing
 *    outside `web/` knows these names.
 *  - `NoteCode` is the **contract with the engine**. Each one must exist in
 *    `engine/vg/api/notes.py`, spelled identically. Renaming one is a
 *    coordinated change on both sides, and `engine/tests/test_notes.py` is
 *    what stops it drifting.
 *
 *  `MessageKey` is the union, and `en.ts` is typed `Record<MessageKey, string>`
 *  so the compiler refuses to build with an English wording missing. That is
 *  the whole completeness proof — there is no separate test for it.
 *
 *  Arabic is deliberately `Partial`: a missing Arabic wording is the designed
 *  state while it is being reviewed, and it falls back to English.
 *
 *  **Never assemble a sentence from several keys.** Pass parameters instead —
 *  `t('attendance.late', { minutes })`, not `t('arrived') + n + t('late')`.
 *  Arabic does not order the parts the way English does, and a sentence glued
 *  together in code cannot be reordered by whoever writes the translation.
 *  P11-FR-001. */

import type { ToolId } from '@/types';

/** Codes the engine sends inside a `Note`. Mirrors `notes.py::CODES`. */
export type NoteCode = never;

/** Wording the console owns. Nothing outside `web/` depends on these names. */
type LostColourKey =
  `lost.colour.${'any' | 'black' | 'light' | 'red' | 'blue' | 'green' | 'yellow'}`;

export type UiKey =
  // -- navigation and chrome ------------------------------------------------
  | 'nav.home'
  | `nav.section.${'ask' | 'watch' | 'manage'}`
  | `nav.${ToolId}.label`
  | `nav.${ToolId}.blurb`
  | 'sidebar.calm'
  | 'sidebar.calmLead'
  | 'topbar.engineUnreachable'
  | 'topbar.checkingCameras'
  | 'topbar.allCamerasUp'
  | 'topbar.someCamerasUp'
  | 'role.admin'
  | 'role.it'

  // -- home and the attention feed -----------------------------------------
  | 'home.greeting'
  | 'home.lead'
  | 'home.askPlaceholder'
  | 'home.askLabel'
  | 'home.ask'
  | 'home.typeSomething'
  | 'home.needsAttention'
  | 'home.attentionCount'
  | 'home.attentionCountOne'
  | 'home.tools'
  | 'attention.needsReview'
  | 'attention.forInformation'
  | 'attention.action.weapon'
  | 'attention.action.intrusion'
  | 'attention.action.camera'
  | 'attention.action.attendance'
  | 'attention.action.system'
  | 'attention.action.open'
  | 'ask.noMatch'
  | 'ask.q.absent'
  | 'ask.q.cafeteria'
  | 'ask.q.lab'
  | 'ask.q.backpack'
  | 'ask.q.where'
  | 'capability.seeAlerts'
  | 'capability.reviewWeapon'
  | 'capability.track'
  | 'capability.attendance'
  | 'capability.cameras'
  | 'capability.restart'
  | 'capability.users'
  | 'track.window.wholeDay'
  | 'track.window.morning'
  | 'track.window.afternoon'

  // -- cameras --------------------------------------------------------------
  | 'camera.unassignedArea'
  | 'camera.bagSeen'
  | 'camera.search'
  | 'camera.lastKnown'
  | 'camera.noneConfigured'
  | 'camera.noneMatch'
  | 'camera.previous'
  | 'camera.next'
  | 'camera.noSignal'
  | 'camera.unknownPerson'

  // -- camera sources -------------------------------------------------------
  | 'source.mode.scan'
  | 'source.mode.dvr'
  | 'source.mode.ip'
  | 'source.mode.rtsp'
  | 'source.status.connected'
  | 'source.status.offline'
  | 'source.status.wrongPassword'
  | 'source.status.retrying'
  | 'source.status.checkPassword'
  | 'source.title'
  | 'source.subtitle'
  | 'source.captureService'
  | 'source.captureServiceLead'
  | 'source.remove'
  | 'source.channelCount'
  | 'source.channelCountOne'
  | 'source.scanLead'
  | 'source.startScan'
  | 'source.scanning'
  | 'source.devicesFound'
  | 'source.add'
  | 'source.alreadyAdded'
  | 'source.added'
  | 'source.dvrLead'
  | 'source.connectAndPull'
  | 'source.connecting'
  | 'source.recorderConnected'
  | 'source.nameEachCamera'
  | 'source.addNCameras'
  | 'source.rtspLead'
  | 'source.testConnection'
  | 'source.testStream'
  | 'source.fetchingFrame'
  | 'source.openingStream'
  | 'source.adding'
  | 'source.addCamera'
  | 'source.field.ip'
  | 'source.field.port'
  | 'source.field.username'
  | 'source.field.password'
  | 'source.field.rtspUrl'
  | 'source.field.cameraName'
  | 'source.field.whereIsIt'
  | 'source.field.watchFor'
  | 'source.placeholder.mainEntrance'
  | 'source.feature.counting'
  | 'source.feature.counting.cost'
  | 'source.feature.intrusion'
  | 'source.feature.intrusion.cost'
  | 'source.feature.attendance'
  | 'source.feature.attendance.cost'

  // -- people ---------------------------------------------------------------
  | 'people.title'
  | 'people.searchByName'
  | 'people.lead'
  | 'people.counting'
  | 'people.matching'
  | 'people.open'
  | 'people.loadingDirectory'
  | 'people.notListed'
  | 'people.noMatch'
  | 'people.empty'
  | 'people.noneOfType'
  | 'people.groupsTitle'
  | 'people.groupsLead'
  | 'people.loadingGroups'
  | 'people.noGroups'
  | 'people.removing'
  | 'people.rosterUnavailable'
  | 'people.groupEmpty'
  | 'people.attendanceThisTerm'
  | 'people.noHistory'
  | 'people.loading'
  | 'people.loadingRoster'
  | 'people.onCampusToday'
  | 'people.loadingHistory'
  | 'people.noHistoryFor'
  | `people.tab.${'All' | 'Student' | 'Staff' | 'Visitor'}`
  | `people.count.${'All' | 'Student' | 'Staff' | 'Visitor'}`
  | `people.countOne.${'All' | 'Student' | 'Staff' | 'Visitor'}`
  | `people.noun.${'All' | 'Student' | 'Staff' | 'Visitor'}`
  | `person.type.${'Student' | 'Staff' | 'Visitor'}`
  | 'action.remove'
  | 'action.cancel'

  // -- accounts -------------------------------------------------------------
  | 'users.title'
  | 'users.lead'
  | 'users.whoCanSignIn'
  | 'users.adminsOnly'
  | 'users.none'
  | 'users.canSignIn'
  | 'users.loadingAccounts'
  | 'users.capabilityHead'
  | 'users.adminHead'
  | 'users.itHead'
  | 'users.roleWhatEachCanDo'
  | 'common.yes'
  | 'common.engineRefused'
  | 'common.no'

  // -- enrolment ------------------------------------------------------------
  | 'enrol.title'
  | 'enrol.lead'
  | 'enrol.backToPeople'
  | 'enrol.leaveWarning'
  | 'enrol.leaveWarningOne'
  | 'enrol.discardAndLeave'
  | 'enrol.stay'
  | 'enrol.saved'
  | 'enrol.savedLead'
  | 'enrol.viewInPeople'
  | 'enrol.enrolAnother'
  | 'enrol.problem'
  | 'enrol.whoAreYouEnrolling'
  | 'enrol.photosNextStep'
  | 'enrol.fullName'
  | 'enrol.namePlaceholder'
  | 'enrol.type'
  | 'enrol.group'
  | 'enrol.groupPlaceholder'
  | 'enrol.detail'
  | 'enrol.detailPlaceholder'
  | 'enrol.starting'
  | 'enrol.start'
  | 'enrol.cameraToCaptureFrom'
  | 'enrol.working'
  | 'enrol.capture'
  | 'enrol.unusable'
  | 'enrol.photoN'
  | 'enrol.looking'
  | 'enrol.cameraNoPicture'
  | 'enrol.nobodyDetected'
  | 'enrol.tooManyFaces'
  | 'enrol.somethingWentWrong'

  // -- attendance -----------------------------------------------------------
  | 'attendance.mode.group'
  | 'attendance.mode.person'
  | 'attendance.showMe'
  | 'attendance.group'
  | 'attendance.person'
  | 'attendance.date'
  | 'attendance.show'
  | 'attendance.showing'
  | 'attendance.checking'
  | 'attendance.exportSheet'
  | 'attendance.preparing'
  | 'attendance.downloadCsv'
  | 'attendance.showRegisterFirst'
  | 'attendance.exportFailed'
  | 'attendance.chooseFirst'
  | 'attendance.needsFollowUp'
  | 'attendance.notifyParent'
  | 'attendance.notifyParentWhy'
  | 'attendance.adminOnly'
  | 'attendance.recentDays'
  | 'attendance.entranceCameras'
  | 'attendance.entranceCamerasNote'

  // -- people counting ------------------------------------------------------
  | 'counting.window.now'
  | 'counting.window.todayByHour'
  | 'counting.window.weekByDay'
  | 'counting.title'
  | 'counting.lead'
  | 'counting.place'
  | 'counting.when'
  | 'counting.pickPlace'
  | 'counting.camerasHere'
  | 'counting.camerasHereNote'
  | 'counting.camerasHereNoteClick'
  | 'counting.noCameraHere'
  | 'counting.quiet'
  | 'counting.busy'
  | 'counting.demoFigure'
  | 'counting.counting'
  | 'counting.show'
  | 'counting.overCapacity'

  // -- knife detection ------------------------------------------------------
  | 'weapons.title'
  | 'weapons.lead'
  | 'weapons.notRunning'
  | 'weapons.entryCount'
  | 'weapons.entryCountOne'
  | 'weapons.entriesHeading'
  | 'weapons.camerasChecked'
  | 'weapons.camerasCheckedOne'
  | 'weapons.stillInView'
  | 'weapons.period'
  | 'weapons.keptForDays'
  | 'weapons.keptForOneDay'
  | 'weapons.keptUnknown'
  | 'weapons.neverRemoved'
  | 'weapons.loading'
  | 'weapons.watch'
  | 'weapons.hide'
  | 'weapons.open'
  | 'weapons.noVideo'
  | 'weapons.confirmKnife'
  | 'weapons.falseAlarm'
  | 'weapons.reasonOptional'
  | 'weapons.gridTitle'
  | 'weapons.gridNote'
  | 'weapons.verdictNotSaved'

  // -- restricted zones -----------------------------------------------------
  | 'intrusion.title'
  | 'intrusion.lead'
  | 'intrusion.restrictedCameras'
  | 'intrusion.restrictedCamerasLead'
  | 'intrusion.loadingCameras'
  | 'intrusion.noCameras'
  | 'intrusion.wholeViewRestricted'
  | 'intrusion.notRestricted'
  | 'intrusion.protected'
  | 'intrusion.paused'
  | 'intrusion.protectionFor'
  | 'intrusion.clipCount'
  | 'intrusion.clipCountOne'
  | 'intrusion.clipsHeading'
  | 'intrusion.nobodyInside'
  | 'intrusion.stillInView'
  | 'intrusion.notCounted'
  | 'intrusion.counting'
  | 'intrusion.detectionsToday'
  | 'intrusion.keepsThreeClips'
  | 'intrusion.noneRestricted'
  | 'intrusion.nothingSince'
  | 'intrusion.watchClip'
  | 'intrusion.hideClip'
  | 'intrusion.noClip'
  | 'intrusion.gridTitle'
  | 'intrusion.gridNote'
  | 'intrusion.notChanged'

  // -- lost bag -------------------------------------------------------------
  | 'lost.title'
  | 'lost.lead'
  | 'lost.whereToWatch'
  | 'lost.colour'
  | 'lost.watchingNow'
  | 'lost.anyOutlined'
  | 'lost.noCameras'
  | 'lost.watchEveryCameraIn'
  | 'lost.colourOutlined'
  | 'lost.boxCaveat'
  | 'lost.offlineOne'
  | 'lost.offlineMany'
  | LostColourKey

  // -- shared states --------------------------------------------------------
  | 'state.couldNotLoad'
  | 'state.couldNotLoadThis'
  | 'state.tryAgain'
  | 'state.demoData'
  | 'state.notAvailable'
  | 'state.featureNotAvailable'

  // -- what could not be loaded --------------------------------------------
  // A noun phrase dropped into `state.couldNotLoad`. Its own key so the
  // Arabic can put it where Arabic puts it.
  | 'load.detectionLog'
  | 'load.peopleDirectory'
  | 'load.systemHealth'
  | 'load.latestSystemHealth'
  | 'load.groupList'
  | 'load.cameraList'
  | 'load.accountList'
  | 'load.verdict'
  | 'load.removal'
  | 'load.change'
  | 'load.groupRoster'
  | 'load.personHistory'

  // -- actions --------------------------------------------------------------
  | 'action.signOut'

  // -- window pickers -------------------------------------------------------
  // The value sent to the engine is a token (`last30`); this is the only
  // place the words live, which is what lets them be Arabic.
  | 'window.today'
  | 'window.yesterday'
  | 'window.last7'
  | 'window.last30'
  | 'window.last90'
  | 'window.schoolYear'
  | 'window.all'

  // -- knife detection ------------------------------------------------------
  | 'weapons.nothingSeen'
  | 'weapons.entryNoLongerListed'

  // -- settings -------------------------------------------------------------
  | 'settings.language'
  | 'settings.language.lead'
  | 'settings.language.en'
  | 'settings.language.ar'

  // -- the console talking about itself ------------------------------------
  | 'notes.unknownCode';

export type MessageKey = UiKey | `note.${NoteCode}`;

/** The languages the console speaks. */
export type Language = 'en' | 'ar';

export const LANGUAGES: readonly Language[] = ['en', 'ar'] as const;

/** Which way each language reads. Set on the document element, never on the
 *  camera picture — a mirrored frame would be a fabricated frame. */
export const DIRECTION: Record<Language, 'ltr' | 'rtl'> = {
  en: 'ltr',
  ar: 'rtl',
};
