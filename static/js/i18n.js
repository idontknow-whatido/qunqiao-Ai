/* ============================================================
   均穚 AI —— 前端 i18n 引擎
   - 語言清單（與後端 i18n.py 保持一致）
   - 英文字典內嵌當 fallback（任何語言載入失敗都退回英文）
   - t(key, vars) 取翻譯；applyLang() 切換介面 + RTL
   - 頂部語言下拉選單由 buildSelector() 產生
   ============================================================ */
(function () {
  'use strict';

  window.I18N_DICT = window.I18N_DICT || {};

  /* 語言清單：code, native（母語名）, english, rtl */
  var LANGS = [
    ['en', 'English', 'English', false],
    ['zh', '简体中文', 'Simplified Chinese', false],
    ['zh-TW', '繁體中文', 'Traditional Chinese', false],
    ['es', 'Español', 'Spanish', false],
    ['fr', 'Français', 'French', false],
    ['ar', 'العربية', 'Arabic', true],
    ['ru', 'Русский', 'Russian', false],
    ['de', 'Deutsch', 'German', false],
    ['ja', '日本語', 'Japanese', false],
    ['pt', 'Português', 'Portuguese', false],
    ['ko', '한국어', 'Korean', false],
    ['it', 'Italiano', 'Italian', false],
    ['hi', 'हिन्दी', 'Hindi', false],
    ['id', 'Bahasa Indonesia', 'Indonesian', false],
    ['vi', 'Tiếng Việt', 'Vietnamese', false],
    ['th', 'ไทย', 'Thai', false],
    ['tr', 'Türkçe', 'Turkish', false],
    ['pl', 'Polski', 'Polish', false],
    ['nl', 'Nederlands', 'Dutch', false],
    ['sv', 'Svenska', 'Swedish', false],
    ['da', 'Dansk', 'Danish', false],
    ['no', 'Norsk', 'Norwegian', false],
    ['fi', 'Suomi', 'Finnish', false],
    ['cs', 'Čeština', 'Czech', false],
    ['el', 'Ελληνικά', 'Greek', false],
    ['ro', 'Română', 'Romanian', false],
    ['hu', 'Magyar', 'Hungarian', false],
    ['he', 'עברית', 'Hebrew', true],
    ['bn', 'বাংলা', 'Bengali', false],
    ['ur', 'اردو', 'Urdu', true],
    ['ms', 'Bahasa Melayu', 'Malay', false],
    ['tl', 'Tagalog', 'Tagalog', false]
  ];

  var EN = {
    "nav.students": "Students",
    "nav.teachers": "Teachers",
    "nav.insights": "Insights",
    "nav.language": "Language",
    "nav.localization": "Localization settings",
    "nav.theme": "Toggle light/dark mode",
    "nav.lightMode": "Switch to light mode",
    "nav.darkMode": "Switch to dark mode",
    "nav.openMenu": "Open menu",
    "nav.closeMenu": "Close menu",
    "nav.close": "Close",
    "auth.title": "Teacher account",
    "auth.subtitle": "Log in or register to access teacher tools.",
    "auth.username": "Username",
    "auth.password": "Password",
    "auth.login": "Log in",
    "auth.loggingIn": "Logging in…",
    "auth.register": "Register",
    "auth.name": "Display name (optional)",
    "auth.registering": "Creating account…",
    "auth.wrong": "Incorrect username or password.",
    "auth.required": "Please enter both username and password.",
    "auth.usernameTaken": "This username is already taken.",
    "auth.logout": "Log out",
    "footer.tagline": "Inclusive AI education platform for low-resource regions",
    "footer.tags": "Low cost · Low data · Mobile-first · Localized",
    "loc.title": "Localization settings",
    "loc.desc": "After you save, AI materials, question generation, translation and chat will adjust wording and real-life examples accordingly.",
    "loc.region": "Region",
    "loc.language": "Language",
    "loc.grade": "Grade",
    "loc.network": "Power / network",
    "loc.any": "Any",
    "loc.mountainous": "Mountainous area",
    "loc.rural": "Rural area",
    "loc.remote": "Remote area",
    "loc.ruralAsia": "Rural Asia",
    "loc.remoteAfrica": "Remote Africa",
    "loc.limitedInternet": "Areas with limited internet",
    "loc.primary": "Primary",
    "loc.junior": "Junior High",
    "loc.senior": "Senior High",
    "loc.stable": "Stable",
    "loc.unstable": "Unstable",
    "loc.lowData": "Low data",
    "loc.eduSystem": "Education system",
    "loc.eduSystemPh": "e.g. nine-year compulsory education, senior high school",
    "loc.curriculum": "Curriculum content",
    "loc.curriculumPh": "e.g. aligned with the local curriculum",
    "loc.context": "Local life context",
    "loc.contextPh": "e.g. rice fields, markets, family life",
    "loc.save": "Save settings",
    "loc.clear": "Clear settings",
    "loc.saved": "Localization settings saved. They apply to AI materials, questions, translation, and chat.",
    "loc.cleared": "Localization settings cleared.",
    "subject.math": "Math",
    "subject.science": "Science",
    "subject.chinese": "Chinese",
    "subject.english": "English",
    "subject.social": "Social Studies",
    "grade.primary": "Primary",
    "grade.junior": "Junior High",
    "grade.senior": "Senior High",
    "type.multipleChoice": "Multiple Choice",
    "type.fillBlank": "Fill in the Blank",
    "type.calculation": "Calculation",
    "type.shortAnswer": "Short Answer",
    "difficulty.easy": "Easy",
    "difficulty.medium": "Medium",
    "difficulty.hard": "Hard",
    "common.any": "Any",
    "common.all": "All",
    "common.allSubjects": "All subjects",
    "common.allDifficulty": "All difficulty",
    "common.allTypes": "All types",
    "common.loading": "Loading…",
    "common.working": "Working…",
    "common.search": "Search",
    "common.save": "Save",
    "common.saving": "Saving…",
    "common.cancel": "Cancel",
    "common.edit": "Edit",
    "common.delete": "Delete",
    "common.answer": "Answer",
    "common.explanation": "Explanation",
    "common.showAnswer": "Show answer",
    "common.hideAnswer": "Hide answer",
    "common.networkError": "Network error, please try again later.",
    "common.downloadFailed": "Download failed.",
    "common.noMatching": "No matching content. Try a different keyword or filter.",
    "common.unknownError": "unknown error",
    "student.title": "Student Learning",
    "student.subtitle": "Learn with AI: ask questions, search content, practice, and track your progress.",
    "teacher.title": "Teacher Tools",
    "teacher.subtitle": "Generate materials and questions, manage the question bank, review analytics, translate, and use the AI teaching assistant.",
    "tab.assistant": "AI Study Assistant",
    "tab.textbook": "Textbook Learning",
    "tab.content": "Learning Content",
    "tab.practice": "Practice",
    "tab.progress": "Progress",
    "tab.material": "AI Material Generator",
    "tab.generate": "AI Question Generator",
    "tab.kb": "Question Bank",
    "tab.library": "Material Library",
    "tab.analytics": "Analytics",
    "tab.translate": "Translation",
    "tab.chat": "AI Teaching Assistant",
    "chat.statusStudent": "Local knowledge base + web search",
    "chat.statusTeacher": "Lesson planning · question design · teaching advice",
    "chat.greetingStudent": "Hi, I'm your AI study assistant. Tell me a question or a concept you don't understand, and I'll walk you through it.",
    "chat.greetingTeacher": "Hi, I'm your AI teaching assistant. I can help with lesson design, teaching methods, material creation, question design, and student learning problems.",
    "chat.placeholder": "Type your question…",
    "chat.voice": "Voice input",
    "chat.image": "Image input",
    "chat.send": "Send",
    "chat.sourceKB": "📚 Source: local knowledge base",
    "chat.sourceWeb": "🌐 Source: web search",
    "chat.sourceImage": "🖼 Image analysis",
    "chat.listen": "Listen to this answer",
    "chat.noSpeech": "This browser doesn't support speech.",
    "chat.cantReach": "Sorry, I can't reach the AI right now:",
    "chat.imageFailed": "Image analysis failed:",
    "chat.uploadedImage": "Uploaded image",
    "chip.lesson": "Lesson design",
    "chip.lessonPrompt": "Please help me plan a lesson on fraction operations",
    "chip.methods": "Teaching methods",
    "chip.methodsPrompt": "How can I help students understand abstract concepts more easily?",
    "chip.material": "Material creation",
    "chip.materialPrompt": "Please show the structure of a teaching handout",
    "chip.questionDesign": "Question design",
    "chip.questionDesignPrompt": "How do I design practice questions with good discrimination?",
    "chip.problems": "Student problems",
    "chip.problemsPrompt": "What difficulties do students commonly face in reading comprehension?",
    "voice.denied": "Microphone access was denied. Please allow it in your browser settings.",
    "voice.noSpeech": "No speech detected. Please try again.",
    "voice.failed": "Speech recognition failed:",
    "voice.noSupport": "This browser doesn't support voice input; please type instead.",
    "tb.head": "Learn with textbooks",
    "tb.sub": "Pick a grade → pick a textbook → read, explore knowledge points, take a quiz",
    "tb.gradeQ": "Which grade are you in?",
    "tb.pickTextbook": "Pick a textbook",
    "tb.pickSubject": "Pick a subject",
    "tb.knowledgePoints": "💡 Knowledge points",
    "tb.kpHint": "Includes common misconceptions and learning objectives.",
    "tb.startOver": "Start over",
    "tb.readAlong": "📖 Read-along",
    "tb.readHint": "Tap a passage to see the text and the textbook page; every sentence can be read aloud.",
    "tb.stories": "🌟 Stories",
    "tb.chooseUnit": "Choose a unit",
    "tb.unitQuiz": "✏️ Unit quiz",
    "tb.gradeFmt": "Grade {g}",
    "tb.primarySchool": "Primary school",
    "tb.juniorHigh": "Junior high",
    "tb.seniorHigh": "Senior high",
    "tb.grades7to9": "Grades 7–9",
    "tb.grades10to12": "Grades 10–12",
    "tb.passagesFmt": "{n} passages",
    "tb.kpAndQuiz": "Knowledge points and quiz",
    "tb.kpCountFmt": "{n} knowledge points",
    "tb.recordedAudioFmt": "🎧 Pre-recorded audio ({n}/{total} sentences)",
    "tb.browserSpeech": "🔊 Browser read-aloud",
    "tb.readAll": "▶ Read all",
    "tb.stop": "■ Stop",
    "tb.clickEnlarge": "Click to enlarge",
    "tb.pageCaptionFmt": "Textbook page (page {n})",
    "tb.readSentence": "Read this sentence",
    "tb.readStory": "▶ Read the story",
    "tb.loadingQuiz": "Loading quiz…",
    "tb.noQuiz": "No quiz for this unit.",
    "tb.noKpTextbook": "No knowledge point data for this textbook.",
    "tb.kpNotFound": "Knowledge point data not found.",
    "tb.noKpSubject": "No knowledge points for this subject.",
    "tb.commonMisconceptions": "Common misconceptions",
    "tb.learningObjectives": "Learning objectives",
    "tb.difficulty": "Difficulty",
    "tb.unitFmt": "Unit {n}",
    "tb.scoreFmt": "{n} points",
    "tb.textbookNotFound": "Textbook data not found (check TEXTBOOK_DATA_DIR in config.py).",
    "tb.type.choice": "Multiple choice",
    "tb.type.trueFalse": "True/False",
    "tb.type.fillBlank": "Fill in the blank",
    "tb.type.calculation": "Calculation",
    "tb.type.matching": "Matching",
    "tb.type.wordOrder": "Word order",
    "tb.kind.song": "Song",
    "tb.kind.poem": "Poem",
    "tb.kind.ancientPoem": "Classical poem",
    "tb.kind.prose": "Prose",
    "tb.kind.story": "Story",
    "tb.kind.text": "Text",
    "tb.kind.dialogue": "Dialogue",
    "tb.kind.chant": "Chant",
    "tb.kind.rhyme": "Rhyme",
    "lc.searchPh": "Search materials or topics, e.g. “photosynthesis”…",
    "lc.hint": "Pick a subject to see recommended content, or type a keyword to search.",
    "lc.recommended": "Below are recommended items for \"{subject}\"",
    "practice.filter": "Filter questions",
    "practice.answerHeading": "Answer",
    "practice.yourAnswer": "Your answer",
    "practice.answerPh": "Write your answer…",
    "practice.submit": "Submit",
    "practice.back": "Back to list",
    "practice.noMatch": "No questions match this filter. Try different conditions.",
    "practice.writeFirst": "Please write your answer first.",
    "practice.grading": "Grading…",
    "practice.gradingFailed": "Grading failed.",
    "practice.correct": "✔ Correct!",
    "practice.notQuite": "✘ Not quite — no worries, let's look together.",
    "practice.aiFeedback": "AI feedback",
    "practice.correctAnswer": "Correct answer",
    "practice.errorAnalysis": "Error analysis",
    "practice.similar": "Similar questions (for more practice)",
    "practice.qLabel": "Question:",
    "practice.aLabel": "Answer:",
    "practice.eLabel": "Explanation:",
    "progress.hint": "Below is your practice data (stored in the database): completion, accuracy, and weak knowledge points.",
    "progress.couldntLoad": "Couldn't load progress. Please try again.",
    "progress.completed": "Completed",
    "progress.accuracy": "Accuracy",
    "progress.kpCovered": "Knowledge points covered",
    "progress.attempts": "attempts",
    "progress.strengthen": "Knowledge points to strengthen",
    "progress.none": "None for now — keep it up!",
    "progress.recent": "Recent practice",
    "progress.noRecords": "No practice records yet.",
    "progress.justNow": "just now",
    "progress.minAgoFmt": "{m} min ago",
    "progress.hrAgoFmt": "{h} hr ago",
    "progress.daysAgoFmt": "{d} days ago",
    "progress.weakRowFmt": "{subject}: {kp} (Accuracy {x}%)",
    "mat.heading": "Enter the conditions to generate material in one click",
    "mat.subject": "Subject",
    "mat.grade": "Grade",
    "mat.topic": "Topic",
    "mat.topicPh": "e.g. quadratic equations, photosynthesis…",
    "mat.generate": "Generate material",
    "mat.hint": "The AI adjusts content to your localization settings and produces objectives, content, examples and exercises.",
    "mat.objectives": "Objectives",
    "mat.content": "Content",
    "mat.examples": "Examples",
    "mat.exercises": "Exercises",
    "mat.generating": "Generating…",
    "mat.failed": "Generation failed.",
    "mat.saveLibrary": "💾 Save to my library",
    "mat.saved": "✓ Saved",
    "mat.savedToast": "Material saved to the database.",
    "mat.saveFailed": "Save failed.",
    "mat.downloadWord": "📄 Download Word",
    "matLib.add": "＋ Add material",
    "matLib.addTitle": "Add material",
    "matLib.subject": "Subject",
    "matLib.grade": "Grade",
    "matLib.topic": "Topic",
    "matLib.title": "Title",
    "matLib.objectives": "Objectives",
    "matLib.content": "Content",
    "matLib.examples": "Examples",
    "matLib.exercises": "Exercises",
    "matLib.empty": "No materials yet.",
    "matLib.untitled": "Untitled material",
    "matLib.required": "Please fill in the subject and content.",
    "matLib.deleteConfirm": "Delete this material?",
    "matLib.deleted": "Deleted.",
    "matLib.deleteFailed": "Delete failed.",
    "matLib.saved": "Material saved.",
    "matLib.saveFailed": "Save failed.",
    "gen.heading": "Set the question conditions",
    "gen.subject": "Subject",
    "gen.topicOptional": "Topic (optional)",
    "gen.topicPh": "e.g. linear equations in one variable",
    "gen.grade": "Grade",
    "gen.type": "Type",
    "gen.difficulty": "Difficulty",
    "gen.count": "Count",
    "gen.nQuestionsFmt": "{n} questions",
    "gen.generate": "Generate questions",
    "gen.generating": "Generating questions…",
    "gen.downloadWordFmt": "📄 Download Word ({n} questions)",
    "gen.addToBank": "＋ Add to bank",
    "gen.adding": "Adding…",
    "gen.added": "✓ Added",
    "gen.addedToast": "Question added to the bank.",
    "gen.addFailed": "Add failed.",
    "kb.add": "＋ Add question",
    "kb.addTitle": "Add question",
    "kb.editTitle": "Edit question",
    "kb.subject": "Subject",
    "kb.grade": "Grade",
    "kb.type": "Type",
    "kb.difficulty": "Difficulty",
    "kb.tags": "Tags (comma-separated)",
    "kb.tagsPh": "e.g. photosynthesis, biology",
    "kb.question": "Question",
    "kb.questionPh": "Enter the question…",
    "kb.answer": "Answer",
    "kb.answerPh": "Enter the standard answer…",
    "kb.explanation": "Explanation",
    "kb.explanationPh": "Enter an explanation (optional)…",
    "kb.searchPh": "Search the question bank…",
    "kb.statsFmt": "Question bank: {n} questions",
    "kb.noMatch": "No matching questions in the bank.",
    "kb.deleteConfirm": "Delete this question?",
    "kb.deleted": "Deleted.",
    "kb.deleteFailed": "Delete failed.",
    "kb.changesSaved": "Changes saved.",
    "kb.questionAdded": "Question added.",
    "kb.saveFailed": "Save failed.",
    "an.hint": "The data below comes from students' answers stored in the database (accuracy, weak knowledge points, attempt counts).",
    "an.couldntLoad": "Couldn't load analytics. Please try again.",
    "an.students": "Students",
    "an.accuracy": "Overall accuracy",
    "an.attempts": "Total attempts",
    "an.weakPoints": "Weak knowledge points",
    "an.strengthen": "Knowledge points to strengthen",
    "an.noData": "No answer data yet.",
    "an.perf": "Student performance",
    "an.noStudents": "No student answers yet.",
    "an.attemptsAccFmt": "{n} attempts, accuracy {x}%",
    "an.weakRowFmt": "{subject}: {kp} (accuracy {x}%, {n} attempts)",
    "an.studentRowFmt": "Student {id}",
    "tr.heading": "Translate materials, questions, or descriptions",
    "tr.source": "Source text",
    "tr.sourcePh": "Paste the material, question, or description to translate…",
    "tr.target": "Target language",
    "tr.translate": "Translate",
    "tr.translating": "Translating…",
    "tr.failed": "Translation failed.",
    "data.title": "Insights",
    "data.subtitle": "Live dashboard for education organizations and local governments, showing platform usage and knowledge-base coverage.",
    "data.overview": "Platform overview",
    "data.live": "The figures below are read live from the platform database.",
    "data.qBank": "Question bank by subject",
    "data.weak": "Weak knowledge points",
    "data.students": "Students",
    "data.kp": "Knowledge points",
    "data.questions": "Questions",
    "data.accuracy": "Answer accuracy",
    "data.couldntLoad": "Could not load data.",
    "data.noQuestions": "No questions yet.",
    "data.noWeak": "No weak points yet.",
    "data.planned": "Planned",
    "data.roadmap": "Low-bandwidth roadmap",
    "data.lowDataAI": "Low-data AI",
    "data.lowDataAIDesc": "A lean interface and transmission, tuned for weaker networks.",
    "data.voiceCalls": "Voice calls",
    "data.voiceCallsDesc": "Get simple education info by phone.",
    "data.sms": "SMS",
    "data.smsDesc": "Deliver learning content and exercises by text message.",
    "data.weakRowFmt": "{subject}: {kp} (accuracy {x}%, {n} attempts)",
    "data.oss": "Open-source technology",
    "data.ossNote": "Built on existing open-source education projects.",
    "data.oss1Title": "Lower development cost",
    "data.oss1Desc": "no need to build core features from scratch.",
    "data.oss2Title": "Faster deployment",
    "data.oss2Desc": "go live quickly on a mature base.",
    "data.oss3Title": "Easy to customize",
    "data.oss3Desc": "each region can adapt it to its needs.",
    "data.oss4Title": "Community support",
    "data.oss4Desc": "share maintenance and improvements."
  };
  window.I18N_DICT['en'] = EN;

  var LANG_KEY = 'junqiao-lang';
  var current = getSavedLang();

  function getSavedLang() {
    var saved = null;
    try { saved = localStorage.getItem(LANG_KEY); } catch (e) {}
    if (saved && window.I18N_DICT[saved]) return saved;
    return 'en';
  }

  function t(key, vars) {
    var dict = window.I18N_DICT[current] || EN;
    var fallback = window.I18N_DICT['en'] || EN;
    var s = (dict[key] !== undefined) ? dict[key]
      : (EN[key] !== undefined ? EN[key]
        : (fallback[key] !== undefined ? fallback[key] : key));
    if (vars) {
      for (var k in vars) { s = s.replace('{' + k + '}', vars[k]); }
    }
    return s;
  }

  function isRTL(lang) {
    for (var i = 0; i < LANGS.length; i++) {
      if (LANGS[i][0] === lang) return LANGS[i][3];
    }
    return false;
  }

  // 把翻譯文字寫進元素，但「保留子元素」：
  // 例如 <label> 包著 <select>/<input> 時，只替換文字節點，不能把控制項抹掉。
  function setText(el, text) {
    if (el.children && el.children.length) {
      var first = true;
      Array.prototype.forEach.call(el.childNodes, function (node) {
        if (node.nodeType === 3) {   // Text node
          node.nodeValue = first ? text : '';
          first = false;
        }
      });
      if (first) {   // 沒有文字節點（純元素），在開頭補一個
        el.insertBefore(document.createTextNode(text), el.firstChild);
      }
    } else {
      el.textContent = text;
    }
  }

  function translateStatic(root) {
    root = root || document;
    root.querySelectorAll('[data-i18n]').forEach(function (el) {
      setText(el, t(el.getAttribute('data-i18n')));
    });
    root.querySelectorAll('[data-i18n-placeholder]').forEach(function (el) {
      el.setAttribute('placeholder', t(el.getAttribute('data-i18n-placeholder')));
    });
    root.querySelectorAll('[data-i18n-title]').forEach(function (el) {
      el.setAttribute('title', t(el.getAttribute('data-i18n-title')));
    });
    root.querySelectorAll('[data-i18n-aria]').forEach(function (el) {
      el.setAttribute('aria-label', t(el.getAttribute('data-i18n-aria')));
    });
    root.querySelectorAll('[data-i18n-alt]').forEach(function (el) {
      el.setAttribute('alt', t(el.getAttribute('data-i18n-alt')));
    });
  }

  function applyLang(lang) {
    current = (lang && window.I18N_DICT[lang]) ? lang : getSavedLang();
    var root = document.documentElement;
    root.setAttribute('lang', current);
    root.setAttribute('dir', isRTL(current) ? 'rtl' : 'ltr');
    translateStatic();
    // 頁面標題：取 <h1>（已翻譯）＋品牌名
    var h1 = document.querySelector('h1');
    document.title = (h1 ? h1.textContent.trim() : 'Junqiao AI') + ' · Junqiao AI';
    // 同步下拉選單的選取值
    var sel = document.getElementById('lang-select');
    if (sel) sel.value = current;
  }

  function setLang(code) {
    if (!window.I18N_DICT[code]) return;
    try { localStorage.setItem(LANG_KEY, code); } catch (e) {}
    location.reload();   // 重新載入，讓動態內容也以新語言重新渲染
  }

  function buildSelector() {
    var sel = document.getElementById('lang-select');
    if (!sel) return;
    sel.innerHTML = '';
    LANGS.forEach(function (l) {
      var o = document.createElement('option');
      o.value = l[0];
      // 只顯示母語名稱：窄螢幕不會出現「Português ·」這種被截斷的殘字
      o.textContent = l[1];
      sel.appendChild(o);
    });
    sel.value = current;
    sel.addEventListener('change', function () { setLang(sel.value); });
  }

  // 腳本放在 body 尾端，此時上方靜態 DOM 已解析完成，可立即翻譯（避免語言閃爍）。
  buildSelector();
  applyLang();

  window.t = t;
  window.I18N = {
    t: t,
    getLang: function () { return current; },
    setLang: setLang,
    applyLang: applyLang,
    isRTL: isRTL,
    LANGS: LANGS
  };
})();
