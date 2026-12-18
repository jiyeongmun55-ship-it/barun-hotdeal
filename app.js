/* 바른핫딜 — 화면 로직 (외부 라이브러리 없음) */
(function () {
  "use strict";

  var state = {
    data: null,
    links: {},
    toss: {},
    tossItems: [],
    tossPages: [],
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

  function checkedLabel(text) {
    var match = /^(\d{4})-(\d{1,2})-(\d{1,2})/.exec(String(text || ""));
    return match ? Number(match[2]) + "월 " + Number(match[3]) + "일 확인 가격" : "";
  }

  // toss.json 의 items 를 핫딜 카드와 같은 모양으로 바꾼다. 이름·가격·https 링크가 없으면 건너뜀
  function normalizeTossItems(json) {
    var items = json && Array.isArray(json.items) ? json.items : [];
    var out = [];
    items.forEach(function (item, index) {
      if (!item || typeof item !== "object") return;
      var title = String(item.title || "").trim();
      var link = String(item.link || "").trim();
      var price = toWon(item.price);
      if (!title || !price || !/^https:\/\//i.test(link)) return;
      var orig = toWon(item.orig_price);
      if (orig <= price) orig = 0;
      var discount = orig ? Math.round((1 - price / orig) * 1000) / 10 : 0;
      out.push({
        product_id: "toss-" + index,
        manual: true,
        title: title,
        category: String(item.category || "").trim() || classify(title),
        price: wonText(price),
        price_num: price,
        orig_price: orig ? wonText(orig) : "",
        orig_num: orig,
        discount: discount ? discount + "%" : "",
        discount_num: discount,
        price_label: checkedLabel(item.checked),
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
  function pool() {
    var deals = (state.data && state.data.deals) || [];
    if (state.tab !== "toss") return deals;
    return tossDeals();
  }

  function buildChips() {
    var deals = pool();
    var chips = [
      { key: "all", label: "전체" },
      { key: "big", label: "🔥 60% 이상" }
    ];
    // 로켓배송은 쿠팡 전용이라 핫딜 탭에서만 보여준다
    if (state.tab !== "toss") chips.splice(1, 0, { key: "rocket", label: "🚚 로켓배송" });
    if (deals.some(function (deal) { return deal.is_low; })) {
      chips.splice(1, 0, { key: "low", label: "📉 최저가" });
    }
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

  function matches(deal) {
    if (state.filter === "rocket" && !deal.rocket) return false;
    if (state.filter === "big" && (deal.discount_num || 0) < 60) return false;
    if (state.filter === "low" && !deal.is_low) return false;
    if (state.filter.indexOf("cat:") === 0 &&
        deal.category !== state.filter.slice(4)) return false;

    var query = state.query.trim().toLowerCase();
    if (!query) return true;
    var hay = (deal.title || "") + " " + (deal.category || "");
    return hay.toLowerCase().indexOf(query) !== -1;
  }

  function sorted(list) {
    var copy = list.slice();
    var key = state.sort;
    copy.sort(function (a, b) {
      if (key === "cheap") return (a.price_num || 0) - (b.price_num || 0);
      if (key === "expensive") return (b.price_num || 0) - (a.price_num || 0);
      if ((b.discount_num || 0) !== (a.discount_num || 0)) {
        return (b.discount_num || 0) - (a.discount_num || 0);
      }
      return (a.price_num || 0) - (b.price_num || 0);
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

  function cardOf(deal) {
    var pct = String(deal.discount || "").replace("%", "").trim();
    var isToss = state.tab === "toss";
    var url = isToss ? tossUrl(deal) : dealUrl(deal);
    var tags = [];
    if (deal.is_low) tags.push('<span class="tag tag--low">📉 ' + esc(lowLabel(deal)) + "</span>");
    if (deal.rocket && !isToss) tags.push('<span class="tag tag--rocket">로켓배송</span>');
    if (deal.category) tags.push('<span class="tag tag--cat">' + esc(deal.category) + "</span>");

    var priceBits = ['<span class="price__now">' + esc(deal.price) + "</span>"];
    if (deal.orig_price) {
      priceBits.push('<span class="price__was">' + esc(deal.orig_price) + "</span>");
    }
    if (deal.price_label) {
      priceBits.push('<span class="price__label">' + esc(deal.price_label) + "</span>");
    }
    if (deal.unit) {
      priceBits.push('<span class="price__unit">' + esc(deal.unit) + "</span>");
    }

    var buyButton = isToss
      ? '<a class="buy buy--toss" href="' + esc(url) + '" target="_blank" rel="noopener noreferrer sponsored">' +
          "토스쇼핑에서 보기</a>"
      : '<a class="buy" href="' + esc(url) + '" target="_blank" rel="noopener noreferrer sponsored">' +
          '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h2l2.2 9.2A2 2 0 0 0 10.1 17h7.2a2 2 0 0 0 2-1.6L21 8H7"/><circle cx="10.5" cy="20" r="1.3"/><circle cx="17.5" cy="20" r="1.3"/></svg>' +
          "쿠팡에서 보기</a>";

    return '<article class="card">' +
      '<div class="card__top">' +
        (pct ? '<span class="off">' + esc(pct) + "<small>%</small></span>" : "") +
        tags.join("") +
      "</div>" +
      '<h2 class="card__title">' + esc(deal.title) + "</h2>" +
      '<div class="price">' + priceBits.join("") + "</div>" +
      (isToss
        ? '<p class="alt-note">' + (deal.manual
            ? "토스쇼핑 가격은 바뀔 수 있어요. 결제 전에 확인해 주세요."
            : "표시 가격은 쿠팡 기준이에요. 토스쇼핑 가격은 다를 수 있어요.") + "</p>"
        : "") +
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
    var show = state.tab === "toss" && state.tossPages.length > 0;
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
    var bare = state.tab === "toss" && deals.length === 0;

    renderTossPages();
    el.bar.hidden = bare;
    el.chips.hidden = bare;
    el.sortbar.hidden = bare;
    el.result.textContent = list.length + "개 상품";
    el.grid.innerHTML = list.map(cardOf).join("");
    el.empty.hidden = bare || list.length > 0;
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
    var known = ["deals", "toss", "issues", "community"];
    if (known.indexOf(name) === -1) name = "deals";
    if (name === "toss" && state.data && el.tossTab.hidden) name = "deals";
    var shopChanged = (state.tab === "toss") !== (name === "toss");
    state.tab = name;

    // 핫딜·토스 탭은 같은 화면(검색·카테고리·정렬)을 쓰고 상품만 쇼핑몰별로 바뀐다
    var panelName = name === "toss" ? "deals" : name;
    ["deals", "issues", "community"].forEach(function (key) {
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

  el.grid.addEventListener("click", onCardClick);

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

  showTab((location.hash || "").replace("#", "") || "deals", false);
  start();
})();
