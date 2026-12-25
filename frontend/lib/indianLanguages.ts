export interface IndianLanguageOption {
  code: string;
  name: string;
  nativeName: string;
  region: string;
  confirmTitle: string;
  confirmMessage: string;
}

export const INDIAN_LANGUAGES: IndianLanguageOption[] = [
  {
    code: "en",
    name: "English",
    nativeName: "English",
    region: "Pan-India",
    confirmTitle: "Language Changed to English",
    confirmMessage: "The entire MedNexora website, menus, hospital booking, and AI assistant are now in English.",
  },
  {
    code: "hi",
    name: "Hindi",
    nativeName: "हिन्दी",
    region: "North & Central India",
    confirmTitle: "भाषा हिन्दी में बदल दी गई है",
    confirmMessage: "पूरा MedNexora ऐप, मेनू, अस्पताल बुकिंग और AI सहायता अब सरल हिन्दी में दिखाई देगी।",
  },
  {
    code: "te",
    name: "Telugu",
    nativeName: "తెలుగు",
    region: "Andhra Pradesh & Telangana",
    confirmTitle: "భాష తెలుగులోకి మార్చబడింది",
    confirmMessage: "మొత్తం MedNexora యాప్, మెనూలు, ఆసుపత్రి బుకింగ్ మరియు AI సహాయం ఇప్పుడు తెలుగులో కనిపిస్తాయి.",
  },
  {
    code: "ta",
    name: "Tamil",
    nativeName: "தமிழ்",
    region: "Tamil Nadu & Puducherry",
    confirmTitle: "மொழி தமிழுக்கு மாற்றப்பட்டது",
    confirmMessage: "முழு MedNexora செயலி, மெனுக்கள், மருத்துவமனை முன்பதிவு மற்றும் AI உதவி இப்போது எளிய தமிழில் காட்டப்படும்.",
  },
  {
    code: "kn",
    name: "Kannada",
    nativeName: "ಕನ್ನಡ",
    region: "Karnataka",
    confirmTitle: "ಭಾಷೆಯನ್ನು ಕನ್ನಡಕ್ಕೆ ಬದಲಾಯಿಸಲಾಗಿದೆ",
    confirmMessage: "ಸಂಪೂರ್ಣ MedNexora ಆ್ಯಪ್, ಮೆನುಗಳು, ಆಸ್ಪತ್ರೆ ಬುಕಿಂಗ್ ಮತ್ತು AI ಸಹಾಯ ಈಗ ಕನ್ನಡದಲ್ಲಿ ಕಾಣಿಸುತ್ತದೆ.",
  },
  {
    code: "ml",
    name: "Malayalam",
    nativeName: "മലയാളം",
    region: "Kerala & Lakshadweep",
    confirmTitle: "ഭാഷ മലയാളത്തിലേക്ക് മാറ്റി",
    confirmMessage: "മുഴുവൻ MedNexora ആപ്പും മെനുകളും ആശുപത്രി ബുക്കിംഗും AI സഹായവും ഇപ്പോൾ മലയാളത്തിൽ ലഭ്യമാണ്.",
  },
  {
    code: "mr",
    name: "Marathi",
    nativeName: "मराठी",
    region: "Maharashtra & Goa",
    confirmTitle: "भाषा मराठीत बदलली आहे",
    confirmMessage: "संपूर्ण MedNexora अ‍ॅप, मेनू, रुग्णालय बुकिंग आणि AI मदत आता सोप्या मराठीत दिसेल.",
  },
  {
    code: "bn",
    name: "Bengali",
    nativeName: "বাংলা",
    region: "West Bengal & Tripura",
    confirmTitle: "ভাষা বাংলায় পরিবর্তন করা হয়েছে",
    confirmMessage: "সম্পূর্ণ MedNexora অ্যাপ, মেনু, হাসপাতাল বুকিং এবং AI সহায়তা এখন সহজ বাংলায় দেখানো হবে।",
  },
  {
    code: "gu",
    name: "Gujarati",
    nativeName: "ગુજરાતી",
    region: "Gujarat",
    confirmTitle: "ભાષા ગુજરાતીમાં બદલાઈ ગઈ છે",
    confirmMessage: "સમગ્ર MedNexora એપ, મેનૂ, હોસ્પિટલ બુકિંગ અને AI સહાય હવે સરળ ગુજરાતીમાં દેખાશે.",
  },
  {
    code: "pa",
    name: "Punjabi",
    nativeName: "ਪੰਜਾਬੀ",
    region: "Punjab & Chandigarh",
    confirmTitle: "ਭਾਸ਼ਾ ਪੰਜਾਬੀ ਵਿੱਚ ਬਦਲ ਦਿੱਤੀ ਗਈ ਹੈ",
    confirmMessage: "ਪੂਰਾ MedNexora ਐਪ, ਮੀਨੂ, ਹਸਪਤਾਲ ਬੁਕਿੰਗ ਅਤੇ AI ਸਹਾਇਤਾ ਹੁਣ ਪੰਜਾਬੀ ਵਿੱਚ ਦਿਖਾਈ ਦੇਵੇਗੀ।",
  },
  {
    code: "or",
    name: "Odia",
    nativeName: "ଓଡ଼ିଆ",
    region: "Odisha",
    confirmTitle: "ଭାଷା ଓଡ଼ିଆକୁ ପରିବର୍ତ୍ତନ କରାଯାଇଛି",
    confirmMessage: "ସମ୍ପୂର୍ଣ୍ଣ MedNexora ଆପ୍, ମେନୁ, ହସ୍ପିଟାଲ୍ ବୁକିଂ ଏବଂ AI ସହାୟତା ଏବେ ଓଡ଼ିଆରେ ଦେଖାଯିବ।",
  },
  {
    code: "as",
    name: "Assamese",
    nativeName: "অসমীয়া",
    region: "Assam",
    confirmTitle: "ভাষা অসমীয়ালৈ সলনি কৰা হৈছে",
    confirmMessage: "সম্পূৰ্ণ MedNexora এপ, মেনু, চিকিৎসালয় বুকিং আৰু AI সহায় এতিয়া অসমীয়াত উপলব্ধ।",
  },
  {
    code: "ur",
    name: "Urdu",
    nativeName: "اردو",
    region: "Pan-India",
    confirmTitle: "زبان اردو میں تبدیل کر دی گئی ہے",
    confirmMessage: "مکمل MedNexora ایپ، مینو، ہسپتال بکنگ اور AI رہنمائی اب آسان اردو میں نظر آئے گی۔",
  },
  {
    code: "kok",
    name: "Konkani",
    nativeName: "कोंकणी",
    region: "Goa & Coastal Karnataka",
    confirmTitle: "भास कोंकणींत बदलल्या",
    confirmMessage: "सगळें MedNexora अ‍ॅप, मेन्यू, हॉस्पिटल बुकिंग आनी AI मदत आतां कोंकणींत दिसतलें.",
  },
  {
    code: "mni",
    name: "Manipuri",
    nativeName: "মৈতৈলোন্",
    region: "Manipur",
    confirmTitle: "লোন মৈতৈলোন্দা হোংদোক্লে",
    confirmMessage: "MedNexora গী মেনু, হোস্পিতাল বুকিং অমসুং AI মতেং পুম্নমক হৌজিক মৈতৈলোন্দা উবা ফংগনি।",
  },
  {
    code: "ne",
    name: "Nepali",
    nativeName: "नेपाली",
    region: "Sikkim & Darjeeling",
    confirmTitle: "भाषा नेपालीमा परिवर्तन गरियो",
    confirmMessage: "सम्पूर्ण MedNexora एप, मेनु, अस्पताल बुकिङ र AI सहायता अब सरल नेपालीमा देखिनेछ।",
  },
  {
    code: "sa",
    name: "Sanskrit",
    nativeName: "संस्कृतम्",
    region: "Classical India",
    confirmTitle: "भाषा संस्कृतं प्रति परिवर्तिता",
    confirmMessage: "संपूर्णं MedNexora अनुप्रयोगं चिकित्सालय-व्यवस्था च अधुना संस्कृतेन दृश्यते।",
  },
  {
    code: "sd",
    name: "Sindhi",
    nativeName: "سنڌي",
    region: "Gujarat & Maharashtra",
    confirmTitle: "ٻولي سنڌي ۾ تبديل ڪئي وئي آهي",
    confirmMessage: "سڄو MedNexora ائپ، مينو، اسپتال بڪنگ ۽ AI مدد هاڻي سنڌي ۾ نظر ايندي.",
  },
  {
    code: "ks",
    name: "Kashmiri",
    nativeName: "کٲشُر",
    region: "Jammu & Kashmir",
    confirmTitle: "زبان آیہِ کٲشُرِس مَنٛز بَدلاونہٕ",
    confirmMessage: "مُکَمَل MedNexora ایپ تہٕ ہسپتال بُکِنٛگ چھُ وۄنؠ کٲشُرِس مَنٛز دٔستِیاب۔",
  },
  {
    code: "doi",
    name: "Dogri",
    nativeName: "डोगरी",
    region: "Jammu & Himachal",
    confirmTitle: "भाशा डोगरी च बदली गेई ऐ",
    confirmMessage: "सारा MedNexora ऐप, अस्पताल बुकिंग ते AI मदद हून डोगरी च दिखोग।",
  },
  {
    code: "mai",
    name: "Maithili",
    nativeName: "मैथिली",
    region: "Bihar & Jharkhand",
    confirmTitle: "भाषा मैथिली मे बदलि देल गेल अछि",
    confirmMessage: "सम्पूर्ण MedNexora ऐप, मेन्यू, अस्पताल बुकिंग आ AI सहायता आब मैथिली मे देखायब।",
  },
  {
    code: "sat",
    name: "Santali",
    nativeName: "ᱥᱟᱱᱛᱟᱲᱤ",
    region: "Jharkhand, Odisha & Bengal",
    confirmTitle: "ᱯᱟᱹᱨᱥᱤ ᱥᱟᱱᱛᱟᱲᱤ ᱛᱮ ᱵᱚᱫᱚᱞ ᱮᱱᱟ",
    confirmMessage: "MedNexora ᱮᱯ, ᱟᱥᱯᱟᱛᱟᱞ ᱵᱩᱠᱤᱝ ᱟᱨ AI ᱜᱚᱲᱚ ᱱᱤᱛᱚᱜ ᱥᱟᱱᱛᱟᱲᱤ ᱛᱮ ᱧᱮᱞᱚᱜᱼᱟ᱾",
  },
  {
    code: "brx",
    name: "Bodo",
    nativeName: "बर'",
    region: "Assam (Bodoland)",
    confirmTitle: "रावखौ बर'आव सोलायबाय",
    confirmMessage: "गासै MedNexora एप, मेनु, हस्पिटाल बुकिं आरो AI हेफाजाब दानिया बर' रावाव नुजागोन।",
  },
  {
    code: "bho",
    name: "Bhojpuri",
    nativeName: "भोजपुरी",
    region: "Uttar Pradesh & Bihar",
    confirmTitle: "भाषा भोजपुरी में बदल गइल बा",
    confirmMessage: "पूरा MedNexora ऐप, मेनू, अस्पताल बुकिंग आ AI मदद अब भोजपुरी में लउकी।",
  },
  {
    code: "raj",
    name: "Rajasthani",
    nativeName: "राजस्थानी",
    region: "Rajasthan",
    confirmTitle: "भासा राजस्थानी में बदलगी है",
    confirmMessage: "सगळो MedNexora ऐप, मेन्यू, अस्पताल बुकिंग अर AI मदद अबै राजस्थानी में दिखेला।",
  },
  {
    code: "bgc",
    name: "Haryanvi",
    nativeName: "हरियाणवी",
    region: "Haryana",
    confirmTitle: "बोली हरियाणवी में बदल दी गई सै",
    confirmMessage: "सारा MedNexora ऐप, अस्पताल बुकिंग अर AI मदद इब हरियाणवी में दिखेगा।",
  },
  {
    code: "hne",
    name: "Chhattisgarhi",
    nativeName: "छत्तीसगढ़ी",
    region: "Chhattisgarh",
    confirmTitle: "भाखा छत्तीसगढ़ी म बदल गे हे",
    confirmMessage: "जम्मो MedNexora ऐप, अस्पताल बुकिंग अउ AI मदद अब छत्तीसगढ़ी म दिखही।",
  },
  {
    code: "tcy",
    name: "Tulu",
    nativeName: "ತುಳು",
    region: "Coastal Karnataka & Kerala",
    confirmTitle: "ಭಾಸೆ ತುಳುಕು ಬದಲಾವಣೆ ಆತ್ಂಡ್",
    confirmMessage: "ಪೂರ MedNexora ಆ್ಯಪ್, ಆಸ್ಪತ್ರೆ ಬುಕಿಂಗ್ ಬೊಕ್ಕ AI ಸಹಾಯ ಇತ್ತೆ ತುಳುಟು ತೋಜುಂಡು.",
  },
  {
    code: "lus",
    name: "Mizo",
    nativeName: "Mizo ṭawng",
    region: "Mizoram",
    confirmTitle: "Ṭawng chu Mizo ṭawngah thlak a ni",
    confirmMessage: "MedNexora app, damdawi in booking leh AI puihna zawng zawng chu Mizo ṭawngin a lang tawh ang.",
  },
];

const STORAGE_KEY = "mednexora_ai_language";

export function getLanguageMeta(code?: string | null): IndianLanguageOption {
  const cleaned = (code || "").trim().toLowerCase();
  return INDIAN_LANGUAGES.find((l) => l.code === cleaned) || INDIAN_LANGUAGES[0];
}

export function getStoredAILanguage(): string {
  if (typeof window === "undefined") return "en";
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved && INDIAN_LANGUAGES.some((l) => l.code === saved)) {
      return saved;
    }
  } catch {
    // ignore storage restrictions
  }
  return "en";
}

export function setStoredAILanguage(code: string): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, code);
  } catch {
    // ignore storage restrictions
  }
}
