"use strict";

const form = document.getElementById("lookup");
const input = document.getElementById("name");
const reply = document.getElementById("reply");
const button = form.querySelector("button");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (button.disabled) return;
  reply.textContent = "";
  button.disabled = true;
  let problem = "We couldn’t reach the invitation just now. Please check your connection and try again.";
  try {
    const response = await fetch("/api/guest/lookup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: input.value }),
    });
    if (response.ok) {
      // Fade the panel away; the next page starts on the same background and fades its own in.
      document.body.classList.add("leaving");
      setTimeout(() => location.assign("/invitation"), 500);
      return;
    }
    problem = (await response.json()).error;
  } catch { /* keep the connection message */ }
  reply.textContent = problem;
  button.disabled = false;
  input.focus();
  input.select();
});

// Coming back with the browser's Back button can restore the page as it was left: faded and disabled.
addEventListener("pageshow", () => {
  button.disabled = false;
  document.body.classList.remove("leaving");
});
