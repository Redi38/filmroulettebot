import { openAddSearchModal } from "./add-search.js";
import { showToast } from "./toast.js";
import { debounce } from "./utils.js";

// The one bar above a list: its text filters the list (debounced) and is also
// what the "+" button / Enter adds, so the "+" only enables once there is text.
// Shared by the category lists (list-items.js) and "Ожидаемые"
// (upcoming-list.js).

/**
 * @param {object} opts
 * @param {string} opts.inputId
 * @param {string} opts.addButtonId
 * @param {string} opts.clearButtonId
 * @param {number} opts.debounceMs  delay before a typed search is applied
 * @param {() => void} opts.onSearch  the query changed; re-filter the list
 * @param {() => string} opts.suggestEndpoint  TMDb suggestions URL, read when adding
 * @param {(title: string, suggestion?: any) => Promise<unknown>} opts.add
 * @param {() => void} opts.onAdded  reload the list after a successful add
 */
export function createSearchAddBar({
  inputId, addButtonId, clearButtonId, debounceMs, onSearch, suggestEndpoint, add, onAdded,
}) {
  const input = document.getElementById(inputId);
  const addButton = document.getElementById(addButtonId);
  const clearButton = document.getElementById(clearButtonId);
  let query = "";

  function syncButtons() {
    addButton.disabled = !input.value.trim();
    clearButton.hidden = !input.value;
  }

  // Empties the bar without calling onSearch: the caller is about to reload.
  function reset() {
    input.value = "";
    query = "";
    syncButtons();
  }

  const applySearch = debounce((value) => {
    query = value;
    onSearch();
  }, debounceMs);

  function handleAdd() {
    const title = input.value.trim();
    if (!title) return;
    const doAdd = async (finalTitle, suggestion) => {
      try {
        await add(finalTitle, suggestion);
        // The typed text was an add, not a search any more: clear the filter so
        // the list shows everything again instead of a stale filtered view.
        reset();
        onAdded();
      } catch (e) { showToast(e.message, "error"); }
    };
    openAddSearchModal(suggestEndpoint(), title, {
      onPick: doAdd,
      onFallback: () => doAdd(title),
    });
  }

  input.addEventListener("input", () => {
    syncButtons();
    applySearch(input.value);
  });
  input.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && !ev.isComposing) {
      ev.preventDefault();
      handleAdd();
    }
  });
  addButton.onclick = handleAdd;
  // "×" empties the bar, which also drops the search filter (goes through the
  // normal input handler so the list reloads unfiltered).
  clearButton.onclick = () => {
    input.value = "";
    input.dispatchEvent(new Event("input"));
    input.focus();
  };

  return {query: () => query, reset};
}
