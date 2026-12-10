for (const details of document.querySelectorAll("[data-internal-id]")) {
    const code = details.querySelector("code");
    const copy = details.querySelector("button");
    const status = details.querySelector("[role='status']");
    copy.hidden = false;
    copy.addEventListener("click", async () => {
        try {
            await navigator.clipboard.writeText(code.textContent.trim());
            status.textContent = "UUID скопирован.";
        } catch {
            const range = document.createRange();
            range.selectNodeContents(code);
            const selection = window.getSelection();
            selection.removeAllRanges();
            selection.addRange(range);
            status.textContent = "UUID выделен. Скопируйте его вручную.";
        }
    });
}
