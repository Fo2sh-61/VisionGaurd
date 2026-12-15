/** Console v2 wording for Settings (spec 038). Keys are `v2.settings.*`.
 *  Add keys to `en` and, alongside each, to `ar`. English is complete; Arabic
 *  is draft until a native speaker reviews it (spec 008). Shared byte-for-byte
 *  with mobile/ (check_parity). Wording comes from the design file; nothing
 *  here describes a feature that is not running. */

export const en = {
  'v2.settings.title': 'Settings',
  'v2.settings.leadManager': 'Click a value to change it. Changes save as you go.',
  'v2.settings.leadTeacher': 'Appearance and language for your account. A manager sets everything else.',

  'v2.settings.profileTitle': 'Nursery profile',
  'v2.settings.profileSub': 'Click a value to change it — edits save on their own.',
  'v2.settings.fieldName': 'Nursery name',
  'v2.settings.fieldHours': 'Hours',
  'v2.settings.fieldDays': 'Working days',
  'v2.settings.fieldCalendar': 'Working calendar',
  'v2.settings.fieldCutoff': 'Staff late after',
  'v2.settings.daysSunThu': 'Sunday to Thursday',
  'v2.settings.hoursRange': '{from}–{to}',
  'v2.settings.termRange': '{from} – {to}',

  'v2.settings.alertsTitle': 'Alerts',
  'v2.settings.alertsLead': 'Who hears about what, and how. Each kind can go in-app, by email and to phones.',
  'v2.settings.arrivesRooms': 'Arrives with Rooms. Not running yet.',
  'v2.settings.arrivesPickup': 'Arrives with the pickup door. Not running yet.',
  'v2.settings.ruleAlone': 'Children alone in a room',
  'v2.settings.ruleAloneSub': 'When no teacher is seen for longer than the room allows',
  'v2.settings.ruleUnconf': "Can't confirm a teacher",
  'v2.settings.ruleUnconfSub': 'Someone is in the room but no face is close enough',
  'v2.settings.ruleRatio': 'Below target ratio',
  'v2.settings.ruleRatioSub': "More children per teacher than the room's target",
  'v2.settings.ruleDanger': 'Danger area entered',
  'v2.settings.ruleDangerSub': 'Anyone enters a danger area while it is watched',
  'v2.settings.ruleUnknown': 'Unknown adult at the pickup door',
  'v2.settings.ruleUnknownSub': 'A face that is not on the authorised list',
  'v2.settings.ruleNotauth': 'Child left with an adult not allowed for them',
  'v2.settings.ruleNotauthSub': 'Clear alert to the manager and the room teacher. VisionGuard only reports; the teacher decides.',
  'v2.settings.rulePkunsure': 'Pickup match not sure',
  'v2.settings.rulePkunsureSub': 'Quiet note to the room teacher only, when the face match is low. The parent message waits for her check.',
  'v2.settings.ruleCamera': 'Camera offline',
  'v2.settings.ruleCameraSub': 'A camera stops answering for {minutes} minutes',

  'v2.settings.recipientsTitle': 'Recipients (staff)',
  'v2.settings.recipientsLead': 'Staff who get email alerts, each in their own language.',

  'v2.settings.waTitle': 'Parent messages (WhatsApp)',
  'v2.settings.waLead': 'One message to the parents each time an authorised adult reaches the pickup door.',
  'v2.settings.waStatus': 'Not connected — messages are not sent',
  'v2.settings.waWhy': 'WhatsApp is not connected yet. It needs the nursery’s own sender account, so no parent message is sent from here.',
  'v2.settings.waNote': 'When it is connected: parents don’t need an app. They get the message with their own child’s name, in the language set on their number. They never receive pictures. If the camera is not sure, the message waits until a teacher checks.',

  'v2.settings.reportsTitle': 'Reports',
  'v2.settings.reportsLead': 'Summaries that go out by themselves.',
  'v2.settings.reportsNotice': 'Not running yet: daily and weekly reports arrive later. Nothing is sent from here.',

  'v2.settings.privacyTitle': 'Privacy log',
  'v2.settings.privacyNotice': 'Not running yet: views and downloads of recordings are not logged yet, so there is nothing to show or export.',

  'v2.settings.appearanceTitle': 'Appearance & language',

  'v2.settings.camerasTitle': 'Cameras & recorders',
  'v2.settings.camerasLead': 'Camera sources, the recording rules, remote access and the people-detection setting. Managers only.',
} as const satisfies Record<string, string>;

export type Key = keyof typeof en;

