for (const picker of document.querySelectorAll("[data-course-picker]")) {
    const input = picker.querySelector("[role='combobox']");
    const id = picker.querySelector("input[type='hidden']");
    const list = picker.querySelector("[role='listbox']");
    const status = picker.querySelector("[data-picker-status]");
    const clear = picker.querySelector("[data-picker-clear]");
    const more = picker.querySelector("[data-picker-more]");
    let active = -1;
    let nextPage = null;
    let timer;
    let pending;
    clear.hidden = !input.value;

    function highlight(index) {
        list.children[active]?.setAttribute("aria-selected", "false");
        active = index;
        if (index < 0) {
            input.removeAttribute("aria-activedescendant");
            return;
        }
        const row = list.children[index];
        row.setAttribute("aria-selected", "true");
        input.setAttribute("aria-activedescendant", row.id);
        row.scrollIntoView({block: "nearest"});
    }

    function close() {
        clearTimeout(timer);
        pending?.abort();
        pending = null;
        highlight(-1);
        list.replaceChildren();
        list.hidden = true;
        more.hidden = true;
        nextPage = null;
        input.setAttribute("aria-expanded", "false");
        status.textContent = "";
    }

    function select(result) {
        id.value = result.id;
        input.value = result.label;
        input.setCustomValidity("");
        close();
        clear.hidden = false;
        input.focus();
    }

    async function fetchPage(page) {
        close();
        const controller = new AbortController();
        pending = controller;
        const url = new URL(picker.dataset.coursePicker, location.origin);
        url.search = new URLSearchParams({q: input.value.trim(), page});
        status.textContent = "Поиск курсов…";
        try {
            const response = await fetch(url, {signal: controller.signal});
            if (!response.ok) throw new Error("Course search failed");
            const {results, next_page} = await response.json();
            if (pending !== controller) return;
            results.forEach((result, index) => {
                const row = document.createElement("li");
                row.className = "list-group-item list-group-item-action";
                row.id = `${list.id}-${index}`;
                row.setAttribute("role", "option");
                row.setAttribute("aria-selected", "false");
                row.textContent = result.label;
                row.addEventListener("mousedown", event => event.preventDefault());
                row.addEventListener("click", () => select(result));
                list.append(row);
            });
            list.hidden = !results.length;
            input.setAttribute("aria-expanded", String(!list.hidden));
            nextPage = next_page;
            more.hidden = !nextPage;
            status.textContent = results.length
                ? `Страница ${page} · результатов ${results.length}` : "Курсы не найдены.";
        } catch {
            if (pending === controller) status.textContent = "Поиск недоступен. Повторите попытку.";
        }
    }

    function edit() {
        close();
        id.value = "";
        clear.hidden = !input.value;
        input.setCustomValidity(input.value ? "Выберите курс из списка." : "");
        timer = setTimeout(() => fetchPage(1), 300);
    }

    input.addEventListener("input", edit);
    input.addEventListener("focus", () => {
        if (!id.value && !pending && list.hidden) timer = setTimeout(() => fetchPage(1), 300);
    });
    clear.addEventListener("click", () => {
        input.value = "";
        input.focus();
        edit();
    });
    more.addEventListener("click", () => {
        const page = nextPage;
        input.focus();
        if (page) fetchPage(page);
    });
    picker.addEventListener("focusout", event => {
        if (!picker.contains(event.relatedTarget)) close();
    });
    input.addEventListener("keydown", event => {
        if (event.key === "Escape" && (!list.hidden || pending)) {
            event.preventDefault();
            close();
        } else if (["ArrowDown", "ArrowUp"].includes(event.key) && list.children.length) {
            event.preventDefault();
            const step = event.key === "ArrowDown" ? 1 : -1;
            const last = list.children.length - 1;
            const index = active + step;
            highlight(index < 0 ? last : index > last ? 0 : index);
        } else if (event.key === "Enter" && active >= 0) {
            event.preventDefault();
            list.children[active].click();
        } else if (event.key === "ArrowDown" && list.hidden && !id.value) {
            event.preventDefault();
            fetchPage(1);
        }
    });
}
