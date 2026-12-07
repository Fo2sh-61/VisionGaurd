/** Console v2 wording for the "scene" area, copied from the design's T / T2
 *  objects (design/console-v2/VisionGuard Console.dc.html). Keys are
 *  `v2.scene.*`. English is complete; Arabic is draft until a native speaker
 *  reviews it (spec 008). Shared byte-for-byte with mobile/ (check_parity).
 *
 *  Covers the camera picture (CameraFrame, CameraModal), the tiles and the
 *  live strip, and the zone picture with its entry animation (ZoneScene). */

export const en = {
  // tile and picture state
  'v2.scene.live': 'Live',
  'v2.scene.offline': 'Offline',
  'v2.scene.noSignal': 'NO SIGNAL',
  'v2.scene.since': 'since {time}',
  'v2.scene.connecting': 'Connecting…',
  'v2.scene.noPicture': 'No picture',
  'v2.scene.noPictureNote': 'No picture is arriving from this camera right now.',
  'v2.scene.noFrameYet': 'No picture has been received from this camera.',
  'v2.scene.lastFrame': 'No signal — this is the last frame received, not a live view.',
  'v2.scene.liveBadge': 'LIVE',

  // detection look: name cards over a face
  'v2.scene.det.unknown': 'Unknown',
  'v2.scene.det.identified': 'Identified · {score}% match',
  'v2.scene.det.identifiedNoScore': 'Identified',
  'v2.scene.det.noMatch': 'No match',
  'v2.scene.det.tooFar': 'Too far to recognise',
  'v2.scene.det.byClothing': 'Matched by clothing',
  'v2.scene.det.person': 'Person · {score}%',
  'v2.scene.det.personNoScore': 'Person',

  // detection look: plate cards. The status follows the register, the number
  // is the plate reader's own confidence in what it read.
  'v2.scene.plate.reading': 'Reading plate…',
  'v2.scene.plate.registered': 'Registered',
  'v2.scene.plate.noPermit': 'No valid permit',
  'v2.scene.plate.blacklisted': 'Blacklisted',
  'v2.scene.plate.read': 'Read {score}%',

  // the enlarged view
  'v2.scene.liveView': 'Live view. Boxes and counts update as the engine runs.',
  'v2.scene.picturePending': 'Waiting for the first picture from this camera.',
  'v2.scene.recNote': 'Recording from the moment you pressed it. Nothing before that is kept.',
  'v2.scene.close': 'Close',
  'v2.scene.prevCam': 'Previous camera',
  'v2.scene.nextCam': 'Next camera',
  // digital zoom on an opened camera
  'v2.scene.zoomIn': 'Zoom in (+)',
  'v2.scene.zoomOut': 'Zoom out (−)',
  'v2.scene.zoomReset': 'Reset',
  'v2.scene.zoomMap': 'Click to move the zoomed view here',

  // the strip of tiles on a page
  'v2.scene.stripTitle': 'Live · {up} of {total} cameras up',
  'v2.scene.stripNone': 'No camera is configured.',
  'v2.scene.allCameras': 'All cameras →',

  // the zone picture
  'v2.scene.restrictedZone': 'RESTRICTED ZONE',
  'v2.scene.enteredZone': 'ENTERED ZONE',
  'v2.scene.leftZone': 'LEFT ZONE',
  'v2.scene.inZone': 'IN ZONE',
  'v2.scene.zoneClear': 'ZONE CLEAR',
  'v2.scene.alertInZone': 'ALERT · PERSON IN ZONE',
  'v2.scene.inZoneNow': 'In zone now',
  'v2.scene.entriesToday': 'Entries today',
  'v2.scene.zonesUnavailable': 'The zones could not be loaded, so none are drawn.',
} as const satisfies Record<string, string>;

export type Key = keyof typeof en;

export const ar: Partial<Record<Key, string>> = {
  'v2.scene.live': 'مباشر',
  'v2.scene.offline': 'متوقفة',
  'v2.scene.noSignal': 'لا إشارة',
  'v2.scene.since': 'منذ {time}',
  'v2.scene.connecting': 'جارٍ الاتصال…',
  'v2.scene.noPicture': 'لا توجد صورة',
  'v2.scene.noPictureNote': 'لا تصل أي صورة من هذه الكاميرا الآن.',
  'v2.scene.noFrameYet': 'لم تصل أي صورة من هذه الكاميرا.',
  'v2.scene.lastFrame': 'لا توجد إشارة — هذا آخر إطار وصل، وليس عرضًا مباشرًا.',
  'v2.scene.liveBadge': 'مباشر',

  'v2.scene.liveView': 'عرض مباشر. تتحدث الإطارات والأعداد أثناء عمل المحرك.',
  'v2.scene.picturePending': 'بانتظار أول صورة من هذه الكاميرا.',
  'v2.scene.recNote': 'يتم التسجيل منذ لحظة الضغط. لا يُحفظ شيء قبل ذلك.',
  'v2.scene.close': 'إغلاق',
  'v2.scene.prevCam': 'الكاميرا السابقة',
  'v2.scene.nextCam': 'الكاميرا التالية',
  'v2.scene.zoomIn': 'تكبير (+)',
  'v2.scene.zoomOut': 'تصغير (−)',
  'v2.scene.zoomReset': 'إعادة الضبط',
  'v2.scene.zoomMap': 'انقر لنقل العرض المكبَّر إلى هنا',

  'v2.scene.stripTitle': 'مباشر · {up} من {total} كاميرا تعمل',
  'v2.scene.stripNone': 'لم تُضبط أي كاميرا.',
  'v2.scene.det.unknown': 'غير معروف',
  'v2.scene.det.identified': 'تم التعرف · تطابق {score}%',
  'v2.scene.det.identifiedNoScore': 'تم التعرف',
  'v2.scene.det.noMatch': 'لا يوجد تطابق',
  'v2.scene.det.tooFar': 'بعيد جدًا للتعرّف عليه',
  'v2.scene.det.byClothing': 'تطابق بالملابس',
  'v2.scene.det.person': 'شخص · {score}%',
  'v2.scene.det.personNoScore': 'شخص',
  'v2.scene.plate.reading': 'جارٍ قراءة اللوحة…',
  'v2.scene.plate.registered': 'مسجلة',
  'v2.scene.plate.noPermit': 'بلا تصريح سارٍ',
  'v2.scene.plate.blacklisted': 'محظورة',
  'v2.scene.plate.read': 'قراءة {score}%',
  'v2.scene.allCameras': 'كل الكاميرات ←',

  'v2.scene.restrictedZone': 'منطقة محظورة',
  'v2.scene.enteredZone': 'دخل المنطقة',
  'v2.scene.leftZone': 'خرج من المنطقة',
  'v2.scene.inZone': 'داخل المنطقة',
  'v2.scene.zoneClear': 'المنطقة خالية',
  'v2.scene.alertInZone': 'تنبيه · شخص داخل المنطقة',
  'v2.scene.inZoneNow': 'داخل المنطقة الآن',
  'v2.scene.entriesToday': 'مرات الدخول اليوم',
  'v2.scene.zonesUnavailable': 'تعذّر تحميل المناطق، لذا لم تُرسم أي منطقة.',
};
