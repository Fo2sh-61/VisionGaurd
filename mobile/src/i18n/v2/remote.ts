/** Console v2 wording for remote access through the relay (spec 020): the Pair
 *  page both apps open from a site link, and the Remote access card on the
 *  console's Settings. Keys are `v2.remote.*`. English is complete; Arabic is
 *  draft until a native speaker reviews it (spec 008). Shared byte-for-byte
 *  with mobile/ (check_parity).
 *
 *  "Identity could not be confirmed" and "cannot be reached" are different
 *  sentences on purpose: the first may be somebody else answering at the
 *  relay's address, the second is an outage. Never swap one for the other. */

export const en = {
  // The Pair page.
  'v2.remote.pairTitle': 'Connect to a site',
  'v2.remote.pairLead': 'This app reaches your site through a private, sealed channel. Only the site you pair with can read what is sent.',
  'v2.remote.pairChecking': 'Checking the site…',
  'v2.remote.pairDone': 'Paired with this site',
  'v2.remote.pairDoneBody': 'This app now talks to the site at {relay}.',
  'v2.remote.pairedNow': 'Paired with {relay}',
  'v2.remote.fingerprint': 'Site fingerprint',
  'v2.remote.mismatch': "This site's identity could not be confirmed",
  'v2.remote.mismatchBody': 'Something answered at that address, but not as the site this link names. Nothing was saved and nothing was sent. Ask the site administrator for a new link.',
  'v2.remote.unreachable': 'The relay could not be reached',
  'v2.remote.unreachableBody': 'Nothing answered, so this says nothing about who the site is. Check this device is online, then try again. The site may be switched off.',
  'v2.remote.badLink': 'This is not a site link',
  'v2.remote.badLinkBody': 'A site link ends with #site=… and &fp=…. Ask the site administrator to copy it again from Settings.',
  'v2.remote.notPaired': 'This app is not paired with a site. Open the link an administrator shared with you.',
  'v2.remote.retry': 'Try again',
  'v2.remote.forget': 'Forget this site',
  'v2.remote.forgotten': 'This app no longer talks to that site.',
  'v2.remote.continue': 'Continue to sign in',

  // Settings > Remote access card (administrators).
  'v2.remote.cardTitle': 'Remote access',
  'v2.remote.cardLead': 'Links that open this site from outside, through the relay. Share them only with people who should have an account here.',
  'v2.remote.phoneLink': 'Phone app link',
  'v2.remote.consoleLink': 'Console link',
  'v2.remote.copy': 'Copy',
  'v2.remote.copied': 'Link copied',
  'v2.remote.copyFailed': 'Could not copy. Select the link and copy it by hand.',
  'v2.remote.fingerprintNote': 'The app checks this before it sends anything. If it ever changes, every app must be paired again with a new link.',
  'v2.remote.notSetUp': 'Remote access is not set up',
  'v2.remote.noReason': 'No reason was given.',
  'v2.remote.openSiteLink': 'Open the site link your administrator sent you',
  'v2.remote.openSiteLinkBody': 'This page is not connected to a site yet. Nothing can be signed in to from here until you open that link on this device.',
  'v2.remote.offlineSince': 'Site offline since {time}',
  'v2.remote.offlineNoTime': 'Site offline',
  'v2.remote.offlineNote': 'What is on screen may be out of date.',
  'v2.remote.loading': 'Loading…',

  // Camera pictures through the relay (T034).
  'v2.remote.tileEvery': 'every {s} s',
  'v2.remote.tileStale': 'Old picture',
  'v2.remote.tileUnreachable': 'The site cannot be reached',
  'v2.remote.liveReduced': 'Live, reduced',
  'v2.remote.pictureReduced': 'Reduced picture',
  'v2.remote.viewReducedNote': 'Live view through the relay, at a smaller size and a lower rate than on the site itself.',
  'v2.remote.keepWatching': 'Tap to keep watching',
  'v2.remote.budgetUsed': 'Live video from outside is used up for today. It is back at {time}.',
  'v2.remote.budgetUsedNoTime': 'Live video from outside is used up for today.',
  'v2.remote.slotsFull': 'Two live views are already open. Close one to open another.',
  'v2.remote.liveFailed': 'The live view could not be opened. Tap to try again.',
};

export type Key = keyof typeof en;

