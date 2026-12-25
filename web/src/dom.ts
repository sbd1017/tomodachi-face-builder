// Minimal DOM builder: h("div", {class: "x", onclick: fn}, child, "text", null).

type Child = Node | string | number | null | undefined | false;
type Attrs = Record<string, unknown>;

export function h(tag: string, attrs: Attrs = {}, ...children: Child[]): HTMLElement {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on") && typeof value === "function") {
      el.addEventListener(key.slice(2), value as EventListener);
    } else if (key === "value" && (el instanceof HTMLInputElement || el instanceof HTMLSelectElement || el instanceof HTMLTextAreaElement)) {
      el.value = String(value);
      el.setAttribute("value", String(value));
    } else if (key === "checked" && el instanceof HTMLInputElement) {
      el.checked = !!value;
    } else if (key === "selected" && el instanceof HTMLOptionElement) {
      el.selected = !!value;
    } else if (value === true) {
      el.setAttribute(key, "");
    } else {
      el.setAttribute(key, String(value));
    }
  }
  for (const child of children) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : String(child));
  }
  return el;
}

export function clear(el: Element): void {
  while (el.firstChild) el.firstChild.remove();
}

/** The file just chosen. The input is emptied, so choosing the same file again counts as a new choice. */
export function picked(e: Event): File | undefined {
  const input = e.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = "";
  return file;
}
