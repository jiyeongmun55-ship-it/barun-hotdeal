/* 바른핫딜 — 화면 로직 (외부 라이브러리 없음) */
(function () {
  "use strict";

  var state = {
    data: null,
    links: {},
    toss: {},
    tossItems: [],
    tossPages: [],
    wish: [],
    recent: [],
    viewIndex: {},
    filter: "all",
    query: "",
    sort: "discount",
    tab: "deals"
  };

  var el = {
    stamp: document.getElementById("stampText"),
    footStamp: document.getElementById("footStamp"),
    count: document.getElementById("dealCount"),
    chips: document.getElementById("chips"),
    grid: document.getElementById("deals"),
    tossTab: document.getElementById("tab-toss"),
    tossCount: document.getElementById("tossCount"),
    empty: document.getElementById("dealsEmpty"),
    tossPages: document.getElementById("tossPages"),
    tossNotice: document.getElementById("tossNotice"),
    searchHint: document.getElementById("searchHint"),
    bar: document.querySelector("#panel-deals .bar"),
    sortbar: document.querySelector("#panel-deals .sortbar"),
    result: document.getElementById("resultCount"),
    search: document.getElementById("search"),
    sort: document.getElementById("sort"),
    trends: document.getElementById("trends"),
    community: document.getElementById("community"),
    fail: document.getElementById("fail"),
    retry: document.getElementById("retryBtn"),
    share: document.getElementById("shareBtn"),
    toast: document.getElementById("toast"),
    tabs: Array.prototype.slice.call(document.querySelectorAll(".tab"))
  };

  /* ------------------------------------------------------------ utils --- */

  function esc(text) {
    return String(text == null ? "" : text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  var toastTimer = null;
  function toast(message) {
    el.toast.textContent = message;
    el.toast.classList.add("is-on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      el.toast.classList.remove("is-on");
    }, 2200);
  }

  function copyText(text, done) {
    done = done || "링크를 복사했어요";
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(function () {
        toast(done);
      }).catch(function () {
        fallbackCopy(text, done);
      });
    }
    fallbackCopy(text, done);
    return Promise.resolve();
  }

  function fallbackCopy(text, done) {
    var area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    try {
      document.execCommand("copy");
      toast(done || "링크를 복사했어요");
    } catch (error) {
      toast("복사에 실패했어요. 길게 눌러 복사해 주세요.");
    }
    document.body.removeChild(area);
  }

  function hoursSince(iso) {
    if (!iso) return Infinity;
    var then = new Date(iso).getTime();
    if (!isFinite(then)) return Infinity;
    return (Date.now() - then) / 3600000;
  }

  function dealUrl(deal) {
    var own = state.links[String(deal.product_id)];
    return own || deal.coupang_url ||
      ("https://www.coupang.com/vp/products/" + deal.product_id);
  }

  function keyOf(deal) {
    return deal.key || String(deal.product_id || "");
  }

  function merge(target, source) {
    Object.keys(source || {}).forEach(function (key) { target[key] = source[key]; });
    return target;
  }

  /* --------------------------------------------------- 찜 · 최근 본 상품 --- */

  var STORE_WISH = "bh.wish.v1";
  var STORE_RECENT = "bh.recent.v1";
  var MAX_WISH = 100;
  var MAX_RECENT = 30;

  function storageGet(key) {
    try {
      var raw = window.localStorage.getItem(key);
      var list = raw ? JSON.parse(raw) : [];
      if (!Array.isArray(list)) return [];
      return list.filter(function (item) {
        return item && typeof item === "object" && item.key && item.title;
      });
    } catch (error) {
      return [];
    }
  }

  function storageSet(key, list) {
    try {
      window.localStorage.setItem(key, JSON.stringify(list));
    } catch (error) { /* 저장할 수 없는 환경이면 넘어간다 */ }
  }

  function snapshotOf(deal, store) {
    var copy = {};
    ["key", "product_id", "title", "category", "price", "price_num", "orig_price", "orig_num",
      "discount", "discount_num", "price_label", "unit", "rocket", "is_low", "low_days",
      "toss_url", "coupang_url", "info", "note", "manual", "price_unknown"].forEach(function (name) {
      if (deal[name] !== undefined) copy[name] = deal[name];
    });
    if (!copy.key) copy.key = keyOf(deal);
    copy.store = store || "coupang";
    return copy;
  }

  function isWished(key) {
    for (var i = 0; i < state.wish.length; i++) {
      if (state.wish[i].key === key) return true;
    }
    return false;
  }

  function toggleWish(key) {
    var entry = state.viewIndex[key];
    if (!entry) return;
    var at = -1;
    for (var i = 0; i < state.wish.length; i++) {
      if (state.wish[i].key === key) { at = i; break; }
    }
    if (at !== -1) {
      state.wish.splice(at, 1);
      toast("찜에서 뺐어요");
    } else {
      state.wish.unshift(snapshotOf(entry.deal, entry.store));
      if (state.wish.length > MAX_WISH) state.wish.length = MAX_WISH;
      toast("찜한 상품에 담았어요");
    }
    storageSet(STORE_WISH, state.wish);
    buildChips();
    renderDeals();
  }

  function markSeen(deal, store) {
    var key = keyOf(deal);
    state.recent = state.recent.filter(function (item) { return item.key !== key; });
    state.recent.unshift(snapshotOf(deal, store));
    if (state.recent.length > MAX_RECENT) state.recent.length = MAX_RECENT;
    storageSet(STORE_RECENT, state.recent);
    var chip = el.chips.querySelector('.chip[data-filter="recent"]');
    if (chip) chip.textContent = "🕘 최근 본 " + state.recent.length;
  }

  /* ------------------------------------------------------------- data --- */

  function cleanMap(map, httpsOnly) {
    var clean = {};
    if (!map || typeof map !== "object") return clean;
    Object.keys(map).forEach(function (key) {
      if (key.charAt(0) === "_") return;
      var value = map[key];
      if (typeof value !== "string" || !value) return;
      if (httpsOnly && !/^https:\/\//i.test(value)) return;
      clean[key] = value;
    });
    return clean;
  }

  function fetchLinks() {
    return fetch("links.json", { cache: "no-store" })
      .then(function (res) { return res.ok ? res.json() : null; })
      .then(function (json) {
        if (!json) return { coupang: {}, toss: {} };
        var links = json.links && typeof json.links === "object" ? json.links : json;
        var coupang = cleanMap(links, false);
        delete coupang.toss;
        return { coupang: coupang, toss: cleanMap(json.toss, true) };
      })
      .catch(function () { return { coupang: {}, toss: {} }; });
  }

  function fetchData() {
    var bucket = Math.floor(Date.now() / 300000); // 5분 단위로 캐시를 비튼다
    return fetch("data.json?v=" + bucket, { cache: "no-store" }).then(function (res) {
      if (!res.ok) throw new Error("HTTP " + res.status);
      return res.json();
    });
  }

  function applyLinks(data) {
    (data.deals || []).forEach(function (deal) {
      var own = state.links[String(deal.product_id)];
      if (own) {
        deal.coupang_url = own;
        deal.own_link = true;
      }
      if (!deal.coupang_url) {
        deal.coupang_url = "https://www.coupang.com/vp/products/" + deal.product_id;
      }
    });
  }

  /* ------------------------------------------------ 직접 넣은 토스 상품 --- */

  // scripts/fetch_deals.py 의 CATEGORY_RULES 와 같은 규칙 (바꿀 때 둘 다 고칠 것)
  var CATEGORY_RULES = [
    ["가전·디지털", ["청소기", "다리미", "건전지", "충전", "케이블", "이어폰", "스피커",
      "모니터", "키보드", "마우스", "조명", "가습기", "선풍기", "밥솥",
      "에어프라이어", "블렌더", "냉장고", "공기청정"]],
    ["뷰티·패션", ["크림", "세럼", "로션", "스킨", "필링", "마스크", "각질패드", "향수",
      "샴푸", "바디", "양말", "티셔츠", "의류", "신발", "가방"]],
    ["식품·음료", ["계란", "김치", "콤부차", "아메리카노", "커피", "육수", "멸치", "생수",
      "음료", "주스", "과자", "라면", "간식", "쌀", "고기", "해산물", "디저트",
      "빵", "유제품", "우유", "녹차", "홍차", "과일", "채소", "정육"]],
    ["생활·주방", ["세제", "유연제", "유연시트", "세탁", "표백", "물티슈", "휴지", "행주",
      "수세미", "용기", "프라이팬", "냄비", "식기", "커튼", "소파패드", "매트",
      "베개", "이불", "수납", "정리", "행거", "방향제", "디퓨저", "타월", "수건", "주방",
      "키친", "홈/키친"]],
    ["계절·방한", ["핫팩", "발난로", "난로", "넥워머", "바라클라바", "기모", "방한", "겨울",
      "장갑", "전기요", "온수매트", "크리스마스", "트리 "]]
  ];

  function classify(title) {
    var text = String(title || "").toLowerCase();
    for (var i = 0; i < CATEGORY_RULES.length; i++) {
      var words = CATEGORY_RULES[i][1];
      for (var j = 0; j < words.length; j++) {
        if (text.indexOf(words[j].toLowerCase()) !== -1) return CATEGORY_RULES[i][0];
      }
    }
    return "생활·주방";
  }

  function toWon(value) {
    var num = typeof value === "number" ? value : Number(String(value || "").replace(/[^0-9.]/g, ""));
    return isFinite(num) && num > 0 ? Math.round(num) : 0;
  }

  function wonText(num) {
    return num.toLocaleString("ko-KR") + "원";
  }

  function checkedLabel(text, unknownPrice) {
    var match = /^(\d{4})-(\d{1,2})-(\d{1,2})/.exec(String(text || ""));
    if (!match) return "";
    return Number(match[2]) + "월 " + Number(match[3]) + "일 확인" + (unknownPrice ? "" : " 가격");
  }

  function tossSlug(link) {
    var path = String(link || "").split("?")[0].split("#")[0].replace(/\/+$/, "");
    var parts = path.split("/");
    return parts[parts.length - 1] || "";
  }

  // toss.json 의 items 를 핫딜 카드와 같은 모양으로 바꾼다.
  // 이름·https 링크·(가격 또는 가격 미확인 안내)가 없으면 건너뜀
  function normalizeTossItems(json) {
    var items = json && Array.isArray(json.items) ? json.items : [];
    var out = [];
    items.forEach(function (item, index) {
      if (!item || typeof item !== "object") return;
      var title = String(item.title || "").trim();
      var link = String(item.link || "").trim();
      var price = toWon(item.price);
      var priceText = String(item.price_text || "").trim();
      if (!title || (!price && !priceText) || !/^https:\/\//i.test(link)) return;
      var orig = price ? toWon(item.orig_price) : 0;
      if (orig <= price) orig = 0;
      var discount = orig ? Math.round((1 - price / orig) * 1000) / 10 : 0;
      var slug = tossSlug(link) || String(index + 1);
      out.push({
        key: "toss:" + slug,
        product_id: "toss-" + slug,
        store: "toss",
        manual: true,
        title: title,
        category: String(item.category || "").trim() || classify(title),
        price: price ? wonText(price) : priceText,
        price_num: price,
        price_unknown: !price,
        orig_price: orig ? wonText(orig) : "",
        orig_num: orig,
        discount: discount ? discount + "%" : "",
        discount_num: discount,
        price_label: checkedLabel(item.checked, !price),
        info: String(item.info || "").trim(),
        note: String(item.note || "").trim(),
        unit: "",
        rocket: false,
        is_low: false,
        toss_url: link
      });
    });
    return out;
  }

  // toss.json 의 pages: 상품 없이 토스쇼핑 페이지(쇼핑 홈·특가 등)로 가는 쉐어링크
  function normalizeTossPages(json) {
    var pages = json && Array.isArray(json.pages) ? json.pages : [];
    var out = [];
    pages.forEach(function (page) {
      if (!page || typeof page !== "object") return;
      var link = String(page.link || "").trim();
      if (!/^https:\/\//i.test(link)) return;
      out.push({
        title: String(page.title || "").trim() || "토스쇼핑 둘러보기",
        desc: String(page.desc || "").trim(),
        link: link
      });
    });
    return out;
  }

  function fetchTossItems() {
    return fetch("toss.json", { cache: "no-store" })
      .then(function (res) { return res.ok ? res.json() : null; })
      .then(function (json) {
        return { items: normalizeTossItems(json), pages: normalizeTossPages(json) };
      })
      .catch(function () { return { items: [], pages: [] }; });
  }

  function start() {
    el.fail.hidden = true;
    Promise.all([fetchData(), fetchLinks(), fetchTossItems()]).then(function (results) {
      var data = results[0];
      state.data = data;
      state.tossItems = (results[2] && results[2].items) || [];
      state.tossPages = (results[2] && results[2].pages) || [];
      var links = results[1] || {};
      state.links = links.coupang || {};
      state.toss = links.toss || {};
      applyLinks(data);
      renderAll();
    }).catch(function () {
      el.fail.hidden = false;
      el.stamp.textContent = "자료를 불러오지 못했어요";
    });
  }

  function renderAll() {
    var data = state.data || {};
    var deals = data.deals || [];
    var label = data.updated_label || "";
    var stale = hoursSince(data.updated_at) > 8;

    el.stamp.textContent = label
      ? label + " 기준" + (stale ? " · 갱신 지연" : "")
      : "오늘의 핫딜";
    el.footStamp.textContent = label ? "마지막 갱신 " + label : "매시간 자동 갱신";
    el.count.textContent = deals.length ? String(deals.length) : "0";

    showTossDisclosure();
    renderToss();
    buildChips();
    renderDeals();
    renderTrends(data.trends || []);
    renderCommunity(data.community || []);
  }

  function tossUrl(deal) {
    return deal.toss_url || state.toss[String(deal.product_id)] || "";
  }

  // 토스 탭 상품: 쿠팡 핫딜 중 토스 링크를 짝지은 상품 + toss.json 에 직접 넣은 상품
  function tossDeals() {
    var deals = (state.data && state.data.deals) || [];
    return deals.filter(function (deal) { return !!tossUrl(deal); }).concat(state.tossItems);
  }

  function showTossDisclosure() {
    var any = tossDeals().length > 0 || state.tossPages.length > 0;
    Array.prototype.forEach.call(document.querySelectorAll(".disc-toss"), function (node) {
      node.hidden = !any;
    });
  }

  /* ------------------------------------------------------------ chips --- */

  // 지금 탭에서 보여줄 상품: 핫딜 탭은 쿠팡 전체, 토스 탭은 토스 쉐어링크가 있는 상품만
  function tabPool() {
    var deals = (state.data && state.data.deals) || [];
    if (state.tab !== "toss") return deals;
    return tossDeals();
  }

  function liveIndex() {
    var map = {};
    ((state.data && state.data.deals) || []).forEach(function (deal) {
      map[keyOf(deal)] = { deal: deal, store: "coupang" };
    });
    state.tossItems.forEach(function (item) {
      map[keyOf(item)] = { deal: item, store: "toss" };
    });
    return map;
  }

  // 찜·최근 본 목록은 지금 목록에 있으면 최신 가격으로, 없으면 저장해 둔 모습 그대로 보여준다
  function resolveSaved(list) {
    var index = liveIndex();
    var out = [];
    var seen = {};
    list.forEach(function (snap) {
      if (!snap || !snap.key || seen[snap.key]) return;
      seen[snap.key] = true;
      var live = index[snap.key];
      if (!live) {
        out.push(merge(merge({}, snap), { saved: true }));
        return;
      }
      if (snap.store === "toss" && live.store !== "toss" && tossUrl(live.deal)) {
        // 쿠팡 핫딜을 토스 탭에서 담은 상품: 토스 링크가 남아 있으면 토스 카드로
        out.push(merge(merge({}, live.deal), { store: "toss" }));
        return;
      }
      out.push(merge(merge({}, live.deal), {
        store: live.store === "toss" ? "toss" : (snap.store || "coupang")
      }));
    });
    return out;
  }

  // 찜·최근 본 필터일 때는 쿠팡·토스 상품을 한 목록으로 보여준다
  function pool() {
    if (state.filter === "wish") return resolveSaved(state.wish);
    if (state.filter === "recent") return resolveSaved(state.recent);
    return tabPool();
  }

  function storeOf(deal) {
    if (deal && deal.store) return deal.store;
    return state.tab === "toss" ? "toss" : "coupang";
  }

  function buildChips() {
    var deals = tabPool();
    var chips = [
      { key: "all", label: "전체" },
      { key: "wish", label: "❤️ 찜 " + state.wish.length },
      { key: "recent", label: "🕘 최근 본 " + state.recent.length }
    ];
    // 로켓배송은 쿠팡 전용이라 핫딜 탭에서만 보여준다
    if (state.tab !== "toss") chips.push({ key: "rocket", label: "🚚 로켓배송" });
    if (deals.some(function (deal) { return deal.is_low; })) {
      chips.push({ key: "low", label: "📉 최저가" });
    }
    chips.push({ key: "big", label: "🔥 60% 이상" });
    var seen = {};
    deals.forEach(function (deal) {
      var cat = deal.category;
      if (!cat || seen[cat]) return;
      seen[cat] = true;
      chips.push({ key: "cat:" + cat, label: cat });
    });

    el.chips.innerHTML = chips.map(function (chip) {
      var on = state.filter === chip.key ? " is-on" : "";
      return '<button type="button" class="chip' + on + '" data-filter="' +
        esc(chip.key) + '" aria-pressed="' + (state.filter === chip.key) + '">' +
        esc(chip.label) + "</button>";
    }).join("");
  }

  /* ---------------------------------------------------- 초성 검색 도우미 --- */

  var CHOSUNG = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ";

  function toChosung(text) {
    var out = "";
    var source = String(text || "");
    for (var i = 0; i < source.length; i++) {
      var code = source.charCodeAt(i);
      if (code >= 0xAC00 && code <= 0xD7A3) {
        out += CHOSUNG.charAt(Math.floor((code - 0xAC00) / 588));
      } else {
        out += source.charAt(i);
      }
    }
    return out;
  }

  function matches(deal) {
    if (state.filter === "rocket" && !deal.rocket) return false;
    if (state.filter === "big" && (deal.discount_num || 0) < 60) return false;
    if (state.filter === "low" && !deal.is_low) return false;
    if (state.filter.indexOf("cat:") === 0 &&
        deal.category !== state.filter.slice(4)) return false;

    var tokens = String(state.query || "").trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (!tokens.length) return true;
    var title = String(deal.title || "").toLowerCase();
    var hay = title + " " + String(deal.category || "").toLowerCase();
    var chosung = null;
    var chosungTight = null;
    for (var i = 0; i < tokens.length; i++) {
      var token = tokens[i];
      if (/^[\u3131-\u314e]+$/.test(token)) {
        // 초성만 입력한 경우(예: ㄱㄱ → 감귤): 상품명의 초성을 만들어 견준다
        if (chosung === null) {
          chosung = toChosung(title);
          chosungTight = chosung.replace(/[^\u3131-\u314e]/g, "");
        }
        if (chosung.indexOf(token) === -1 && chosungTight.indexOf(token) === -1) return false;
      } else if (hay.indexOf(token) === -1) {
        return false;
      }
    }
    return true;
  }

  function sorted(list) {
    var copy = list.slice();
    var key = state.sort;
    function priceKey(deal) {
      return deal.price_num > 0 ? deal.price_num : Infinity; // 가격 미확인 상품은 뒤로
    }
    copy.sort(function (a, b) {
      if (key === "cheap") {
        var pa = priceKey(a);
        var pb = priceKey(b);
        if (pa === pb) return (b.discount_num || 0) - (a.discount_num || 0);
        return pa < pb ? -1 : 1;
      }
      if (key === "expensive") {
        var ea = a.price_num > 0 ? a.price_num : -1;
        var eb = b.price_num > 0 ? b.price_num : -1;
        return eb - ea;
      }
      if ((b.discount_num || 0) !== (a.discount_num || 0)) {
        return (b.discount_num || 0) - (a.discount_num || 0);
      }
      var ca = priceKey(a);
      var cb = priceKey(b);
      if (ca === cb) return 0;
      return ca < cb ? -1 : 1;
    });
    return copy;
  }

  /* ------------------------------------------------------------ cards --- */

  function lowLabel(deal) {
    return "최근 " + deal.low_days + "일 최저가";
  }

  function threadsText(deal) {
    var stamp = (state.data && state.data.updated_label) || "";
    var lines = [
      "[쿠팡 파트너스 활동으로 수수료를 받을 수 있어요]",
      "🔥 " + deal.title,
      lowLabel(deal) + " · " + deal.price + (deal.discount ? " (" + deal.discount + " 할인)" : ""),
      (stamp ? stamp + " 기준, " : "") + "바른핫딜 가격 기록으로 본 최저가예요.",
      "가격은 매시간 바뀌니 결제 전에 최종 금액을 꼭 확인하세요.",
      dealUrl(deal)
    ];
    return lines.join("\n");
  }

  function cardOf(deal, store) {
    var pct = String(deal.discount || "").replace("%", "").trim();
    var isToss = store === "toss";
    var url = isToss ? tossUrl(deal) : dealUrl(deal);
    var key = keyOf(deal);
    var wished = isWished(key);
    var tags = [];
    if (deal.is_low) tags.push('<span class="tag tag--low">📉 ' + esc(lowLabel(deal)) + "</span>");
    if (deal.rocket && !isToss) tags.push('<span class="tag tag--rocket">로켓배송</span>');
    if (deal.category) tags.push('<span class="tag tag--cat">' + esc(deal.category) + "</span>");

    var priceBits = [];
    if (deal.price_unknown) {
      priceBits.push('<span class="price__now price__now--tbd">' + esc(deal.price) + "</span>");
    } else {
      priceBits.push('<span class="price__now">' + esc(deal.price) + "</span>");
    }
    if (deal.orig_price) {
      priceBits.push('<span class="price__was">' + esc(deal.orig_price) + "</span>");
    }
    if (deal.price_label) {
      priceBits.push('<span class="price__label">' + esc(deal.price_label) + "</span>");
    }
    if (deal.unit) {
      priceBits.push('<span class="price__unit">' + esc(deal.unit) + "</span>");
    }

    var note = deal.note || "";
    if (deal.saved) {
      note = "지금 목록에 없는 상품이에요. 가격이 바뀌었을 수 있어요.";
    } else if (!note && isToss && !deal.price_unknown) {
      note = deal.manual
        ? "토스쇼핑 가격은 바뀔 수 있어요. 결제 전에 확인해 주세요."
        : "표시 가격은 쿠팡 기준이에요. 토스쇼핑 가격은 다를 수 있어요.";
    }

    var heart = '<button type="button" class="heart' + (wished ? " is-on" : "") + '" data-wish="' +
      esc(key) + '" aria-pressed="' + (wished ? "true" : "false") + '" aria-label="' +
      (wished ? "찜 해제" : "찜하기") + '">' +
      '<svg class="ico ico--heart" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.2C9 18 5 14.6 3.8 11.1 2.8 7.9 5 5.4 7.8 5.4c1.7 0 3 .8 4.2 2.4 1.2-1.6 2.5-2.4 4.2-2.4 2.8 0 5 2.5 4 5.7-1.2 3.5-5.2 6.9-8.2 9.1Z"/></svg>' +
      "</button>";

    var buyButton = isToss
      ? '<a class="buy buy--toss" data-seen="' + esc(key) + '" href="' + esc(url) +
          '" target="_blank" rel="noopener noreferrer sponsored">토스쇼핑에서 보기</a>'
      : '<a class="buy" data-seen="' + esc(key) + '" href="' + esc(url) +
          '" target="_blank" rel="noopener noreferrer sponsored">' +
          '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h2l2.2 9.2A2 2 0 0 0 10.1 17h7.2a2 2 0 0 0 2-1.6L21 8H7"/><circle cx="10.5" cy="20" r="1.3"/><circle cx="17.5" cy="20" r="1.3"/></svg>' +
          "쿠팡에서 보기</a>";

    return '<article class="card' + (wished ? " is-wished" : "") + '">' +
      '<div class="card__top">' +
        '<div class="card__badges">' +
          (pct ? '<span class="off">' + esc(pct) + "<small>%</small></span>" : "") +
          tags.join("") +
        "</div>" +
        heart +
      "</div>" +
      '<h2 class="card__title"><a class="card__title-link" data-seen="' + esc(key) + '" href="' + esc(url) +
        '" target="_blank" rel="noopener noreferrer sponsored">' + esc(deal.title) + "</a></h2>" +
      (deal.info ? '<p class="card__info">' + esc(deal.info) + "</p>" : "") +
      '<div class="price">' + priceBits.join("") + "</div>" +
      (note ? '<p class="alt-note">' + esc(note) + "</p>" : "") +
      '<div class="card__cta">' +
        buyButton +
        '<button type="button" class="copy" data-url="' + esc(url) + '">링크 복사</button>' +
      "</div>" +
      (deal.is_low && !isToss
        ? '<button type="button" class="copy copy--post" data-post="' + esc(deal.product_id) + '">스레드 글 복사</button>'
        : "") +
    "</article>";
  }

  function renderTossPages() {
    var tossTab = state.tab === "toss";
    if (el.tossNotice) el.tossNotice.hidden = !tossTab;
    var show = tossTab && state.tossPages.length > 0;
    el.tossPages.hidden = !show;
    if (!show) return;
    el.tossPages.innerHTML = state.tossPages.map(function (page) {
      return '<a class="toss-page" href="' + esc(page.link) + '" target="_blank" rel="noopener noreferrer sponsored">' +
        '<span class="toss-page__title">' + esc(page.title) + "</span>" +
        (page.desc ? '<span class="toss-page__desc">' + esc(page.desc) + "</span>" : "") +
        '<span class="toss-page__go">토스쇼핑에서 보기 ›</span>' +
      "</a>";
    }).join("");
  }

  function renderDeals() {
    var deals = pool();
    var list = sorted(deals.filter(matches));
    // 토스 탭에 상품이 하나도 없으면(페이지 링크만 있으면) 검색·필터·정렬은 숨긴다
    var bare = state.tab === "toss" && tabPool().length === 0;
    var savedView = state.filter === "wish" || state.filter === "recent";

    renderTossPages();
    el.bar.hidden = bare;
    if (el.searchHint) el.searchHint.hidden = bare;
    el.chips.hidden = bare && !savedView;
    el.sortbar.hidden = bare;
    el.result.textContent = list.length + "개 상품" +
      (state.filter === "wish" ? " · 찜" : state.filter === "recent" ? " · 최근 본" : "");
    state.viewIndex = {};
    list.forEach(function (deal) {
      state.viewIndex[keyOf(deal)] = { deal: deal, store: storeOf(deal) };
    });
    el.grid.innerHTML = list.map(function (deal) {
      return cardOf(deal, storeOf(deal));
    }).join("");
    if (list.length) {
      el.empty.hidden = true;
    } else {
      el.empty.hidden = bare;
      el.empty.textContent = state.filter === "wish"
        ? "찜한 상품이 아직 없어요. 카드의 하트(♡)를 눌러 담아 보세요."
        : state.filter === "recent"
          ? "최근 본 상품이 없어요. '쿠팡에서 보기'·'토스쇼핑에서 보기'를 누르면 여기에 모여요."
          : "조건에 맞는 핫딜이 없어요. 필터를 풀어 보세요.";
    }
  }

  function renderToss() {
    var count = tossDeals().length;
    var any = count > 0 || state.tossPages.length > 0;
    el.tossCount.textContent = String(count);
    el.tossCount.hidden = count === 0;
    el.tossTab.hidden = !any;
    if (!any && state.tab === "toss") showTab("deals", false);
  }

  /* ------------------------------------------------------------- list --- */

  function renderTrends(trends) {
    if (!trends.length) {
      el.trends.innerHTML = '<li><div class="item"><div class="item__body"><p class="item__title">오늘의 키워드를 모으는 중이에요.</p></div></div></li>';
      return;
    }
    el.trends.innerHTML = trends.map(function (item) {
      var hot = item.rank <= 3 ? " item--hot" : "";
      var meta = [];
      if (item.category) meta.push('<span class="tag tag--cat">' + esc(item.category) + "</span>");
      if (item.news_source) meta.push('<span>' + esc(item.news_source) + "</span>");
      var news = item.news_title
        ? '<p class="item__news">' + esc(item.news_title) + "</p>"
        : "";
      return '<li><a class="item' + hot + '" href="' + esc(item.link) +
        '" target="_blank" rel="noopener noreferrer">' +
        '<span class="item__rank">' + esc(item.rank) + "</span>" +
        '<div class="item__body"><p class="item__title">' + esc(item.keyword) + "</p>" +
        (meta.length ? '<p class="item__meta">' + meta.join("") + "</p>" : "") +
        news + "</div></a></li>";
    }).join("");
  }

  function renderCommunity(items) {
    if (!items.length) {
      el.community.innerHTML = '<li><div class="item"><div class="item__body"><p class="item__title">오늘은 보여드릴 이야기가 없어요.</p></div></div></li>';
      return;
    }
    el.community.innerHTML = items.map(function (item) {
      var hot = item.rank <= 3 ? " item--hot" : "";
      var meta = [];
      if (item.source) meta.push("<span>" + esc(item.source) + "</span>");
      if (item.category) meta.push('<span class="tag tag--cat">' + esc(item.category) + "</span>");
      return '<li><a class="item' + hot + '" href="' + esc(item.url) +
        '" target="_blank" rel="noopener noreferrer">' +
        '<span class="item__rank">' + esc(item.rank) + "</span>" +
        '<div class="item__body"><p class="item__title">' + esc(item.title) + "</p>" +
        (meta.length ? '<p class="item__meta">' + meta.join("") + "</p>" : "") +
        "</div></a></li>";
    }).join("");
  }

  /* ------------------------------------------------------------- tabs --- */

  function showTab(name, updateHash) {
    var known = ["deals", "toss", "issues", "community", "guide"];
    if (known.indexOf(name) === -1) name = "deals";
    if (name === "toss" && state.data && el.tossTab.hidden) name = "deals";
    var shopChanged = (state.tab === "toss") !== (name === "toss");
    state.tab = name;

    // 핫딜·토스 탭은 같은 화면(검색·카테고리·정렬)을 쓰고 상품만 쇼핑몰별로 바뀐다
    var panelName = name === "toss" ? "deals" : name;
    ["deals", "issues", "community", "guide"].forEach(function (key) {
      var panel = document.getElementById("panel-" + key);
      if (panel) panel.hidden = key !== panelName;
    });
    el.tabs.forEach(function (tab) {
      var on = tab.getAttribute("data-tab") === name;
      tab.classList.toggle("is-on", on);
      tab.setAttribute("aria-selected", on ? "true" : "false");
    });
    if (shopChanged && state.data) {
      state.filter = "all";
      state.query = "";
      el.search.value = "";
      buildChips();
      renderDeals();
    }

    if (updateHash !== false) {
      try {
        history.replaceState(null, "", name === "deals" ? location.pathname : "#" + name);
      } catch (error) { /* 사파리 파일 모드 등에서 무시 */ }
    }
    window.scrollTo({ top: 0, behavior: "auto" });
  }

  /* ----------------------------------------------------------- events --- */

  el.tabs.forEach(function (tab) {
    tab.addEventListener("click", function () {
      showTab(tab.getAttribute("data-tab"));
    });
  });

  el.chips.addEventListener("click", function (event) {
    var chip = event.target.closest(".chip");
    if (!chip) return;
    state.filter = chip.getAttribute("data-filter");
    buildChips();
    renderDeals();
  });

  function onCardClick(event) {
    var button = event.target.closest(".copy");
    if (!button) return;
    var postId = button.getAttribute("data-post");
    if (postId) {
      var deal = ((state.data && state.data.deals) || []).filter(function (item) {
        return String(item.product_id) === postId;
      })[0];
      if (deal) copyText(threadsText(deal), "스레드 글을 복사했어요");
      return;
    }
    copyText(button.getAttribute("data-url"));
  }

  el.grid.addEventListener("click", function (event) {
    var heart = event.target.closest(".heart");
    if (heart) {
      toggleWish(heart.getAttribute("data-wish"));
      return;
    }
    var buy = event.target.closest(".buy");
    var titleLink = event.target.closest(".card__title-link");
    if (buy || titleLink) {
      // 상품을 보러 나가는 순간을 '최근 본 상품'에 남긴다 (새 창으로 열리므로 이 화면은 그대로)
      var opener = buy || titleLink;
      var seen = state.viewIndex[opener.getAttribute("data-seen")];
      if (seen) markSeen(seen.deal, seen.store);
      return;
    }
    onCardClick(event);
  });

  var searchTimer = null;
  el.search.addEventListener("input", function () {
    clearTimeout(searchTimer);
    var value = el.search.value;
    searchTimer = setTimeout(function () {
      state.query = value;
      renderDeals();
    }, 120);
  });

  el.sort.addEventListener("change", function () {
    state.sort = el.sort.value;
    renderDeals();
  });

  el.share.addEventListener("click", function () {
    var url = location.origin + location.pathname;
    var payload = {
      title: "바른핫딜 — 오늘의 쿠팡 핫딜",
      text: "오늘 뜬 쿠팡 핫딜 모아봤어요",
      url: url
    };
    if (navigator.share) {
      navigator.share(payload).catch(function () { /* 사용자가 취소 */ });
    } else {
      copyText(url);
    }
  });

  el.retry.addEventListener("click", start);

  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState !== "visible" || !state.data) return;
    if (hoursSince(state.data.updated_at) < 0.25) return; // 15분 이내면 그대로
    fetchData().then(function (data) {
      state.data = data;
      applyLinks(data);
      renderAll();
    }).catch(function () { /* 조용히 넘어간다 */ });
  });

  /* ------------------------------------------------------------- boot --- */

  state.wish = storageGet(STORE_WISH);
  state.recent = storageGet(STORE_RECENT);
  showTab((location.hash || "").replace("#", "") || "deals", false);
  start();
})();
