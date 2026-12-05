/* 學生端 AI 學習記錄介面文字；載入於 i18n-digit.js 之後。 */
(function () {
  'use strict';
  var dict = (window.I18N_DICT = window.I18N_DICT || {});

  function add(lang, strings) {
    dict[lang] = Object.assign(dict[lang] || {}, strings);
  }

  add('en', {
    "student.eyebrow": "Macau · 澳門",
    "auth.eyebrow": "Teacher space · 教師空間",
    "learn.recent": "Recent AI learning",
    "learn.open": "Open",
    "learn.viewAll": "View all records →",
    "learn.title": "AI Learning Records",
    "learn.subtitle": "Questions you asked, answers you received, and the days you kept learning.",
    "learn.loading": "Loading…",
    "learn.all": "All",
    "learn.chat": "AI chat",
    "learn.image": "Image Q&A",
    "learn.document": "Documents",
    "learn.photo": "Photo solve",
    "learn.retry": "Try again",
    "learn.refresh": "Refresh",
    "learn.empty": "No learning records yet",
    "learn.emptyHint": "Ask the AI assistant a question and it will appear here.",
    "learn.emptyMini": "Your recent AI questions will appear here.",
    "learn.privacyTitle": "Saved for this student",
    "learn.privacy": "Only your AI questions and answers are saved here. Use this panel to revisit a concept after class.",
    "learn.privacyShort": "Only visible to this student.",
    "learn.close": "Close",
    "learn.total": "Total questions",
    "learn.thisWeek": "This week",
    "learn.activeDays": "Active days",
    "learn.streak": "Day streak",
    "learn.totalShort": "questions",
    "learn.weekShort": "this week",
    "learn.streakShort": "day streak",
    "learn.source": "Source",
    "learn.answerLabel": "AI answer",
    "learn.questionFallback": "AI conversation",
    "learn.recordsCount": "{n} records",
    "learn.error": "Could not load your learning records. Please try again.",
    "learn.source.knowledge_base": "Local knowledge base",
    "learn.source.web": "Web search",
    "learn.source.image": "Vision model",
    "learn.source.document": "Document",
    "learn.source.vision": "Vision model",
    "learn.source.none": "AI",
    "learn.kind.chat": "AI chat",
    "learn.kind.image": "Image Q&A",
    "learn.kind.document": "Document",
    "learn.kind.photo": "Photo solve"
  });

  add('zh-TW', {
    "student.eyebrow": "Macau · 澳門",
    "auth.eyebrow": "教師空間 · Teacher space",
    "learn.recent": "最近 AI 學習",
    "learn.open": "查看",
    "learn.viewAll": "查看全部記錄 →",
    "learn.title": "AI 學習記錄",
    "learn.subtitle": "你問過的問題、得到的回答，以及持續學習的日子。",
    "learn.loading": "載入中…",
    "learn.all": "全部",
    "learn.chat": "AI 對話",
    "learn.image": "看圖問答",
    "learn.document": "文件問答",
    "learn.photo": "拍照解題",
    "learn.retry": "重試",
    "learn.refresh": "重新整理",
    "learn.empty": "還沒有學習記錄",
    "learn.emptyHint": "向 AI 學習助手提問後，記錄會出現在這裡。",
    "learn.emptyMini": "你最近的 AI 提問會出現在這裡。",
    "learn.privacyTitle": "只屬於這位學生",
    "learn.privacy": "這裡只保存你的 AI 問題與回答，方便課後重溫概念。",
    "learn.privacyShort": "只有目前學生可以看到。",
    "learn.close": "關閉",
    "learn.total": "累計提問",
    "learn.thisWeek": "本週學習",
    "learn.activeDays": "活躍天數",
    "learn.streak": "連續學習",
    "learn.totalShort": "則提問",
    "learn.weekShort": "本週",
    "learn.streakShort": "天連續",
    "learn.source": "來源",
    "learn.answerLabel": "AI 回答",
    "learn.questionFallback": "AI 對話",
    "learn.recordsCount": "{n} 則記錄",
    "learn.error": "無法載入學習記錄，請再試一次。",
    "learn.source.knowledge_base": "本地知識庫",
    "learn.source.web": "聯網搜尋",
    "learn.source.image": "視覺模型",
    "learn.source.document": "文件",
    "learn.source.vision": "視覺模型",
    "learn.source.none": "AI",
    "learn.kind.chat": "AI 對話",
    "learn.kind.image": "看圖問答",
    "learn.kind.document": "文件問答",
    "learn.kind.photo": "拍照解題"
  });

  add('zh', {
    "student.eyebrow": "Macau · 澳門",
    "auth.eyebrow": "教师空间 · Teacher space",
    "learn.recent": "最近 AI 学习",
    "learn.open": "查看",
    "learn.viewAll": "查看全部记录 →",
    "learn.title": "AI 学习记录",
    "learn.subtitle": "你问过的问题、得到的回答，以及持续学习的日子。",
    "learn.loading": "加载中…",
    "learn.all": "全部",
    "learn.chat": "AI 对话",
    "learn.image": "看图问答",
    "learn.document": "文档问答",
    "learn.photo": "拍照解题",
    "learn.retry": "重试",
    "learn.refresh": "刷新",
    "learn.empty": "还没有学习记录",
    "learn.emptyHint": "向 AI 学习助手提问后，记录会出现在这里。",
    "learn.emptyMini": "你最近的 AI 提问会出现在这里。",
    "learn.privacyTitle": "只属于这位学生",
    "learn.privacy": "这里只保存你的 AI 问题与回答，方便课后重温概念。",
    "learn.privacyShort": "只有当前学生可以看到。",
    "learn.close": "关闭",
    "learn.total": "累计提问",
    "learn.thisWeek": "本周学习",
    "learn.activeDays": "活跃天数",
    "learn.streak": "连续学习",
    "learn.totalShort": "条提问",
    "learn.weekShort": "本周",
    "learn.streakShort": "天连续",
    "learn.source": "来源",
    "learn.answerLabel": "AI 回答",
    "learn.questionFallback": "AI 对话",
    "learn.recordsCount": "{n} 条记录",
    "learn.error": "无法加载学习记录，请再试一次。",
    "learn.source.knowledge_base": "本地知识库",
    "learn.source.web": "联网搜索",
    "learn.source.image": "视觉模型",
    "learn.source.document": "文档",
    "learn.source.vision": "视觉模型",
    "learn.source.none": "AI",
    "learn.kind.chat": "AI 对话",
    "learn.kind.image": "看图问答",
    "learn.kind.document": "文档问答",
    "learn.kind.photo": "拍照解题"
  });


  add('en', {
    "search.mode": "Search mode",
    "search.auto": "Auto",
    "search.local": "Local KB",
    "search.web": "Web",
    "search.autoHint": "Model decides: local first, web only when needed",
    "search.localHint": "Only the local textbook and question bank",
    "search.webHint": "Search the live web"
  });
  add('zh-TW', {
    "search.mode": "搜尋模式",
    "search.auto": "自動",
    "search.local": "本地知識庫",
    "search.web": "聯網搜尋",
    "search.autoHint": "由模型決定：優先本地，需要時才聯網",
    "search.localHint": "只查本地課本與題庫",
    "search.webHint": "使用即時網路搜尋"
  });
  add('zh', {
    "search.mode": "搜索模式",
    "search.auto": "自动",
    "search.local": "本地知识库",
    "search.web": "联网搜索",
    "search.autoHint": "由模型决定：优先本地，需要时才联网",
    "search.localHint": "只查本地课本与题库",
    "search.webHint": "使用实时网络搜索"
  });

  window.I18N_DICT = dict;
  if (window.I18N && window.I18N.applyLang) {
    window.I18N.applyLang();
  }
})();
