(page) => new Promise((done) => {
  const host = document.createElement("div");
  const make = (css) => {
    const el = document.createElement("div");
    el.style.cssText = css;
    return el;
  };
  host.popover = "manual";
  host.style.cssText = "all:initial;position:fixed;inset:0;width:auto;height:auto;margin:0;padding:0;border:0;background:none;overflow:hidden;pointer-events:none;z-index:2147483647";
  const frame = make("position:absolute;display:none;box-sizing:border-box;border:2px solid #2f6fd6;border-radius:2px;background:rgba(47,111,214,.12)");
  const label = make("position:absolute;display:none;max-width:90%;box-sizing:border-box;padding:3px 7px;border-radius:5px;background:#2f6fd6;color:#fff;font:500 12px/16px ui-monospace,monospace;white-space:nowrap;overflow:hidden;text-overflow:ellipsis");
  host.attachShadow({ mode: "closed" }).append(frame, label);
  document.documentElement.append(host);
  host.showPopover?.();

  let at = null;
  let spot = null;
  const under = (x, y) => {
    let el = document.elementFromPoint(x, y);
    for (let inner = el; inner?.shadowRoot; el = inner) {
      const next = inner.shadowRoot.elementFromPoint(x, y);
      if (!next || next === inner) break;
      inner = next;
    }
    return el;
  };
  const show = () => {
    if (!spot) return;
    at = under(...spot);
    frame.style.display = label.style.display = at ? "block" : "none";
    if (!at) return;
    const box = at.getBoundingClientRect();
    // around the element, and inside the page where the element touches its edge
    const [left, up] = [box.x, box.y].map((n) => (n >= 0 ? Math.max(n - 2, 0) : n - 2));
    const right = box.right <= innerWidth ? Math.min(box.right + 2, innerWidth) : box.right + 2;
    const down = box.bottom <= innerHeight ? Math.min(box.bottom + 2, innerHeight) : box.bottom + 2;
    Object.assign(frame.style, { left: `${left}px`, top: `${up}px`, width: `${right - left}px`, height: `${down - up}px` });
    label.textContent = `${called(at)}  ${Math.round(box.width)} x ${Math.round(box.height)}`;
    const above = box.y - label.offsetHeight - 4;
    const top = above >= 2 ? above : box.bottom + 4 + label.offsetHeight <= innerHeight ? box.bottom + 4 : Math.max(box.y, 0) + 6;
    label.style.top = `${top}px`;
    label.style.left = `${Math.max(Math.min(box.x, innerWidth - label.offsetWidth - 2), 2)}px`;
  };
  addEventListener("scroll", show, true);
  addEventListener("resize", show);
  page.on("move", (x, y) => { spot = [x, y]; show(); });
  page.on("click", (x, y) => {
    spot = [x, y];
    show();
    if (!at) return;
    const box = at.getBoundingClientRect();
    page.element = at;
    done({
      tag: at.localName,
      selector: selector(at),
      text: cut((at.innerText ?? at.textContent ?? "").replace(/\s+/g, " ").trim(), 500),
      html: cut(at.outerHTML.trim(), 2000),
      box: { x: Math.round(box.x), y: Math.round(box.y), width: Math.round(box.width), height: Math.round(box.height) },
    });
  });
  page.on("end", () => {
    removeEventListener("scroll", show, true);
    removeEventListener("resize", show);
    host.remove();
  });

  function cut(text, most) {
    return text.length > most ? `${text.slice(0, most)}...` : text;
  }

  function called(el) {
    return el.localName + (el.id ? `#${el.id}` : el.classList.length ? `.${el.classList[0]}` : "");
  }

  // JSON writes a line break in a way that css reads as the letter n
  function quoted(value) {
    return value.replace(/["\\]/g, "\\$&").replace(/[\x01-\x1f\x7f]/g, (c) => `\\${c.charCodeAt(0).toString(16)} `);
  }

  // one that names only this element in its document or shadow root. " >>> " goes into a shadow root
  function selector(el) {
    const root = el.getRootNode();
    const only = (text) => {
      const found = root.querySelectorAll(text);
      return found.length === 1 && found[0] === el;
    };
    const outside = root instanceof ShadowRoot ? `${selector(root.host)} >>> ` : "";
    const steps = [];
    for (let node = el; node; node = node.parentElement) {
      const [own, sure] = step(node, root);
      steps.unshift(own);
      if (sure || only(steps.join(" > "))) break;
    }
    return outside + steps.join(" > ");
  }

  // [a selector for the element among its siblings, whether nothing else in the root has it]
  function step(el, root) {
    const marks = [el.id && `#${CSS.escape(el.id)}`];
    for (const name of ["data-testid", "data-test", "name", "aria-label"]) {
      const value = el.getAttribute(name);
      if (value && value.length < 80) marks.push(`${CSS.escape(el.localName)}[${name}="${quoted(value)}"]`);
    }
    for (const mark of marks) {
      const found = mark ? root.querySelectorAll(mark) : [];
      if (found.length === 1 && found[0] === el) return [mark, true];
    }
    const own = CSS.escape(el.localName) + [...el.classList].slice(0, 2).map((c) => `.${CSS.escape(c)}`).join("");
    const beside = [...(el.parentNode?.children ?? [])];
    if (beside.filter((other) => other.matches(own)).length < 2) return [own, false];
    const alike = beside.filter((other) => other.localName === el.localName);
    return [`${own}:nth-of-type(${alike.indexOf(el) + 1})`, false];
  }
})
