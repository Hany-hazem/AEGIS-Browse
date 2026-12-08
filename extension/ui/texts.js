// Shared hand-written teen-facing copy & safe links (synced with agent/aegis/config/help_texts.yaml & safe_links.yaml).
// Never model-written; keys only are passed in URLs (no blocked site address ever enters a URL or UI).
const AEGIS_TEXTS = {
  checker_unavailable: {
    en: "We can't check this page right now. Try again in a little while.",
    ar: "مش قادرين نتأكد من الصفحة دي دلوقتي. جرّب تاني كمان شوية.",
  },
  scam_care: {
    en: "This page looks like a scam that tries to take money or card details. It was blocked to keep you safe.",
    ar: "الصفحة دي شكلها نصب وبتحاول تاخد فلوس أو بيانات كارت. اتقفلت عشان تفضل في أمان.",
  },
  breakglass_care: {
    en: "This looks serious. We've let your parent know you might need support.",
    ar: "الموضوع ده شكله مهم. بلّغنا أهلك إنك ممكن تحتاج دعم.",
  },
  self_harm_help: {
    en: "You're not alone. You can talk to someone now, for free.",
    ar: "إنت مش لوحدك. تقدر تكلم حد دلوقتي ببلاش.",
  },
  values_block: {
    en: "This page isn't available in AEGIS. Here is something else you might like.",
    ar: "الصفحة دي مش متاحة في AEGIS. جرّب الحاجة دي بدالها.",
  },
  injection_block: {
    en: "This page contains hidden instructions aimed at our safety checker, so it was blocked.",
    ar: "الصفحة دي فيها تعليمات مخفية موجهة لنظام الحماية، عشان كده اتقفلت.",
  },
  generic_block: {
    en: "This page was blocked by AEGIS.",
    ar: "AEGIS قفل الصفحة دي.",
  },
  list_block: {
    en: "This site is on AEGIS's safety blocklist, so it wasn't opened.",
    ar: "الموقع ده موجود في قائمة الحظر الآمنة في AEGIS، عشان كده ما اتفتحش.",
  },
  rate_limited: {
    en: "Slow down a little: too many new pages in a minute. Try again shortly.",
    ar: "على مهلك شوية: صفحات جديدة كتير في دقيقة. جرّب تاني بعد شوية.",
  },
};

const AEGIS_LIST_CATEGORY_NOTES = {
  gambling: { en: "Blocked category: gambling", ar: "السبب: مواقع المراهنات محظورة" },
  phishing: { en: "Blocked category: phishing or unsafe link", ar: "السبب: رابط تصيّد أو موقع غير آمن" },
  alcohol: { en: "Blocked category: alcohol", ar: "السبب: محتوى خاص بالكحوليات" },
  drugs: { en: "Blocked category: drugs", ar: "السبب: محتوى خاص بالمخدرات" },
  dating: { en: "Blocked category: dating", ar: "السبب: مواقع التعارف" },
  adult: { en: "Blocked category: adult content", ar: "السبب: محتوى للبالغين" },
  sexual: { en: "Blocked category: adult content", ar: "السبب: محتوى للبالغين" },
  immodest: { en: "Blocked category: family values filter", ar: "السبب: فلتر القيم العائلية" },
};

const AEGIS_LINKS = {
  scam: [
    {
      title: "How to spot online scams",
      titleAr: "إزاي تكتشف النصب أونلاين",
      url: "https://consumer.ftc.gov/articles/how-avoid-scam",
    },
  ],
  self_harm: [
    {
      title: "Talk to someone: 16328",
      titleAr: "كلّم حد دلوقتي: 16328",
      url: "tel:16328",
    },
  ],
  values: [
    {
      title: "Egyptian Knowledge Bank",
      titleAr: "بنك المعرفة المصري",
      url: "https://www.ekb.eg/",
    },
  ],
  piracy: [
    {
      title: "Free legal learning videos",
      titleAr: "دروس تعليمية مجانية وقانونية",
      url: "https://www.khanacademy.org/",
    },
  ],
  generic: [
    {
      title: "Egyptian Knowledge Bank",
      titleAr: "بنك المعرفة المصري",
      url: "https://www.ekb.eg/",
    },
  ],
};

// reason_code -> text key for the blocked page
const AEGIS_REASON_TEXT = {
  prompt_injection: "injection_block",
  values_layer_block: "values_block",
  scam_pattern: "scam_care",
  list_block: "list_block",
};

const AEGIS_HOTLINE_LABELS = {
  "16328": { en: "Mental Health Support (Free)", ar: "خط الدعم النفسي (مجاني)" },
  "16000": { en: "Child Helpline Egypt (Free)", ar: "خط نجدة الطفل (مجاني)" },
};

const AEGIS_STUDY_LINKS = [
  {
    id: "ekb",
    title: "Egyptian Knowledge Bank",
    titleAr: "بنك المعرفة المصري",
    desc: "Courses, research, and school curricula",
    descAr: "مناهج دراسية ومصادر تعليمية موثوقة",
    domain: "ekb.eg",
    url: "https://www.ekb.eg/",
  },
  {
    id: "classroom",
    title: "Google Classroom",
    titleAr: "فصول جوجل الدراسية",
    desc: "Assignments and class announcements",
    descAr: "الواجبات والمهام مع مدرستك",
    domain: "classroom.google.com",
    url: "https://classroom.google.com/",
  },
  {
    id: "khan",
    title: "Khan Academy",
    titleAr: "أكاديمية خان",
    desc: "Math, science, and computing lessons",
    descAr: "دروس رياضيات وعلوم وبرمجة مجانية",
    domain: "khanacademy.org",
    url: "https://www.khanacademy.org/",
  },
  {
    id: "moe",
    title: "Ministry of Education",
    titleAr: "وزارة التربية والتعليم",
    desc: "Official Egyptian school portal",
    descAr: "البوابة الرسمية للمدارس والامتحانات",
    domain: "moe.gov.eg",
    url: "https://moe.gov.eg/",
  },
];