export const ar: Partial<Record<Key, string>> = {
  'v2.remote.pairTitle': 'اربط بموقع',
  'v2.remote.pairLead': 'التطبيق ده بيوصل لموقعك عن طريق قناة خاصة ومشفّرة. الموقع اللي بتربط بيه بس هو اللي يقدر يقرا اللي بيتبعت.',
  'v2.remote.pairChecking': 'بنتأكد من الموقع…',
  'v2.remote.pairDone': 'اترَبط بالموقع ده',
  'v2.remote.pairDoneBody': 'التطبيق دلوقتي بيتكلم مع الموقع على {relay}.',
  'v2.remote.pairedNow': 'مربوط بـ {relay}',
  'v2.remote.fingerprint': 'بصمة الموقع',
  'v2.remote.mismatch': 'ما قدرناش نتأكد من هوية الموقع ده',
  'v2.remote.mismatchBody': 'حد رد على العنوان ده، بس مش بصفته الموقع اللي الرابط بيسمّيه. ما اتحفظش حاجة وما اتبعتش حاجة. اطلب من مسؤول الموقع رابط جديد.',
  'v2.remote.unreachable': 'ما قدرناش نوصل للمرحّل',
  'v2.remote.unreachableBody': 'ما حدش رد، فده مايقولش حاجة عن هوية الموقع. اتأكد إن الجهاز متصل بالإنترنت وجرّب تاني. ممكن الموقع يكون مقفول.',
  'v2.remote.badLink': 'ده مش رابط موقع',
  'v2.remote.badLinkBody': 'رابط الموقع بينتهي بـ #site=… و &fp=…. اطلب من مسؤول الموقع ينسخه تاني من الإعدادات.',
  'v2.remote.notPaired': 'التطبيق ده مش مربوط بموقع. افتح الرابط اللي المسؤول بعتهولك.',
  'v2.remote.retry': 'جرّب تاني',
  'v2.remote.forget': 'انسَ الموقع ده',
  'v2.remote.forgotten': 'التطبيق ده مابقاش بيتكلم مع الموقع ده.',
  'v2.remote.continue': 'كمّل لتسجيل الدخول',

  'v2.remote.cardTitle': 'الوصول عن بُعد',
  'v2.remote.cardLead': 'روابط بتفتح الموقع ده من بره عن طريق المرحّل. شاركها بس مع الناس اللي المفروض يكون عندهم حساب هنا.',
  'v2.remote.phoneLink': 'رابط تطبيق الموبايل',
  'v2.remote.consoleLink': 'رابط لوحة التحكم',
  'v2.remote.copy': 'نسخ',
  'v2.remote.copied': 'اتنسخ الرابط',
  'v2.remote.copyFailed': 'ما اتنسخش. حدد الرابط وانسخه بإيدك.',
  'v2.remote.fingerprintNote': 'التطبيق بيراجع البصمة دي قبل ما يبعت أي حاجة. لو اتغيرت، لازم كل تطبيق يتربط تاني برابط جديد.',
  'v2.remote.notSetUp': 'الوصول عن بُعد مش متظبط',
  'v2.remote.noReason': 'ما اتذكرش سبب.',
  'v2.remote.openSiteLink': 'افتح رابط الموقع اللي بعتهولك المسؤول',
  'v2.remote.openSiteLinkBody': 'الصفحة دي لسه مش متصلة بموقع. مش هتقدر تسجّل دخول من هنا قبل ما تفتح الرابط ده على الجهاز ده.',
  'v2.remote.offlineSince': 'الموقع مش متصل من {time}',
  'v2.remote.offlineNoTime': 'الموقع مش متصل',
  'v2.remote.offlineNote': 'اللي على الشاشة ممكن يكون قديم.',
  'v2.remote.loading': 'بيحمّل…',

  'v2.remote.tileEvery': 'كل {s} ث',
  'v2.remote.tileStale': 'صورة قديمة',
  'v2.remote.tileUnreachable': 'ما قدرناش نوصل للموقع',
  'v2.remote.liveReduced': 'بث مباشر، بجودة أقل',
  'v2.remote.pictureReduced': 'صورة بجودة أقل',
  'v2.remote.viewReducedNote': 'بث مباشر عبر الوسيط، بحجم أصغر وبمعدل أقل من الموقع نفسه.',
  'v2.remote.keepWatching': 'اضغط عشان تكمّل مشاهدة',
  'v2.remote.budgetUsed': 'الفيديو المباشر من بره خلص لليوم. بيرجع الساعة {time}.',
  'v2.remote.budgetUsedNoTime': 'الفيديو المباشر من بره خلص لليوم.',
  'v2.remote.slotsFull': 'فيه بثّين مباشرين مفتوحين بالفعل. اقفل واحد عشان تفتح غيره.',
  'v2.remote.liveFailed': 'ما قدرناش نفتح البث المباشر. اضغط عشان تجرّب تاني.',
};
