/* 手寫數字辨識介面文字；載入於 i18n-snap.js 之後。 */
(function () {
  'use strict';
  var dict = (window.I18N_DICT = window.I18N_DICT || {});

  function add(lang, strings) {
    dict[lang] = Object.assign(dict[lang] || {}, strings);
  }

  add('en', {
    "digit.menu": "Recognize a handwritten digit",
    "digit.title": "Recognize a handwritten digit",
    "digit.subtitle": "Take or choose a photo, then drag the box so it contains exactly one handwritten digit.",
    "digit.takePhoto": "Take a photo",
    "digit.chooseImage": "Choose an image",
    "digit.pickerHint": "For best results: one digit on white paper, dark ink, and fill the frame.",
    "digit.previewAlt": "Selected digit photo",
    "digit.cropPreview": "Cropped preview",
    "digit.cropHint": "Drag the box or its corners. Keep only one digit inside, with a little space around it.",
    "digit.cropBoxAria": "Digit crop area",
    "digit.predict": "Recognize",
    "digit.recognizing": "Recognizing…",
    "digit.resultLabel": "Recognition result:",
    "digit.confidenceFmt": "Confidence {pct}% · model {model}",
    "digit.correctedFmt": "Corrected by you: {n}",
    "digit.confirm": "Confirm",
    "digit.modify": "Modify",
    "digit.recrop": "Select again",
    "digit.resetCrop": "Reset box",
    "digit.changeImage": "Change image",
    "digit.correctLabel": "Correct result",
    "digit.apply": "Apply",
    "digit.retry": "Try again",
    "digit.confirmedFmt": "Confirmed: {n}",
    "digit.error.empty_image": "Please choose a digit photo first.",
    "digit.error.invalid_image": "Please choose a valid JPEG, PNG or WebP image.",
    "digit.error.image_too_large": "The image is too large. Maximum size is {mb} MB.",
    "digit.error.image_too_small": "The image is too small. Please take another photo.",
    "digit.error.no_digit": "No clear digit is inside the box. Move or resize the box, then try again.",
    "digit.error.digit_too_large": "The box contains almost the whole photo. Select only one digit.",
    "digit.error.model_unavailable": "The digit model is not available. Please contact the administrator.",
    "digit.error.inference_failed": "Recognition failed. Please try again.",
    "digit.error.preprocess_failed": "The photo could not be prepared. Please try another one.",
    "digit.error.network": "Could not reach the recognition service. Please try again.",
    "digit.error.generic": "Recognition failed: {message}"
  });

  add('zh-TW', {
    "digit.menu": "辨識手寫數字",
    "digit.title": "辨識手寫數字",
    "digit.subtitle": "拍照或選擇圖片，再拖曳框選出恰好一個手寫數字。",
    "digit.takePhoto": "拍照",
    "digit.chooseImage": "選擇圖片",
    "digit.pickerHint": "建議：白紙上用深色筆寫一個數字，並讓數字佔滿畫面。",
    "digit.previewAlt": "已選擇的數字照片",
    "digit.cropPreview": "裁切預覽",
    "digit.cropHint": "拖曳框線或四角，讓框內只保留一個數字，並在四周留一點空白。",
    "digit.cropBoxAria": "數字框選範圍",
    "digit.predict": "辨識",
    "digit.recognizing": "辨識中…",
    "digit.resultLabel": "辨識結果：",
    "digit.confidenceFmt": "信心度 {pct}% · 模型 {model}",
    "digit.correctedFmt": "你已修正為：{n}",
    "digit.confirm": "確認",
    "digit.modify": "修改",
    "digit.recrop": "重新框選",
    "digit.resetCrop": "重設框選",
    "digit.changeImage": "更換圖片",
    "digit.correctLabel": "修正結果",
    "digit.apply": "套用",
    "digit.retry": "重試",
    "digit.confirmedFmt": "已確認：{n}",
    "digit.error.empty_image": "請先選擇一張數字照片。",
    "digit.error.invalid_image": "請選擇有效的 JPEG、PNG 或 WebP 圖片。",
    "digit.error.image_too_large": "圖片太大，最大 {mb} MB。",
    "digit.error.image_too_small": "圖片太小，請重新拍攝。",
    "digit.error.no_digit": "框選範圍內看不到清楚的數字，請移動或調整框線後再試。",
    "digit.error.digit_too_large": "框選範圍幾乎涵蓋整張照片，請只框選一個數字。",
    "digit.error.model_unavailable": "手寫數字模型目前無法使用，請聯絡管理員。",
    "digit.error.inference_failed": "辨識失敗，請再試一次。",
    "digit.error.preprocess_failed": "照片前處理失敗，請換一張再試。",
    "digit.error.network": "無法連線到辨識服務，請再試一次。",
    "digit.error.generic": "辨識失敗：{message}"
  });

  add('zh', {
    "digit.menu": "识别手写数字",
    "digit.title": "识别手写数字",
    "digit.subtitle": "拍照或选择图片，再拖动框选出恰好一个手写数字。",
    "digit.takePhoto": "拍照",
    "digit.chooseImage": "选择图片",
    "digit.pickerHint": "建议：白纸上用深色笔写一个数字，并让数字占满画面。",
    "digit.previewAlt": "已选择的数字照片",
    "digit.cropPreview": "裁切预览",
    "digit.cropHint": "拖动框线或四角，让框内只保留一个数字，并在四周留一点空白。",
    "digit.cropBoxAria": "数字框选范围",
    "digit.predict": "识别",
    "digit.recognizing": "识别中…",
    "digit.resultLabel": "识别结果：",
    "digit.confidenceFmt": "置信度 {pct}% · 模型 {model}",
    "digit.correctedFmt": "你已修正为：{n}",
    "digit.confirm": "确认",
    "digit.modify": "修改",
    "digit.recrop": "重新框选",
    "digit.resetCrop": "重设框选",
    "digit.changeImage": "更换图片",
    "digit.correctLabel": "修正结果",
    "digit.apply": "应用",
    "digit.retry": "重试",
    "digit.confirmedFmt": "已确认：{n}",
    "digit.error.empty_image": "请先选择一张数字照片。",
    "digit.error.invalid_image": "请选择有效的 JPEG、PNG 或 WebP 图片。",
    "digit.error.image_too_large": "图片太大，最大 {mb} MB。",
    "digit.error.image_too_small": "图片太小，请重新拍摄。",
    "digit.error.no_digit": "框选范围内看不到清楚的数字，请移动或调整框线后再试。",
    "digit.error.digit_too_large": "框选范围几乎涵盖整张照片，请只框选一个数字。",
    "digit.error.model_unavailable": "手写数字模型目前无法使用，请联系管理员。",
    "digit.error.inference_failed": "识别失败，请再试一次。",
    "digit.error.preprocess_failed": "照片预处理失败，请换一张再试。",
    "digit.error.network": "无法连接到识别服务，请再试一次。",
    "digit.error.generic": "识别失败：{message}"
  });

  window.I18N_DICT = dict;
  if (window.I18N && window.I18N.applyLang) {
    window.I18N.applyLang();
  }
})();
