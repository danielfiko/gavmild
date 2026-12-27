// Runs in the head: error events do not bubble, and images may fail early.
document.addEventListener("error", function(event) {
    const fallback = "/static/img/gift-default.png";
    if (event.target.matches?.(".shared-wish img") && !event.target.src.endsWith(fallback)) {
        event.target.src = fallback;
    }
}, true);

// Move focus to the name field when a guest opens the form.
document.addEventListener("toggle", function(event) {
    if (event.target.matches?.(".shared-claim[open]")) {
        event.target.querySelector("input[name='guest_name']").focus();
    }
}, true);
