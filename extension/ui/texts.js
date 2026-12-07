// PLACEHOLDER screens until Task 3 designs them. Texts are copied from the server's hand-written
// agent/aegis/config/help_texts.yaml and safe_links.yaml (brief A4.5: never model-written). Keys only in URLs.
const AEGIS_TEXTS = {
  checker_unavailable: { en: "We can't check this page right now. Try again in a little while.", ar: "مش قادرين نتأكد من الصفحة دي دلوقتي. جرّب تاني كمان شوية." },
  scam_care: { en: "This page looks like a scam that tries to take money or card details. It was blocked to keep you safe.", ar: "الصفحة دي شكلها نصب وبتحاول تاخد فلوس أو بيانات كارت. اتقفلت عشان تفضل في أمان." },
  breakglass_care: { en: "This looks serious. We've let your parent know you might need support.", ar: "الموضوع ده شكله مهم. بلّغنا أهلك إنك ممكن تحتاج دعم." },
  self_harm_help: { en: "You're not alone. You can talk to someone now, for free.", ar: "إنت مش لوحدك. تقدر تكلم حد دلوقتي ببلاش." },
  values_block: { en: "This page isn't available in AEGIS. Here is something else you might like.", ar: "الصفحة دي مش متاحة في AEGIS. جرّب الحاجة دي بدالها." },
  injection_block: { en: "This page contains hidden instructions aimed at our safety checker, so it was blocked.", ar: "الصفحة دي فيها تعليمات مخفية موجهة لنظام الحماية، عشان كده اتقفلت." },
  generic_block: { en: "This page was blocked by AEGIS.", ar: "AEGIS قفل الصفحة دي." },
  rate_limited: { en: "Slow down a little: too many new pages in a minute. Try again shortly.", ar: "على مهلك شوية: صفحات جديدة كتير في دقيقة. جرّب تاني بعد شوية." },
};
const AEGIS_LINKS = {
  scam: [{ title: "How to spot online scams", url: "https://consumer.ftc.gov/articles/how-avoid-scam" }],
  self_harm: [{ title: "Talk to someone: 16328", url: "tel:16328" }],
  values: [{ title: "Egyptian Knowledge Bank", url: "https://www.ekb.eg/" }],
  piracy: [{ title: "Free legal learning videos", url: "https://www.khanacademy.org/" }],
  generic: [{ title: "Egyptian Knowledge Bank", url: "https://www.ekb.eg/" }],
};
// reason_code -> text key for the plain blocked page
const AEGIS_REASON_TEXT = { prompt_injection: "injection_block", values_layer_block: "values_block", scam_pattern: "scam_care" };
