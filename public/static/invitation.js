"use strict";

const $ = (id) => document.getElementById(id);
const calm = matchMedia("(prefers-reduced-motion: reduce)");

// ---------- this guest's words ----------

async function getJson(url) {
  const response = await fetch(url, { cache: "no-store" });
  if (response.status === 401) {
    location.replace("/");
    return new Promise(() => {}); // the page is leaving
  }
  if (!response.ok) throw new Error(String(response.status));
  return response.json();
}

async function load() {
  try {
    const guest = await getJson("/api/guest/invitation");
    for (const slot of document.querySelectorAll("[data-name]")) slot.textContent = guest.name;
    $("message").textContent = guest.message;
    $("google").href = guest.calendar_url;
    $("photo").src = "/api/guest/photo";
    $("open").disabled = false;
    document.body.classList.add("ready");
  } catch {
    document.body.classList.add("ready");
    $("trouble").textContent = "Your invitation didn’t load. Please check your connection and refresh the page.";
  }
}

// ---------- cover ----------

function openCover() {
  if (document.body.classList.contains("opening")) return;
  document.body.classList.add("opening");
  scrollTo(0, 0);
  setTimeout(() => {
    $("cover").remove();
    document.body.classList.remove("sealed", "opening");
    $("story").inert = false;
    $("couple-title").focus({ preventScroll: true });
    watchReveals();
    showHint();
  }, calm.matches ? 800 : 2300);
}

// ---------- reveal once on entering the viewport ----------

function watchReveals() {
  const seen = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.classList.add("shown");
      seen.unobserve(entry.target);
    }
  }, { rootMargin: "0px 0px -8% 0px" });
  for (const element of document.querySelectorAll(".reveal")) seen.observe(element);
}

// ---------- scroll hint: only while the guest is still at the top ----------

function showHint() {
  const update = () => $("hint").classList.toggle("on", scrollY < 40);
  addEventListener("scroll", update, { passive: true });
  update();
}

// ---------- countdown: whole days in Asia/Dhaka, never an exact start time ----------

const NIKAH_DAY = Date.UTC(2027, 0, 22);
const dhaka = new Intl.DateTimeFormat("en-US", {
  timeZone: "Asia/Dhaka", year: "numeric", month: "numeric", day: "numeric",
});

function daysLeft(now) {
  const part = Object.fromEntries(dhaka.formatToParts(now).map((p) => [p.type, Number(p.value)]));
  return Math.round((NIKAH_DAY - Date.UTC(part.year, part.month - 1, part.day)) / 86400000);
}

function showCountdown() {
  const days = daysLeft(new Date());
  $("countdown").classList.toggle("words", days <= 0);
  if (days > 0) {
    $("count").textContent = days;
    $("count-label").textContent = `${days === 1 ? "day" : "days"} until Nikah day`;
  } else if (days === 0) {
    $("count").textContent = "Today";
    $("count-label").textContent = "is Nikah day";
  } else {
    $("count").textContent = "With gratitude";
    $("count-label").textContent = "Nikah day has passed. Thank you for your love and prayers.";
  }
}

// ---------- venue: fetched only when asked for ----------

async function revealVenue() {
  const button = $("venue-open");
  button.disabled = true;
  $("venue-trouble").textContent = "";
  try {
    const venue = await getJson("/api/guest/venue");
    $("venue-name").textContent = venue.name;
    $("venue-link").href = venue.url;
    button.setAttribute("aria-expanded", "true");
    $("venue").hidden = false;
    button.hidden = true;
    $("venue-name").focus({ preventScroll: true });
  } catch {
    button.disabled = false;
    $("venue-trouble").textContent = "The venue didn’t load. Please tap again.";
  }
}

history.scrollRestoration = "manual";
$("open").addEventListener("click", openCover);
$("venue-open").addEventListener("click", revealVenue);
showCountdown();
setInterval(showCountdown, 30000);
load();
