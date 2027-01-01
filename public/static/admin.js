"use strict";

const $ = (id) => document.getElementById(id);
let guests = [];

async function api(method, path = "", data) {
  let response;
  try {
    response = await fetch(`/api/admin/guests${path}`, {
      method,
      cache: "no-store",
      headers: data ? { "Content-Type": "application/json" } : {},
      body: data && JSON.stringify(data),
    });
  } catch {
    throw new Error("Couldn’t reach the server. Check your connection and try again.");
  }
  if (response.status === 204) return null;
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(result.error || "Something went wrong. Please try again.");
  return result;
}

const say = (text) => { $("status").textContent = text; };

// Runs a form's request once at a time and shows any problem inside that form.
async function submit(form, action) {
  const button = form.querySelector("[type=submit]");
  const reply = form.querySelector(".reply");
  if (button.disabled) return;
  button.disabled = true;
  reply.textContent = "";
  try {
    await action(Object.fromEntries(new FormData(form)));
  } catch (error) {
    reply.textContent = error.message;
  }
  button.disabled = false;
}

function row(guest) {
  const item = $("row").content.firstElementChild.cloneNode(true);
  const view = item.querySelector(".view");
  const edit = item.querySelector(".edit");
  item.querySelector("h3").textContent = guest.display_name;
  item.querySelector(".message").textContent = guest.personal_message;

  const toggle = (editing) => { view.hidden = editing; edit.hidden = !editing; };
  const on = (name, action) =>
    item.querySelector(`[data-do=${name}]`).addEventListener("click", action);
  for (const name of ["edit", "delete"]) {
    item.querySelector(`[data-do=${name}]`).setAttribute(
      "aria-label", `${name === "edit" ? "Edit" : "Delete"} ${guest.display_name}`);
  }

  on("edit", () => {
    edit.display_name.value = guest.display_name;
    edit.personal_message.value = guest.personal_message;
    toggle(true);
    edit.display_name.focus();
  });
  on("cancel", () => { toggle(false); item.querySelector("[data-do=edit]").focus(); });
  on("delete", () => remove(guest));
  edit.addEventListener("submit", (event) => {
    event.preventDefault();
    submit(edit, async (data) => {
      const saved = (await api("PATCH", `/${guest.id}`, data)).guest;
      guests = guests.map((other) => (other.id === saved.id ? saved : other));
      render();
      say(`Saved changes to ${saved.display_name}.`);
    });
  });
  return item;
}

function render() {
  $("guests").replaceChildren(...guests.map(row));
  $("total").textContent = guests.length ? `(${guests.length})` : "";
  $("empty").hidden = guests.length > 0;
}

function remove(guest) {
  const dialog = $("confirm");
  $("confirm-title").textContent = `Delete ${guest.display_name}?`;
  dialog.returnValue = "";
  dialog.onclose = async () => {
    if (dialog.returnValue !== "delete") return;
    try {
      await api("DELETE", `/${guest.id}`);
      guests = guests.filter((other) => other.id !== guest.id);
      render();
      say(`Deleted ${guest.display_name}.`);
    } catch (error) {
      say(error.message);
    }
  };
  dialog.showModal();
}

$("add").addEventListener("submit", (event) => {
  event.preventDefault();
  submit($("add"), async (data) => {
    const { guest } = await api("POST", "", data);
    guests = [guest, ...guests];
    render();
    $("add").reset();
    $("add-name").focus();
    say(`Added ${guest.display_name}. Their invitation is ready.`);
  });
});

api("GET").then((data) => { guests = data.guests; render(); }, (error) => say(error.message));
