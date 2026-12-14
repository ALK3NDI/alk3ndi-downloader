const API_BASE = "https://represents-hawaii-induction-watt.trycloudflare.com";

const $ = (id) => document.getElementById(id);

let currentVideo = null;
let currentGif = null;
let activeSection = "video";

let lang = localStorage.getItem("alk3ndi-language") || "en";

if (!["en", "ar"].includes(lang)) lang = "en";

const words = {
  en: {
    eyebrow: "MULTI-PLATFORM DOWNLOADER",
    headline: 'Your media.<br><span>Ready to save.</span>',
    intro: "Choose what you want to download.",
    videoTab: "Video Downloader",
    gifTab: "GIF Downloader",
    linkLabel: "VIDEO LINK",
    fetch: "Fetch video",
    hint: "Supports public links from many sites. Some platforms may restrict access.",
    qualityLabel: "QUALITY",
    formatLabel: "FORMAT",
    download: "Download video",
    gifLinkLabel: "GIF OR POST LINK",
    fetchGif: "Fetch GIF",
    gifHint: "Paste a public GIF link or a supported social media post.",
    gifFormatLabel: "OUTPUT FORMAT",
    gifDownload: "Download media",
    platforms: "One link · multiple supported platforms",
    legal: "Only download content you own or have permission to save. Respect copyright and each platform’s terms. This tool does not bypass DRM, private accounts, or login restrictions.",
    footer: "Built for simple, responsible downloading.",
    language: "العربية",
    working: "Checking link…",
    downloadWorking: "Preparing download…",
    gifWorking: "Checking GIF link…",
    gifDownloadWorking: "Preparing GIF download…",
    badUrl: "Enter a valid public URL.",
    noApi: "Backend is not connected.",
    genericError: "Could not process this link. The site may be unsupported, private, or temporarily unavailable.",
    best: "Best available",
    original: "Best/original",
    mp4: "MP4",
    gif: "GIF",
    ready: "Video details loaded.",
    gifReady: "Media details loaded.",
    downloadStarted: "Download started.",
    gifDownloadStarted: "Media download started."
  },

  ar: {
    eyebrow: "أداة تحميل من منصات متعددة",
    headline: 'ملفاتك.<br><span>جاهزة للحفظ.</span>',
    intro: "اختر نوع المحتوى الذي تريد تحميله.",
    videoTab: "تحميل الفيديو",
    gifTab: "تحميل GIF",
    linkLabel: "رابط الفيديو",
    fetch: "استخراج الفيديو",
    hint: "يدعم روابط عامة من مواقع عديدة، وقد تفرض بعض المنصات قيودا على الوصول.",
    qualityLabel: "الجودة",
    formatLabel: "الصيغة",
    download: "تحميل الفيديو",
    gifLinkLabel: "رابط GIF أو المنشور",
    fetchGif: "استخراج GIF",
    gifHint: "الصق رابط GIF مباشر أو رابط منشور من منصة مدعومة.",
    gifFormatLabel: "صيغة التحميل",
    gifDownload: "تحميل الملف",
    platforms: "رابط واحد · منصات متعددة مدعومة",
    legal: "حمّل فقط المحتوى الذي تملكه أو لديك إذن بحفظه. احترم حقوق النشر وشروط كل منصة. لا تتجاوز هذه الأداة حماية DRM أو الحسابات الخاصة أو قيود تسجيل الدخول.",
    footer: "مصمم للتحميل البسيط والمسؤول.",
    language: "English",
    working: "جار التحقق من الرابط…",
    downloadWorking: "جار تجهيز التحميل…",
    gifWorking: "جار التحقق من رابط GIF…",
    gifDownloadWorking: "جار تجهيز تحميل الملف…",
    badUrl: "أدخل رابطا عاما وصحيحا.",
    noApi: "الخادم غير مربوط.",
    genericError: "تعذرت معالجة الرابط. قد يكون الموقع غير مدعوم أو المحتوى خاصا أو الخدمة غير متاحة مؤقتا.",
    best: "أفضل جودة متاحة",
    original: "الأفضل / الأصلي",
    mp4: "MP4",
    gif: "GIF",
    ready: "تم استخراج معلومات الفيديو.",
    gifReady: "تم استخراج معلومات الملف.",
    downloadStarted: "بدأ تنزيل الفيديو.",
    gifDownloadStarted: "بدأ تنزيل الملف."
  }
};


// Language
function applyLanguage() {
  const t = words[lang];

  document.documentElement.lang = lang;
  document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";

  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.dataset.i18n;

    if (t[key]) {
      el.innerHTML = t[key];
    }
  });

  $("languageToggle").textContent = t.language;

  const quality = $("quality");
  if (quality.options.length > 0) {
    const bestOption = [...quality.options].find(o => o.value === "best");
    if (bestOption) bestOption.textContent = t.best;
  }

  const format = $("format");
  if (format.options.length > 1) {
    format.options[1].textContent = t.original;
  }

  $("gifFormat").options[0].textContent = t.gif;
  $("gifFormat").options[1].textContent = t.mp4;
}


// URL validation
function validUrl(value) {
  try {
    const u = new URL(value);
    return ["http:", "https:"].includes(u.protocol) &&
      u.hostname.includes(".");
  } catch {
    return false;
  }
}


// Status helpers
function setStatus(id, message, type = "") {
  const el = $(id);
  el.textContent = message;
  el.className = `status ${type}`;
}

function resetVideoResult() {
  $("result").hidden = true;
  currentVideo = null;
}

function resetGifResult() {
  $("gifResult").hidden = true;
  currentGif = null;
}


// Section navigation
function switchSection(section) {
  activeSection = section;

  const isVideo = section === "video";

  $("videoSection").hidden = !isVideo;
  $("gifSection").hidden = isVideo;

  $("videoTab").classList.toggle("active", isVideo);
  $("gifTab").classList.toggle("active", !isVideo);

  $("videoTab").setAttribute("aria-pressed", String(isVideo));
  $("gifTab").setAttribute("aria-pressed", String(!isVideo));

  resetVideoResult();
  resetGifResult();

  setStatus("status", "");
  setStatus("gifStatus", "");
}


// Download helper
async function saveResponse(response, fallbackName) {
  const blob = await response.blob();

  const disposition = response.headers.get("Content-Disposition") || "";

  const match = disposition.match(
    /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i
  );

  let filename = fallbackName;

  if (match) {
    try {
      filename = decodeURIComponent(match[1] || match[2]);
    } catch {
      filename = match[1] || match[2] || fallbackName;
    }
  }

  const objectUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");

  a.href = objectUrl;
  a.download = filename;

  document.body.appendChild(a);
  a.click();
  a.remove();

  setTimeout(() => URL.revokeObjectURL(objectUrl), 60000);
}
