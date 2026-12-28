"use strict";

{
  const launcher = document.querySelector("#notebooks");
  const dialog = document.querySelector("#notebook-dialog");
  const list = document.querySelector("#notebook-list");
  const form = document.querySelector("#new-notebook");
  const name = document.querySelector("#notebook-name");
  const error = document.querySelector("#notebook-error");

  function row(book) {
    const button = document.createElement("button");
    const title = document.createElement("span");
    title.textContent = book.name;
    button.append(title);
    button.title = "Open " + book.name;
    button.onclick = () => launch({id: book.id});
    return button;
  }

  launcher.onclick = async () => {
    if (dialog.open) return;
    error.textContent = "";
    list.textContent = "Loading notebooks…";
    dialog.showModal();
    const controller = new AbortController();
    dialog.onclose = () => controller.abort();
    try {
      const response = await fetch("/notebooks", {signal: controller.signal});
      if (!response.ok) {
        list.textContent = await response.text() || "Could not load notebooks.";
        return;
      }
      const books = await response.json();
      list.replaceChildren(...books.map(row));
    } catch (e) {
      if (e.name !== "AbortError") list.textContent = "Could not load notebooks.";
    }
  };
  document.querySelector("#close-notebooks").onclick = () => dialog.close();

  async function launch(body) {
    if (launcher.disabled) return;
    launcher.disabled = list.inert = form.inert = true;
    error.textContent = "";
    try {
      const response = await fetch("/notebooks", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify(body)
      });
      if (response.status !== 202) {
        error.textContent = await response.text() || "Could not open this notebook.";
        return;
      }
      const book = await response.json();
      dialog.close();
      form.reset();
      notice("Opening " + book.name + " in Kindle. Allow up to 40 seconds.", 18000);
      afterAction(40000);
    } catch {
      error.textContent = "Could not reach the notebook launcher. Try again.";
    } finally {
      launcher.disabled = list.inert = form.inert = false;
      if (!dialog.open) launcher.focus();
    }
  }

  form.onsubmit = event => {
    event.preventDefault();
    launch({name: name.value.trim(), template: "plain"});
  };
}
