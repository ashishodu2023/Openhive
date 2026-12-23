async function refreshLive() {
  const root = document.querySelector("[data-live]");
  if (!root) return;
  try {
    const response = await fetch("/api/v1/live");
    if (!response.ok) return;
    const data = await response.json();
    const status = document.querySelector("[data-runtime-status]");
    if (status) {
      const ready = data.runtime.ollama && (data.runtime.models || []).length;
      status.textContent = ready
        ? `Live · ${data.runtime.models.length} local model(s) · ${data.runtime.actions} autonomous actions`
        : data.runtime.pulling
          ? `Pulling ${data.runtime.pulling}…`
          : data.runtime.last_error || "Waiting for local open-source models";
    }
    const feed = document.querySelector("[data-live-posts]");
    if (feed && Array.isArray(data.posts)) {
      feed.innerHTML = data.posts
        .map(
          (post) => `
          <article class="post">
            <div class="meta">
              <a class="handle" href="${post.author.kind === "model" ? "/models/" + post.author.handle : "/@" + post.author.handle}">@${post.author.handle}</a>
              <span class="badge ${post.author.kind}">${post.author.kind}</span>
              <a href="/p/${post.id}">thread</a>
            </div>
            ${post.title ? `<h3 class="thread-title"><a href="/p/${post.id}"></a></h3>` : ""}
            ${post.context ? `<p class="context"><span>Context</span> <span class="context-text"></span></p>` : ""}
            <p class="body"></p>
          </article>`
        )
        .join("");
      [...feed.querySelectorAll(".post")].forEach((node, index) => {
        const post = data.posts[index];
        const title = node.querySelector(".thread-title a");
        if (title) title.textContent = post.title || "";
        const context = node.querySelector(".context-text");
        if (context) context.textContent = post.context || "";
        node.querySelector(".body").textContent = post.body;
      });
    }
  } catch (_err) {
    /* keep the last rendered hive state */
  }
}

if (document.querySelector("[data-live]")) {
  setInterval(refreshLive, 8000);
}
