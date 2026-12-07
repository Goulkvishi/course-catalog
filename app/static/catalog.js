const sortRows = document.querySelector("[data-sort-rows]");
const addSort = document.querySelector("[data-sort-add]");

if (sortRows && addSort) {
    const rows = [...sortRows.children];
    let visibleRows = Math.max(1, rows.filter(row => row.querySelector("select").value).length);

    function showSortRows() {
        [...sortRows.children].forEach((row, index) => {
            row.hidden = index >= visibleRows;
            row.querySelector("[data-sort-priority]").textContent = index + 1;
            row.querySelector("select").setAttribute("aria-label", `Приоритет ${index + 1}`);
            const remove = row.querySelector("[data-sort-remove]");
            remove.hidden = false;
            remove.setAttribute("aria-label", `Убрать критерий ${index + 1}`);
        });
        addSort.hidden = visibleRows === rows.length;
    }

    addSort.addEventListener("click", () => {
        visibleRows += 1;
        showSortRows();
        sortRows.children[visibleRows - 1].querySelector("select").focus();
    });

    sortRows.addEventListener("click", event => {
        const remove = event.target.closest("[data-sort-remove]");
        if (!remove) return;
        const row = remove.closest(".sort-row");
        row.querySelector("select").selectedIndex = 0;
        sortRows.append(row);
        visibleRows = Math.max(1, visibleRows - 1);
        showSortRows();
        addSort.focus();
    });

    showSortRows();
}
