(function () {
  "use strict";

  async function copyText(text, button) {
    try {
      await navigator.clipboard.writeText(text);
    } catch (error) {
      const area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      document.execCommand("copy");
      document.body.removeChild(area);
    }

    if (!button) return;
    const original = button.textContent;
    button.textContent = "Copied!";
    button.disabled = true;
    window.setTimeout(() => {
      button.textContent = original;
      button.disabled = false;
    }, 1600);
  }

  document.querySelectorAll("pre").forEach((pre) => {
    if (pre.closest(".quickstart")) return;
    if (pre.dataset.wrapped === "true") return;

    const wrap = document.createElement("div");
    wrap.className = "code-wrap";
    pre.parentNode.insertBefore(wrap, pre);
    wrap.appendChild(pre);
    pre.dataset.wrapped = "true";

    const button = document.createElement("button");
    button.type = "button";
    button.className = "copy";
    button.textContent = "Copy";
    button.addEventListener("click", () => copyText(pre.innerText, button));
    wrap.appendChild(button);
  });

  const quickStartButton = document.querySelector('[data-copy-target="quickstart"]');
  if (quickStartButton) {
    quickStartButton.addEventListener("click", () => {
      const source = document.getElementById("quickstart");
      if (source) copyText(source.innerText, quickStartButton);
    });
  }

  const tocLinks = Array.from(document.querySelectorAll(".toc a[href^='#']"));
  const headings = Array.from(document.querySelectorAll(".article h2, .article h3"));
  if (!tocLinks.length || !headings.length) return;

  const setActive = (id) => {
    tocLinks.forEach((link) => {
      if (link.getAttribute("href") === "#" + id) {
        link.setAttribute("aria-current", "true");
      } else {
        link.removeAttribute("aria-current");
      }
    });
  };

  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) setActive(entry.target.id);
        });
      },
      { rootMargin: "-12% 0px -72% 0px", threshold: 0 }
    );
    headings.forEach((heading) => {
      if (heading.id) observer.observe(heading);
    });
  } else {
    window.addEventListener("scroll", () => {
      let current = headings[0] && headings[0].id;
      headings.forEach((heading) => {
        if (heading.getBoundingClientRect().top < 160) current = heading.id;
      });
      if (current) setActive(current);
    });
  }
})();