export const ar: Partial<Record<Key, string>> = {
  'v2.settings.title': 'الإعدادات',
  'v2.settings.leadManager': 'اضغط أي قيمة لتغييرها. تُحفظ التغييرات تلقائيًا.',
  'v2.settings.leadTeacher': 'المظهر واللغة لحسابك. تضبط المديرة كل شيء آخر.',

  'v2.settings.profileTitle': 'ملف الحضانة',
  'v2.settings.profileSub': 'اضغط على أي قيمة لتغييرها — تُحفظ التعديلات تلقائيًا.',
  'v2.settings.fieldName': 'اسم الحضانة',
  'v2.settings.fieldHours': 'المواعيد',
  'v2.settings.fieldDays': 'أيام العمل',
  'v2.settings.fieldCalendar': 'التقويم الدراسي',
  'v2.settings.fieldCutoff': 'تأخر العاملين بعد',
  'v2.settings.daysSunThu': 'من الأحد إلى الخميس',

  'v2.settings.alertsTitle': 'التنبيهات',
  'v2.settings.alertsLead': 'من يعلم بماذا، وكيف. كل نوع يمكن أن يصل داخل التطبيق وبالبريد وإلى الهواتف.',
  'v2.settings.arrivesRooms': 'يصل مع الغرف. لا يعمل بعد.',
  'v2.settings.arrivesPickup': 'يصل مع باب الاستلام. لا يعمل بعد.',
  'v2.settings.ruleAlone': 'أطفال بمفردهم في غرفة',
  'v2.settings.ruleAloneSub': 'عندما لا تُرى معلمة لأكثر مما تسمح به الغرفة',
  'v2.settings.ruleUnconf': 'لا يمكن تأكيد وجود معلمة',
  'v2.settings.ruleUnconfSub': 'يوجد شخص في الغرفة لكن لا وجه قريب بما يكفي',
  'v2.settings.ruleRatio': 'أقل من النسبة المستهدفة',
  'v2.settings.ruleRatioSub': 'أطفال لكل معلمة أكثر من المستهدف للغرفة',
  'v2.settings.ruleDanger': 'دخول منطقة خطر',
  'v2.settings.ruleDangerSub': 'دخول أي شخص منطقة خطر أثناء مراقبتها',
  'v2.settings.ruleUnknown': 'شخص بالغ غير معروف عند باب الاستلام',
  'v2.settings.ruleUnknownSub': 'وجه ليس ضمن قائمة المصرّح لهم',
  'v2.settings.ruleNotauth': 'خرج طفل مع بالغ غير مسموح له',
  'v2.settings.ruleNotauthSub': 'تنبيه واضح للمديرة ومعلمة الغرفة. VisionGuard يبلّغ فقط والمعلمة تقرر.',
  'v2.settings.rulePkunsure': 'مطابقة الاستلام غير مؤكدة',
  'v2.settings.rulePkunsureSub': 'تنبيه هادئ لمعلمة الغرفة فقط عندما تكون المطابقة منخفضة. رسالة الوالدين تنتظر تحققها.',
  'v2.settings.ruleCamera': 'توقف كاميرا',
  'v2.settings.ruleCameraSub': 'توقف كاميرا عن الاستجابة لمدة {minutes} دقيقة',

  'v2.settings.recipientsTitle': 'المستلمون (العاملون)',
  'v2.settings.recipientsLead': 'العاملون الذين يتلقون التنبيهات بالبريد، كلٌّ بلغته.',

  'v2.settings.waTitle': 'رسائل الوالدين (واتساب)',
  'v2.settings.waLead': 'رسالة واحدة إلى الوالدين في كل مرة يصل فيها بالغ مصرّح له إلى باب الاستلام.',
  'v2.settings.waStatus': 'غير متصل — لا تُرسل الرسائل',
  'v2.settings.waWhy': 'واتساب غير متصل بعد. يحتاج إلى حساب إرسال خاص بالحضانة، لذلك لا تُرسل أي رسالة للوالدين من هنا.',
  'v2.settings.waNote': 'عند الربط: لا يحتاج الوالدان إلى تطبيق. يتلقيان الرسالة باسم طفلهما وباللغة المحددة لرقمهما. لا يتلقيان أي صور أبدًا. إذا لم تكن الكاميرا متأكدة، تنتظر الرسالة حتى تتحقق المعلمة.',

  'v2.settings.reportsTitle': 'التقارير',
  'v2.settings.reportsLead': 'ملخصات تُرسل تلقائيًا.',
  'v2.settings.reportsNotice': 'لا يعمل بعد: التقارير اليومية والأسبوعية تصل لاحقًا. لا يُرسل شيء من هنا.',

  'v2.settings.privacyTitle': 'سجل الخصوصية',
  'v2.settings.privacyNotice': 'لا يعمل بعد: مشاهدة التسجيلات وتنزيلها لا تُسجَّل بعد، لذلك لا يوجد ما يُعرض أو يُصدَّر.',

  'v2.settings.appearanceTitle': 'المظهر واللغة',

  'v2.settings.camerasTitle': 'الكاميرات والمسجّلات',
  'v2.settings.camerasLead': 'مصادر الكاميرات وقواعد التسجيل والوصول عن بُعد وإعداد كشف الأشخاص. للمديرة فقط.',
};
